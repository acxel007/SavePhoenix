"""Experimental SQLite-only writer. Publication belongs to a future caller."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import re
import sqlite3

from . import classifier as c
from .classifier import require
from ubicaciones import fingerprints, physical_path, roots


# Expected (column, declared type, NOT NULL, primary key position).
_PROFILE_TABLES = {
    'meta': [('key','TEXT',0,1), ('value','TEXT',1,0)],
    'settings': [('device_id','TEXT',0,1), ('last_account','TEXT',0,0)],
    'games': [('device_id','TEXT',1,1), ('name','TEXT',1,2), ('account_id','TEXT',0,0),
              ('position','INTEGER',1,0), ('profile','TEXT',1,0)],
    'drive_roots': [('account_id','TEXT',0,1), ('folder_id','TEXT',1,0), ('name','TEXT',1,0)],
}


def _profile_store(conn, device):
    for table, expected in _PROFILE_TABLES.items():
        require(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                             (table,)).fetchone())
        columns = conn.execute(f'PRAGMA main.table_xinfo({table})')
        require([(row[1],row[2],row[3],row[5]) for row in columns] == expected)

    # Only the requested device must have opened its profiles. A different
    # default can still be at welcome with just its generated UUID in meta.
    require(isinstance(device, str) and device.strip())
    require(conn.execute('SELECT value FROM meta WHERE key=?',
                         ('legacy_imported/'+device,)).fetchone() == ('1',))
    default = conn.execute("SELECT value FROM meta WHERE key='device_id'").fetchone()
    if default and default[0] != device:
        require(isinstance(default[0], str) and re.fullmatch('[0-9a-f]{32}', default[0]))


@contextmanager
def _write(db, *, install=False):
    path = Path(db.path).absolute()
    pin = physical_path(path)
    require(pin[-1] and path.is_file() and path.stat().st_nlink == 1)
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw', uri=True, timeout=.05)) as conn:
        # Reject unrelated files before even reserving a writer. Repeat under
        # BEGIN IMMEDIATE so a concurrent schema change cannot pass the check.
        _profile_store(conn, db.device)
        conn.execute('PRAGMA synchronous=FULL')
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            require(physical_path(path) == pin)
            _profile_store(conn, db.device)
            if install:
                conn.execute(c.SCHEMA.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS '))
            # The table name carries the version. Never repair an unknown shape.
            require(conn.execute("SELECT sql FROM sqlite_master WHERE type='table' "
                                 "AND name='recovery_v2'").fetchone() == (c.SCHEMA,))
            yield conn
            require(physical_path(path) == pin)


def install_schema(db):
    with _write(db, install=True):
        pass


def staging(items, operation):
    """Return the only acceptable sibling paths. Nothing is created."""
    require(re.fullmatch('[0-9a-f]{32}', operation))
    marker, _ = c.paths(items)
    prefix = '.savephoenix-v2-stage-' + operation
    return (marker.with_name(prefix+'-notice'),
            [p.with_name(f'{prefix}-{i}') for i, (p, _) in enumerate(items)])


def _stamp(path):
    pin = physical_path(path)
    if pin[-1] is None:
        return pin, None
    st = path.lstat()
    return pin, (st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_nlink)


def _inspect(db, name, operation, version, *, installed):
    snapshot = c.read(db, name)
    games, owner, rows, old = snapshot
    g = games[name]
    items = roots(g)
    marker, previous = c.paths(items)
    temp, stages = staging(items, operation)
    if installed:
        require(len(rows) == 1 and rows[0][2:4] == (operation, 'prepared'))
    require(re.fullmatch(r'PG-\d{8}-\d{6}-[0-9a-f]{10}\.zip', version))
    aliases = c.aliases(g, items)
    watched = aliases | {c.paths([item])[0] for item in items}
    watched.update([temp, *stages, *previous, Path(g['cloud'])/version, *(p for p,_ in items)])
    stamps = {p:_stamp(p) for p in watched}
    require(c.assess(snapshot, name) == (c.INSTALLED if installed else c.NONE))
    if installed:
        require(all(stamps[p][0][-1] is None for p in [temp, *stages]))
    else:
        # The operation-specific staging siblings are not covered by the
        # classifier's fixed previous/notice names. Exclude foreign roots too.
        for profile in games.values():
            data, _ = c.namespace(profile, foreign=profile is not g)
            for path in [temp, *stages]:
                chain = c.footprint(path)
                require(all(chain[-1] not in other and other[-1] not in chain for other in data))
    fingerprint, files = c.source(g, version)
    target = dict(g, id=version, base=files, manual_restore=True)
    if installed:
        raw = rows[0][4]
        record = json.loads(raw)
        require(record['version'] == version and fingerprint == record['source'])
        require(c.context(owner, items, target) == record['after'])
    else:
        staged = [(p, kind) for p, (_, kind) in zip(stages, items)]
        record = dict(before=c.context(owner, items, g),
                      after=c.context(owner, items, target),
                      version=version, source=fingerprint,
                      prior=[c.state(p,k) for p,k in items],
                      installed=[c.state(p,k) for p,k in staged])
        require(all(record['installed']) and fingerprints(staged) == files)
        raw = c.encode(record)
        require(len(raw) <= 65536)
    require(not old and all(_stamp(p) == stamp for p,stamp in stamps.items()))
    return snapshot, aliases, stamps, raw, target


def proposal(db, name, operation, version):
    """Canonical review after data staging, before staging the notice."""
    return _inspect(db, name, operation, version, installed=False)[3]


def prepare(db, name, operation, version, reviewed, notice_pin, *, guard=lambda: None):
    """Persist exactly the reviewed proposal and caller-pinned staged notice."""
    _persist(db, name, operation, version, reviewed, notice_pin, False, guard)


def commit(db, name, operation, version, reviewed, notice_pin, *, guard=lambda: None):
    """Reassess the installation now, even when the caller has an old verdict."""
    _persist(db, name, operation, version, reviewed, notice_pin, True, guard)


def _persist(db, name, operation, version, reviewed, notice_pin, installed, guard):
    db_pin = physical_path(Path(db.path).absolute())
    guard()
    snapshot, aliases, stamps, raw, target = _inspect(
        db, name, operation, version, installed=installed)
    games, owner, rows, _ = snapshot
    items = roots(games[name])
    marker = c.paths(items)[0] if installed else staging(items, operation)[0]
    require(raw == reviewed and stamps[marker][0] == notice_pin)
    record = json.loads(raw)
    c.check_notice(marker, notice_pin, operation, record)
    profile, slots = c.keys(owner, items)
    phase = 'committed' if installed else 'prepared'
    values = (profile, slots, operation, phase, raw)
    new = (*values, c.digest([*values, notice_pin]))
    updated = c.encode(target)
    expected_profile = c.encode(games[name])
    keys = [c.app._marker_key(p) for p in aliases]
    guard()
    require(c.read(db, name) == snapshot)
    c.isolated(games, name)
    # Directory timestamps cannot reveal edits to existing children. Check
    # every reviewed tree again after the last caller callback, outside SQL.
    active = [p for p,_ in items]
    prior = c.paths(items)[1] if installed else active
    selected = active if installed else staging(items, operation)[1]
    for key, paths in (('prior', prior), ('installed', selected)):
        require([c.state(p,k) for p,(_,k) in zip(paths,items)] == record[key])
    require(c.state(Path(games[name]['cloud'])/version, 'file') == record['source'])
    # Only SQLite comparisons, path identities and the small fixed notice
    # below. No callback, traversal of game trees, ZIP or content digest.
    with _write(db) as conn:
        def check(expected, evidence, profile_text):
            require(physical_path(Path(db.path).absolute()) == db_pin)
            _unused(conn, operation, profile, slots)
            actual, actual_owner = db._restore_context(conn, name)
            require(actual_owner == owner and actual == expected)
            require(c.encode(actual[name]) == profile_text)
            require(conn.execute('SELECT * FROM recovery_v2 WHERE profile=? OR slots=? OR operation=?',
                                 (profile, slots, operation)).fetchall() == evidence)
            for key in keys:
                require(not conn.execute('SELECT 1 FROM meta WHERE key=?', (key,)).fetchone())
            require(all(_stamp(p) == stamp for p,stamp in stamps.items()))
            c.check_notice(marker, notice_pin, operation, record)

        check(games, rows, expected_profile)
        if installed:
            result = conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',
                                  (updated, db.device, name))
            require(result.rowcount == 1)
            result = conn.execute("UPDATE recovery_v2 SET phase='committed',seal=? "
                                  "WHERE profile=? AND slots=? AND operation=? AND phase='prepared' "
                                  "AND record=? AND seal=?", (new[-1],profile,slots,operation,raw,rows[0][-1]))
        else:
            result = conn.execute('INSERT INTO recovery_v2 VALUES (?,?,?,?,?,?)', new)
        require(result.rowcount == 1)
        check({**games, name:target} if installed else games, [new],
              updated if installed else expected_profile)


# Optional extension. The registry only consults it, never retires operations.
RECEIPTS = """CREATE TABLE retirement_v2(
    operation TEXT PRIMARY KEY NOT NULL, profile TEXT NOT NULL, slots TEXT NOT NULL,
    phase TEXT NOT NULL CHECK(phase IN ('open','retired')),
    evidence TEXT NOT NULL, seal TEXT NOT NULL)"""


def receipt_schema(conn):
    found = conn.execute("SELECT type,sql FROM sqlite_master WHERE name='retirement_v2' COLLATE NOCASE").fetchall()
    require(not found or found == [('table', RECEIPTS)])
    return bool(found)


def _unused(conn, operation, profile, slots):
    if receipt_schema(conn):
        require(not conn.execute("""SELECT 1 FROM retirement_v2 AS t
            LEFT JOIN recovery_v2 AS v ON v.operation=t.operation
            WHERE (t.phase='retired' AND v.operation IS NOT NULL)
               OR (t.phase='open' AND (v.phase IS NOT 'committed'
                   OR v.profile!=t.profile OR v.slots!=t.slots)) LIMIT 1""").fetchone())
        require(not conn.execute("""SELECT 1 FROM retirement_v2
            WHERE operation=? OR (phase!='retired' AND (profile=? OR slots=?))""",
            (operation,profile,slots)).fetchone())
