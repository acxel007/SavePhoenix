"""Experimental metadata-only veto. Never a permit to mutate."""
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3

from . import classifier as c
from .registry import _profile_store, receipt_schema


@dataclass(frozen=True)
class Index:
    reasons: dict
    review: str = ''
    schema: str = 'unknown'
    owner: str | None = None
    rejected: bool = True

    def blocked(self, name):
        return bool(self.review or name not in self.reasons or self.reasons[name])


def _rows(conn, query, args=()):
    rows = []
    remaining = 16 * 1024 * 1024
    for row in conn.execute(query+' LIMIT 513', args):
        remaining -= sum(len(v) for v in row if isinstance(v,(bytes,str)))
        c.require(len(rows) < 512 and remaining >= 0)
        rows.append(row)
    return rows


def _snapshot(conn, device):
    conn.execute('BEGIN')
    try:
        _profile_store(conn, device)
        schema = conn.execute("SELECT type,sql FROM sqlite_master WHERE name='recovery_v2' COLLATE NOCASE").fetchall()
        c.require(not schema or schema == [('table', c.SCHEMA)])
        tables = _rows(conn, "SELECT name FROM sqlite_master WHERE type IN ('table','view')")
        allowed = {'meta','settings','games','drive_roots','recovery_v2','retirement_v2'}
        c.require(all(name in allowed or name.startswith('sqlite_') for name, in tables))
        rows = _rows(conn, 'SELECT profile,slots,operation,phase FROM recovery_v2') if schema else []
        keys = _rows(conn, "SELECT key FROM meta WHERE key GLOB 'restore-marker/*'")
        owner = conn.execute('SELECT last_account FROM settings WHERE device_id=?',(device,)).fetchone()
        games = _rows(conn, 'SELECT name,account_id,profile FROM games WHERE device_id=? ORDER BY position',(device,))
        bindings = _rows(conn, 'SELECT account_id,folder_id,name FROM drive_roots ORDER BY account_id')
        opened = []
        if receipt_schema(conn):
            c.require(schema)
            receipts = _rows(conn, 'SELECT * FROM retirement_v2 ORDER BY operation')
            profiles = {c.digest([device,name]):(name,account,text) for name,account,text in games}
            folders = {account:(folder,title) for account,folder,title in bindings}
            for op, profile, slots, phase, raw, seal in receipts:
                c.require(phase in ('open','retired') and re.fullmatch('[0-9a-f]{32}',op))
                c.require(len(raw) <= 131072 and seal == c.digest([op,profile,slots,phase,raw]))
                evidence = json.loads(raw)
                c.require(c.encode(evidence) == raw and evidence['format'] == 'retirement-v2')
                row = evidence['row']
                c.require(row[:4] == [profile,slots,op,'committed'] and len(row)==6)
                actual = conn.execute('SELECT * FROM recovery_v2 WHERE operation=?',(op,)).fetchone()
                if phase == 'retired':
                    c.require(actual is None)
                else:
                    c.require(actual == tuple(row))
                    name, account, text = profiles[profile]
                    accounts = sorted({account,owner[0] if owner else None}-{None})
                    roots = [(a,folders.get(a)) for a in accounts]
                    binding = (device,name,owner,roots)
                    c.require(evidence['owner']==c.digest([binding,json.loads(text)]))
                    opened.append((profile,slots,op,'archive-open'))
        return schema, rows + opened, keys, owner, games, bindings
    finally:
        conn.rollback()


def _reserved(path):
    return any(part.casefold().startswith(('.savephoenix-v2-', '.savephoenix-set-', '.savephoenix-restore-'))
               or re.search(r'\.(previa|interrumpida)-[0-9a-f]+$', part, re.I) for part in path.parts)


def _map(device, games, rows, keys, prior=()):
    c.require(isinstance(games, dict) and len(games) <= 512)
    flags = {name:set() for name in games}
    by_profile, by_slots, legacy = {}, defaultdict(set), defaultdict(set)
    paths, reservations = [], []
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
        c.require(phase in ('prepared','committed','archive-open') and re.fullmatch('[0-9a-f]{32}',op))
        name = by_profile.get(profile)
        if name is None or by_slots[slots] != {name}:
            orphan = True
        if name is not None:
            flags[name].add(phase)
        for key in by_slots[slots]:
            flags[key].add(phase)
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
            schema, rows, keys, active, profiles, _ = snapshot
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
            flags, orphan, reservations = _map(device,games,rows,keys)
            rejected = orphan or (owner is not _UNSET and owner != current and any(flags.values()))
            if proposed is not None:
                future, uncertain, _ = _map(device,proposed,rows,keys,reservations)
                rejected |= uncertain or any(
                    (flags.get(k) or future.get(k)) and c.encode(games.get(k)) != c.encode(proposed.get(k))
                    for k in games.keys() | proposed.keys())
            if (_snapshot(conn,device) != snapshot or db.device != device
                    or c.physical_path(path) != pin or path.stat().st_nlink != 1):
                return Index({}, 'stale')
            return Index(flags, 'orphan' if orphan else '', 'v2' if schema else 'absent', current, rejected)
    except sqlite3.Error as exc:
        return Index({}, 'busy' if getattr(exc,'sqlite_errorcode',None) in (5,6) else 'database')
    except (RuntimeError, ValueError, OSError, KeyError, TypeError, AttributeError, IndexError):
        return Index({}, 'unverified')
