"""Experimental metadata-only veto. Never a permit to mutate."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3

from . import classifier as c
from .registry import retired_stages, retired_stages_clear, stage_path
from .metadata import _snapshot, _rows


@dataclass(frozen=True)
class Index:
    reasons: dict
    review: str = ''
    schema: str = 'unknown'
    owner: str | None = None
    rejected: bool = True
    parent_review: frozenset = frozenset()

    def automation_blocked(self, name):
        return self.blocked(name) or name in self.parent_review

    def blocked(self, name):
        return bool(self.review or name not in self.reasons or self.reasons[name])


def _reserved(path):
    return any(part.casefold().startswith(('.savephoenix-v2-', '.savephoenix-set-', '.savephoenix-restore-'))
               or re.search(r'\.(previa|interrumpida)-[0-9a-f]+$', part, re.I) for part in path.parts)


def _historical(retired):
    # Index each original slot separately. No absolute path comes from SQLite.
    lookup = defaultdict(set)
    ancestors = set()
    for slots,entry in retired:
        if len(entry)!=7:
            continue
        op,order,notice,_,_,parents,identities = entry
        ancestors.update(parents)
        marker_key = notice.rsplit('-',1)[1]
        notice_index = order.index('.savephoenix-v2-previous-'+marker_key)
        for i,previous in enumerate(order):
            root = previous.rsplit('-',1)[1]
            identity = identities[i] if identities else None
            same_parent = identity and identity[1]==identities[notice_index][1]
            row = (slots,op,i,root,bool(same_parent or i==notice_index),identity)
            lookup[root].add(row)
            if identity and identity[2]:
                lookup[identity[2]].add(row)
    return lookup,ancestors


def _intersections(configured,items,slots,lookup,ancestors,flags):
    matched = False
    kinds = dict(items)
    for raw in set(configured):
        p = c.foreign_location(raw)
        chain = c.footprint(p)
        keys = (c.digest(c.canonical(p)),c.digest(chain[-1]))
        if ancestors.intersection(keys):
            flags.add('historical-reservation')
            matched = True
        for parent,node in zip(reversed(p.parents),chain[:-1]):
            if parent.name and (c.digest(c.canonical(parent)) in lookup or c.digest(node) in lookup):
                flags.add('historical-reservation')
                matched = True
        for prior,op,i,root,notice,identity in lookup.get(keys[0],set()) | lookup.get(keys[1],set()):
            matched = True
            if prior!=slots or p not in kinds or keys[0]!=root:
                flags.add('historical-intersection')
            if identity:
                # footprint uses a nested, non-inode key for missing prefixes.
                leaf = keys[1] if isinstance(chain[-1][0],int) else None
                current = (kinds.get(p),c.digest(chain[-2]),leaf)
                if identity!=current:
                    flags.add('historical-identity')
            probes = [stage_path(p,op,i)]
            if notice:
                probes.append(stage_path(p,op,'notice'))
            if not retired_stages_clear(probes):
                flags.add('retired-stage')
    return matched


def _map(device, games, rows, keys, retired, prior=(), *, veto=None, coordination=()):
    c.require(isinstance(games, dict) and len(games) <= 512)
    flags = {name:set() for name in games}
    by_profile, by_slots, legacy = {}, defaultdict(set), defaultdict(set)
    paths, reservations = [], []
    lookup,historical = _historical(retired)
    old_leaves = {chain[-1] for chain in prior}
    old_nodes = {node for chain in prior for node in chain}
    for name, g in games.items():
        c.require(isinstance(name,str) and name.strip() and isinstance(g,dict))
        c.require(0 < len(c.app.location_rows(g)) <= 32)
        items = c.roots(g)
        c.require(all(k in ("file","folder") for _,k in items))
        data, reserved = c.namespace(g, foreign=True)
        # namespace already reserves both current orders, individual markers
        # and V2 siblings. Extend that set without counting a path twice.
        save = Path(g['save'])
        known = {c.foreign_location(p) for p,_ in items}
        stale = c.foreign_location(save)
        if stale not in known:
            data.append(c.footprint(stale))
        if coordination and any(chain[-1] in coordination or coordination[-1] in chain for chain in data):
            flags[name].add('coordination')
        aliases = c.aliases(g,items)
        _, previous = c.paths([(p,'folder') for p in known])
        notices = {c.paths([(p,'folder')])[0] for p in known}
        existing = aliases | set(previous) | notices
        if stale not in known:
            notice, old = c.paths([(stale,'folder')])
            notices.add(notice)
            previous.extend(old)
            aliases.add(c.app.restore_marker(stale))
        # journal resolves its input, so only derive it after footprint().
        for root in known | {stale}:
            for kind in ('folder','file'):
                aliases.add(c.journal([(root,kind)]))
        for path in (aliases | set(previous) | notices) - existing:
            reserved.append(c.footprint(path))
        reservations.extend(reserved)
        if any(chain[-1] in old_nodes or old_leaves.intersection(chain) for chain in data):
            flags[name].add('existing-reservation')
        for chain in data + reserved:
            paths.append((name,chain))
        configured = [save, *(p for p,_ in items), *(Path(g[k]) for k in ('cloud','mirror') if g.get(k))]
        if g.get('external') is not None:
            from intercambio import external_folder
            configured.append(external_folder(g['external']))
        if any(_reserved(p) or '..' in p.parts for p in configured):
            flags[name].add('reserved-or-alias')
            continue
        profile, slots = c.keys((device,name), items)
        if lookup and _intersections(configured,items,slots,lookup,historical,flags[name]):
            if veto is not None:
                veto.add(name)
        by_profile[profile] = name
        by_slots[slots].add(name)
        for p in aliases:
            legacy[c.app._marker_key(p)].add(name)
        for reason, candidates in [('legacy-marker',aliases), ('previous',previous),
                                   ('notice',notices)]:
            for p in candidates:
                try:
                    p.lstat()
                except FileNotFoundError:
                    continue
                flags[name].add(reason)

    leaves = defaultdict(list)
    for name, chain in paths:
        leaves[chain[-1]].append(name)
    for name, chain in paths:
        for node in chain:
            owners = leaves.get(node)
            if owners and (node != chain[-1] or len(owners)>1):
                for key in {name,*owners}:
                    flags[key].add('overlap')

    orphan = False
    for profile, slots, op, phase in rows:
        c.require(phase in ('staging','prepared','committed','archive-open') and re.fullmatch('[0-9a-f]{32}',op))
        name = by_profile.get(profile)
        if name is None or by_slots[slots] != {name}:
            orphan = True
        if name is not None:
            flags[name].add(phase)
        for key in by_slots[slots]:
            flags[key].add(phase)
    # Never require a historical profile or its archives. Only check working
    # names on the same known slots, including a legitimate profile rename.
    for slots, entry in retired:
        if veto is not None and len(entry)==7:
            veto.update(by_slots.get(slots, ()))
            if entry[4] in by_profile:
                veto.add(by_profile[entry[4]])
        for name in by_slots.get(slots, ()):
            try:
                paths = tuple(retired_stages(c.roots(games[name]), (entry,)))
            except ValueError:
                flags[name].add('retired-layout')
                continue
            if not retired_stages_clear(paths):
                flags[name].add('retired-stage')
    for (key,) in keys:
        if len(legacy[key]) != 1:
            orphan = True
        for name in legacy[key]:
            flags[name].add('legacy-proof')
    return {k:frozenset(v) for k,v in flags.items()}, orphan, reservations


_UNSET = object()


def inspect(db, *, expected=None, expected_owner=_UNSET, proposed=None, owner=_UNSET):
    """Compare complete maps. owner is the proposed active account, including None."""
    try:
        path = Path(db.path).absolute()
        device = db.device
        pin = c.physical_path(path)
        if not pin[-1]:
            return Index({}, 'missing')
        c.require(path.is_file() and path.stat().st_nlink == 1)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.05)) as conn:
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2**22)
            snapshot = _snapshot(conn, device)
            schema, rows, keys, active, profiles, _, retired = snapshot
            current = active[0] if active else None
            if expected_owner is not _UNSET and current != expected_owner:
                return Index({}, 'stale')
            games = {}
            for name, account, raw in profiles:
                g = json.loads(raw, object_pairs_hook=c.app._unique_fields)
                c.require(g.get('account') == account and name not in games)
                games[name] = g
            if expected is not None and c.encode(expected) != c.encode(games):
                return Index({}, 'stale')
            veto = set()
            from .coordination import directory
            coordination = c.footprint(directory(db))
            flags, orphan, reservations = _map(device,games,rows,keys,retired,veto=veto,coordination=coordination)
            rejected = orphan or (owner is not _UNSET and owner != current and any(flags.values()))
            if proposed is not None:
                future_veto = set()
                future, uncertain, _ = _map(device,proposed,rows,keys,retired,reservations,veto=future_veto,coordination=coordination)
                # Preserve exact collections through a title or label change.
                # Never allow delete/recreate to shed the parent review.
                def held(mapping,names):
                    return sorted(c.keys((device,n),c.roots(mapping[n]))[1] for n in names)
                rejected |= held(games,veto)!=held(proposed,future_veto)
                rejected |= uncertain or any(
                    (flags.get(k) or future.get(k)) and c.encode(games.get(k)) != c.encode(proposed.get(k))
                    for k in games.keys() | proposed.keys())
            if (_snapshot(conn,device) != snapshot or db.device != device
                    or c.physical_path(path) != pin or path.stat().st_nlink != 1):
                return Index({}, 'stale')
            return Index(flags, 'orphan' if orphan else '', 'v2' if schema else 'absent',
                         current, rejected, frozenset(veto))
    except sqlite3.Error as exc:
        return Index({}, 'busy' if getattr(exc,'sqlite_errorcode',None) in (5,6) else 'database')
    except (RuntimeError, ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
        return Index({}, 'unverified')
