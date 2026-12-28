"""Experimental, read-only assessment. No app entry point or schema installation."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

import Partidas as app
from ubicaciones import journal, physical_path, roots, validate_roots

# Schema for the synthetic store. The future writer must commit phase and
# profile in the SAME SQLite transaction. No SQL writes in this module.
SCHEMA = """CREATE TABLE recovery_v2(
    profile TEXT PRIMARY KEY NOT NULL, slots TEXT UNIQUE NOT NULL,
    operation TEXT UNIQUE NOT NULL, phase TEXT NOT NULL,
    record TEXT NOT NULL, seal TEXT NOT NULL)"""
REVIEW = 'rescue-review'
NONE = 'no-record'
INSTALLED = 'review-installed'
COMMITTED = 'review-notice-only'


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def require(ok):
    if not ok:
        raise ValueError('unverified')


def canonical(path):
    require(path.is_absolute() and '..' not in path.parts and path.name)
    if os.name == 'nt':
        require(re.fullmatch(r'[a-zA-Z]:\\', path.anchor))
        require(all(not part.endswith((' ', '.')) and ':' not in part for part in path.parts[1:]))
    return os.path.normcase(str(path))


def footprint(path):
    """Identity of each prefix, including absent leaves under aliased parents."""
    require(path.is_absolute() and '..' not in path.parts)
    chain = []
    for prefix in (*reversed(path.parents), path):
        try:
            st = prefix.lstat()
        except FileNotFoundError:
            require(chain)
            chain.append((chain[-1], os.path.normcase(prefix.name)))
        else:
            require(st.st_ino and not stat.S_ISLNK(st.st_mode)
                    and not getattr(st, 'st_file_attributes', 0) & 1024)
            chain.append((st.st_dev, st.st_ino))
    return chain


def namespace(g, *, foreign=False):
    def location(p):
        # A foreign spelling can only exclude paths, never authorize them.
        if foreign and '..' in p.parts:
            prefix = Path(p.anchor)
            for part in p.parts[1:]:
                if part == '..':
                    require(physical_path(prefix)[-1] is not None and prefix.is_dir())
                    prefix = prefix.parent
                else:
                    prefix /= part
            return prefix
        return p

    items = [(location(p), kind) for p, kind in roots(g)]
    data = [p for p, _ in items] + [location(Path(g[k])) for k in ('cloud','mirror') if g.get(k)]
    for p in data:
        canonical(p)
    if g.get('external') is not None:
        from intercambio import external_folder
        data.append(external_folder(g['external']))
    # A reservation outlives its creator. Foreign paths still participate
    # in physical overlap checks without vetoing unrelated profiles.
    if not foreign:
        for path in [Path(g['save']), *data]:
            require(not any(part.casefold().startswith('.savephoenix-v2-') for part in path.parts))
    # Check every ancestor before journal() or check_overlap() resolves paths.
    occupied = [footprint(p) for p in data]
    for p, _ in items:
        if os.name == 'nt':
            # Reject ambiguous drive mounts, SUBST and short-name aliases.
            mounts = [m for m in map(os.listmounts, os.listvolumes())
                      if any(Path(a) == Path(p.anchor) for a in m)]
            require(len(mounts) == 1 and len(mounts[0]) == 1)
            require(p.resolve() == p)
    _, previous = paths(items)
    reserved = aliases(g, items) | set(previous) | {paths([item])[0] for item in items}
    return occupied, [footprint(location(p)) for p in reserved]


def isolated(games, name):
    def separate(left, right):
        require(all(a[-1] not in b and b[-1] not in a for a in left for b in right))
    data, reserved = namespace(games[name])
    separate(data, reserved)
    for key, profile in games.items():
        if key != name:
            other, theirs = namespace(profile, foreign=True)
            separate(data + reserved, other + theirs)


def keys(owner, items):
    # Slot lookup survives GUI order, profile title and layout label changes.
    slots = sorted(canonical(p) for p, _ in items)
    return digest(owner[:2]), digest(slots)


def paths(items):
    def sibling(p, role):
        key = digest(canonical(p))
        return p.with_name(f'.savephoenix-v2-{role}-{key}')
    ordered = sorted((p for p, _ in items), key=lambda p: canonical(p))
    return sibling(ordered[0], 'notice'), [sibling(p, 'previous') for p, _ in items]


def aliases(g, items):
    original = [(Path(row['path']), row['kind']) for row in app.location_rows(g)]
    return {journal(original), journal(items), *(app.restore_marker(p) for p, _ in items)}


def state(path, kind):
    """Include root identity and all entries, even empty directories."""
    pin = physical_path(path)
    if pin[-1] is None:
        return None
    entries = []

    def visit(p, expected=None):
        before = physical_path(p)
        st = p.lstat()
        folder = stat.S_ISDIR(st.st_mode)
        require(expected in (None, 'folder' if folder else 'file'))
        if folder:
            content = None
            for child in sorted(p.iterdir()):
                visit(child)
        else:
            require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1)
            content = app.hash_file(p)
        require(before == physical_path(p) and st.st_mtime_ns == p.lstat().st_mtime_ns)
        entries.append((p.relative_to(path).as_posix(), before[-1], content))

    visit(path, kind)
    return digest(entries)


def source(g, version):
    require(isinstance(version, str) and re.fullmatch(r'PG-\d{8}-\d{6}-[0-9a-f]{10}\.zip', version))
    p = Path(g['cloud']) / version
    fingerprint = state(p, 'file')
    require(fingerprint is not None)
    files = app.verified_library_version(g, p, lambda: None)['files']
    require(fingerprint == state(p, 'file'))
    return fingerprint, files


def context(owner, items, g):
    return digest([owner, g, physical_path(Path(g['cloud'])),
                   [physical_path(p.parent) for p, _ in items]])


def notice(operation, record):
    return ('SavePhoenix/v2\n' + operation + '\n' + digest(record) + '\n').encode('ascii')


def read(db, name):
    with closing(sqlite3.connect(Path(db.path).absolute().as_uri()+'?mode=ro',
                                 uri=True, timeout=0.05)) as conn:
        conn.execute('BEGIN')
        games, owner = db._restore_context(conn, name)
        g = games[name]
        items = roots(g)
        for p, _ in items:
            footprint(p)
        identity = keys(owner, items)
        rows = conn.execute('SELECT profile,slots,operation,phase,case when length(record)<=65536 then record end,seal FROM recovery_v2 '
                            'WHERE profile=? OR slots=? LIMIT 2', identity).fetchall()
        old = set()
        for path in aliases(g, items):
            if conn.execute('SELECT 1 FROM meta WHERE key=?', (app._marker_key(path),)).fetchone():
                old.add(path)
        return games, owner, rows, old


def check_notice(marker, pin, op, record):
    require(physical_path(marker) == pin)
    st = marker.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1)
    with marker.open('rb') as stream:
        require(stream.read(256) == notice(op, record))
    require(physical_path(marker) == pin)


def assess(snapshot, name):
    games, owner, rows, old = snapshot
    g = games[name]
    isolated(games, name)
    validate_roots(g)
    app.check_overlap(name, g, {n:v for n,v in games.items() if n != name})
    items = roots(g)
    marker, previous = paths(items)
    other = aliases(g, items) | {paths([item])[0] for item in items} - {marker}
    require(not old and all(physical_path(p)[-1] is None for p in other))
    pin = physical_path(marker)
    if not rows:
        require(pin[-1] is None and all(physical_path(p)[-1] is None for p in previous))
        return NONE
    require(len(rows) == 1 and pin[-1] is not None)
    profile, slots, op, phase, raw, seal = rows[0]
    require((profile, slots) == keys(owner, items) and re.fullmatch('[0-9a-f]{32}', op))
    require(phase in ('prepared', 'committed') and len(raw) <= 65536)
    require(seal == digest([profile, slots, op, phase, raw, pin]))
    record = json.loads(raw)
    require(encode(record) == raw and set(record) ==
            {'before','after','version','source','prior','installed'})
    for k in ('before','after','source'):
        require(re.fullmatch('[0-9a-f]{64}', record[k]))
    for k in ('prior','installed'):
        require(type(record[k]) is list and len(record[k]) == len(items))
        for value in record[k]:
            require((value is None and k == 'prior') or re.fullmatch('[0-9a-f]{64}', value))
    check_notice(marker, pin, op, record)
    committed = phase == 'committed'
    require(context(owner, items, g) == record['after' if committed else 'before'])
    fingerprint, files = source(g, record['version'])
    require(record['source'] == fingerprint)
    require([state(p, kind) for p, (_, kind) in zip(previous, items)] == record['prior'])
    if committed:
        require(g.get('id') == record['version'] and g.get('base') == files
                and g.get('manual_restore') is True)
        # Later gameplay may replace files. Never attribute their contents.
        for path, kind in items:
            require(physical_path(path)[-1] is not None)
            require(path.is_dir() if kind == 'folder' else
                    path.is_file() and path.stat().st_nlink == 1)
    else:
        target = dict(g, id=record['version'], base=files, manual_restore=True)
        require(context(owner, items, target) == record['after'])
        require([state(p, kind) for p, kind in items] == record['installed'])
        require(app.fingerprints(items) == files)
    check_notice(marker, pin, op, record)
    require(all(physical_path(p)[-1] is None for p in other))
    return COMMITTED if committed else INSTALLED


def classify(db, name):
    """A diagnostic only. Never permission to mutate, resume or remove."""
    try:
        snapshot = read(db, name)
        verdict = assess(snapshot, name)
        require(read(db, name) == snapshot)
        return verdict
    except Exception:
        # Includes unavailable volumes, DB contention and invalid ZIP metadata.
        return REVIEW
