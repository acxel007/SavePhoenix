"""Read-only PREPARED inspection. Even an exact plan grants no replay rights."""
from dataclasses import dataclass, field
from time import monotonic
import json
from pathlib import Path
import re

from . import archive, closure, classifier as c, pending, registry as r, retirement
from .classifier import require


class ReviewRequired(ValueError):
    """Keep all evidence and offer independent rescue."""


@dataclass(frozen=True)
class Plan:
    operation: str
    version: str
    context: str
    notice: str
    slots: tuple  # (active, previous, stage, state), in registered layout order
    issued: float = field(default_factory=monotonic, compare=False)


def _slot(prior, installed, presence):
    if prior is None:
        options = {(False, False, True): ('prior-null', (None, None, installed)),
                   (True, False, False): ('installed', (installed, None, None))}
    else:
        options = {(True, False, True): ('origin', (prior, None, installed)),
                   (False, True, True): ('displaced', (None, prior, installed)),
                   (True, True, False): ('installed', (installed, prior, None))}
    require(presence in options)
    return options[presence]


def _inspect(db, name, conn, path, pin):
    revision = conn.execute('PRAGMA data_version').fetchone()
    snapshot = c.read(db, name)
    games, owner, rows, old = snapshot
    game = games[name]
    items = c.roots(game)

    def check_map():
        index = pending.inspect(db, expected=games, expected_owner=owner[2][0] if owner[2] else None)
        require(not index.review and
                {'prepared'} <= index.reasons[name] <= {'prepared', 'notice', 'previous'})
        c.isolated(games, name)
        c.validate_roots(game)
        c.app.check_overlap(name, game, {k:v for k,v in games.items() if k != name})

    check_map()
    require(len(rows) == 1 and not old)
    profile, slots, op, phase, raw, seal = row = rows[0]
    require(phase == 'prepared' and c.keys(owner, items) == (profile, slots))
    marker, previous = c.paths(items)
    temp, stages = r.staging(items, op)
    record = json.loads(raw)
    require(c.encode(record) == raw and set(record) ==
            {'before', 'after', 'source', 'version', 'prior', 'installed'})
    version = record['version']
    require(re.fullmatch(r'PG-\d{8}-\d{6}-[0-9a-f]{10}\.zip', version))
    require(c.context(owner, items, game) == record['before'])
    for key in ('prior', 'installed'):
        values = record[key]
        require(type(values) is list and len(values) == len(items))
        require(all((key == 'prior' and v is None) or re.fullmatch('[0-9a-f]{64}', v)
                    for v in values))

    pairs, absent, _ = retirement._layout(games, game, items, op, record)
    absent.difference_update([temp, *stages])
    absent.update(dst for _, dst, _ in pairs)
    working = [temp, marker, *previous, *stages]
    chains = [c.footprint(p) for p in working]
    for other in games.values():
        data, reserved = c.namespace(other, foreign=True)
        data.append(c.footprint(c.foreign_location(Path(other['save']))))
        for chain in data + ([] if other is game else reserved):
            require(all(t[-1] not in chain and chain[-1] not in t for t in chains))

    watched = absent | {*working, Path(game['cloud']) / version, *(p for p,_ in items)}
    stamps = {p:r._stamp(p) for p in watched}
    def present(p):
        return stamps[p][0][-1] is not None

    require(not any(map(present, absent)) and present(temp) != present(marker))
    notice = temp if present(temp) else marker
    identity = stamps[notice][0]
    require(c.digest([*row[:-1], identity]) == seal)
    c.check_notice(notice, identity, op, record)
    result, checks, payload = [], [], []
    prefix = True
    for i, (active, kind) in enumerate(items):
        paths = active, previous[i], stages[i]
        state, expected = _slot(record['prior'][i], record['installed'][i],
                                tuple(map(present, paths)))
        if state in ('installed', 'displaced'):
            require(prefix and notice == marker)
        prefix = state == 'installed'
        result.append((*paths, state))
        checks.extend((p, kind, value) for p, value in zip(paths, expected))
        payload.append((active if state == 'installed' else stages[i], kind))

    stats = {}
    for p, kind, value in checks:
        require(c.state(p, kind, stats=stats) == value)
    source, files = c.source(game, version)
    require(source == record['source'] and c.app.fingerprints(payload) == files)
    target = dict(game, id=version, base=files, manual_restore=True)
    require(c.context(owner, items, target) == record['after'])

    check_map()
    require(c.read(db, name) == snapshot and db.device == owner[0])
    c.check_notice(notice, identity, op, record)
    for p, st in stats.items():
        require(closure._stat(p.lstat()) == closure._stat(st))
    require(all(r._stamp(p) == stamp for p, stamp in stamps.items()))
    require(c.physical_path(path) == pin and conn.execute('PRAGMA data_version').fetchone() == revision)
    return Plan(op, version, c.digest([pin, owner, games, row]),
                'temporary' if notice == temp else 'final', tuple(result))


def plan(db, name):
    path = Path(db.path).absolute()
    try:
        pin = c.physical_path(path)
        with archive._reader(db) as conn:
            return _inspect(db, name, conn, path, pin)
    except Exception as exc:
        raise ReviewRequired('rescue-review') from exc
