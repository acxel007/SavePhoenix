"""Experimental review and opening receipt only. No file mutations or retirement."""
from contextlib import closing
from dataclasses import dataclass
import json
import re
from pathlib import Path
import sqlite3
from time import monotonic

from . import classifier as c, pending, registry as r
from .classifier import require


def install_schema(db):
    """Requires a previously initialized registry, never bootstrap it here."""
    with r._write(db) as conn:
        tables = conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")
        allowed = {*r._PROFILE_TABLES, 'recovery_v2', 'retirement_v2'}
        require(all(name in allowed or name.startswith('sqlite_') for name, in tables))
        if not r.receipt_schema(conn):
            conn.execute(r.RECEIPTS)
        require(r.receipt_schema(conn))


@dataclass(frozen=True)
class Plan:
    operation: str
    # (source, destination, present), notice last. Paths stay in memory.
    objects: tuple
    evidence: str
    issued: float


def _layout(games, game, items, op, record):
    """Derive all siblings from trusted slots, never from receipt names."""
    marker, previous = c.paths(items)
    temp, stages = r.staging(items,op)
    absent = {temp,*stages}
    known = {Path(game['save']), *(p for p,_ in items)}
    legacy = c.aliases(game,items)
    for p in known:
        legacy.add(c.app.restore_marker(p))
        legacy.update(c.journal([(p,k)]) for k in ('folder','file'))
        notice, prior = c.paths([(p,'folder')])
        absent.update([notice,*prior])
    absent.difference_update([marker,*previous])
    absent.update(legacy)
    require(len(previous)==len(record['prior']))
    pairs = []
    for p, proof in zip(previous+[marker],record['prior']+[True]):
        role = 'notice' if p==marker else p.name.rsplit('-',1)[-1]
        dest = p.with_name(f'.savephoenix-v2-archive-{op}-{role}')
        pairs.append((p,dest,proof is not None))
    # Exclude even absent destinations inside another configured path or alias.
    targets = [c.footprint(dst) for _,dst,_ in pairs]
    for other in games.values():
        data, reserved = c.namespace(other,foreign=True)
        data.append(c.footprint(c.foreign_location(Path(other['save']))))
        for chain in data+reserved:
            require(all(t[-1] not in chain and chain[-1] not in t for t in targets))
    return pairs, absent, legacy


def _inspect(db, name):
    path = Path(db.path).absolute()
    db_pin = c.physical_path(path)
    require(db_pin[-1] and path.is_file() and path.stat().st_nlink==1)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.05)) as conn:
        require(r.receipt_schema(conn))
        existing = pending._rows(conn, 'SELECT * FROM retirement_v2')
        require(len(existing) < 512)
        used = sum(len(field) for row in existing for field in row)
    snapshot = c.read(db,name)
    games, owner, rows, _ = snapshot
    require(len(rows)==1 and rows[0][3]=='committed')
    profile, slots, op, _, raw, _ = row = rows[0]
    require(len(raw)<=65536)
    record = json.loads(raw)
    game = games[name]
    items = c.roots(game)
    marker, previous = c.paths(items)
    expected = {'committed','notice'}
    if any(v is not None for v in record['prior']):
        expected.add('previous')
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    require(not index.review and index.reasons[name] == expected)
    pairs, absent, legacy = _layout(games,game,items,op,record)
    absent.update(dst for _,dst,_ in pairs)
    absent.update(p for p,_,present in pairs if not present)
    version = record['version']
    require(re.fullmatch(r'PG-\d{8}-\d{6}-[0-9a-f]{10}\.zip',version))
    watched = absent | {marker,*previous,Path(game['cloud'])/version,*(p for p,_ in items)}
    stamps = {p:r._stamp(p) for p in watched}
    require(all(stamps[p][0][-1] is None for p in absent))
    require(c.assess(snapshot,name)==c.COMMITTED)
    require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
    require(c.physical_path(Path(db.path).absolute())==db_pin)
    evidence = c.encode(dict(format='retirement-v2',row=row,db=db_pin,owner=c.digest([owner,game]),
                             objects=[[p.name,dst.name,stamps[p][0]] for p,dst,_ in pairs]))
    # Reserve room for all six fields including the longer future phase.
    require(len(evidence)<=131072 and used+len(evidence)+32+3*64+7 <= 16*1024*1024)
    return Plan(op,tuple(pairs),evidence,monotonic()), snapshot, stamps, legacy, db_pin


def plan(db, name):
    """Read only. An existing open receipt is not a fresh proposal."""
    return _inspect(db,name)[0]


def begin(db, name, reviewed, *, confirm, guard):
    """Both callbacks must explicitly return True. Caller serializes the profile."""
    require(type(reviewed) is Plan and 0 <= monotonic()-reviewed.issued <= 120)
    require(guard() is True and confirm(reviewed) is True)
    consent = monotonic()
    path = Path(db.path).absolute()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.05)) as observer:
        def revision():
            return observer.execute('PRAGMA data_version').fetchone()
        initial = revision()
        require(guard() is True)
        fresh, snapshot, stamps, legacy, pin = _inspect(db,name)
        require((fresh.operation,fresh.objects,fresh.evidence)==
                (reviewed.operation,reviewed.objects,reviewed.evidence))
        games, owner, rows, _ = snapshot
        profile, slots, op, _, raw, _ = rows[0]
        marker = fresh.objects[-1][0]
        values = (op,profile,slots,'open',fresh.evidence)
        receipt = (*values,c.digest(values))
        keys = [c.app._marker_key(p) for p in legacy]
        record = json.loads(raw)
        # Final closed-game check after costly inspection. Recheck content
        # following caller code, before taking SQLite's write reservation.
        require(guard() is True)
        require(c.assess(snapshot,name)==c.COMMITTED)
        with r._write(db) as conn:
            require(r.receipt_schema(conn) and revision()==initial)
            def check():
                require(c.physical_path(path)==pin and path.stat().st_nlink==1)
                require(db._restore_context(conn,name)==(games,owner))
                require(conn.execute('SELECT * FROM recovery_v2 WHERE operation=?',(op,)).fetchall()==rows)
                for key in keys:
                    require(not conn.execute('SELECT 1 FROM meta WHERE key=?',(key,)).fetchone())
                require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
                c.check_notice(marker,stamps[marker][0],op,record)
                require(0 <= monotonic()-consent <= 120)
            check()
            r._unused(conn,op,profile,slots)
            conn.execute('INSERT INTO retirement_v2 VALUES (?,?,?,?,?,?)',receipt)
            require(conn.total_changes==1 and conn.execute(
                'SELECT * FROM retirement_v2 WHERE operation=?',(op,)).fetchone()==receipt)
            check()
    return op
