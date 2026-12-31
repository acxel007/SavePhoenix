"""Experimental SQLite-only retirement of a fully archived operation."""
import json
from pathlib import Path
from time import monotonic

from . import archive, classifier as c, metadata, pending, registry as r
from .classifier import require


class UncertainClose(OSError):
    """No automatic retry. phase describes a fresh read, not permission to act."""
    def __init__(self, phase):
        self.phase = phase
        super().__init__('review-retirement',phase)


def outcome(db, operation):
    """Historical DB result only. Consult pending separately for current vetoes."""
    path = Path(db.path).absolute()
    pin = c.physical_path(path)
    with archive._reader(db) as conn:
        revision = conn.execute('PRAGMA data_version').fetchone()
        metadata._snapshot(conn,db.device)
        row = conn.execute('SELECT phase FROM retirement_v2 WHERE operation=?',(operation,)).fetchone()
        require(row and conn.execute('PRAGMA data_version').fetchone()==revision)
        require(c.physical_path(path)==pin and path.stat().st_nlink==1)
        return row[0]


def _stat(st):
    return (st.st_dev,st.st_ino,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def _commit(db,name,observer,plan,proof,consent,guard):
    path = Path(db.path).absolute()
    old = proof['receipt']
    values = (*old[:3],'retired',old[4])
    final = (*values,c.digest(values))
    row = proof['row']
    notice = plan.objects[-1][1]
    notice_bytes = c.notice(plan.operation,json.loads(row[4]))
    # Capture from the verified walk, not a second traversal after verification.
    stats = [(p,_stat(st)) for p,st in proof['stats'].items()]

    with r._write(db) as conn:
        start = monotonic()
        def probe():
            require(guard() is True and monotonic()-start<=.15)
        probe()
        require(r.receipt_schema(conn))
        require(observer.execute('PRAGMA data_version').fetchone()==proof['revision'])

        def check(receipt, expected):
            require(c.physical_path(path)==proof['pin'] and path.stat().st_nlink==1)
            require(db._restore_context(conn,name)==(proof['games'],proof['owner']))
            require(conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',
                                 (plan.operation,)).fetchone()==receipt)
            require(conn.execute('SELECT * FROM recovery_v2 WHERE profile=? OR slots=? OR operation=?',
                                 row[:3]).fetchall()==expected)
            require(all(r._stamp(p)==stamp for p,stamp in proof['stamps'].items()))
            # No enumeration, file hashing or consent dialogs under BEGIN IMMEDIATE.
            for i,(p,stamp) in enumerate(stats):
                if i%64==0:
                    require(monotonic()-start<=.15)
                require(_stat(p.lstat())==stamp)
            with notice.open('rb') as stream:
                require(stream.read(256)==notice_bytes)
            require(r._stamp(notice)==proof['stamps'][notice])
            require(monotonic()-start<=.15 and 0<=monotonic()-consent<=120)

        check(old,[row])
        probe()
        updated = conn.execute("""UPDATE retirement_v2 SET phase='retired',seal=?
            WHERE operation=? AND profile=? AND slots=? AND phase=? AND evidence=? AND seal=?""",
            (final[-1],*old))
        probe()
        require(updated.rowcount==1 and conn.total_changes==1)
        probe()
        removed = conn.execute("""DELETE FROM recovery_v2 WHERE profile=? AND slots=?
            AND operation=? AND phase=? AND record=? AND seal=?""",row)
        probe()
        require(removed.rowcount==1 and conn.total_changes==2)
        check(final,[])
        probe()
    return final


def _ack(db,name,conn,plan,proof,final,guard):
    # Immediate acknowledgement only. Later historical queries need no files.
    require(guard() is True)
    revision = conn.execute('PRAGMA data_version').fetchone()
    path = Path(db.path).absolute()
    require(c.physical_path(path)==proof['pin'] and path.stat().st_nlink==1)
    require(c.read(db,name)==(proof['games'],proof['owner'],[],set()))
    require(outcome(db,plan.operation)=='retired')
    require(conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',
                         (plan.operation,)).fetchone()==final)
    require(not pending.inspect(db,expected=proof['games']).blocked(name))
    require(all(r._stamp(p)==stamp for p,stamp in proof['stamps'].items()))
    game = proof['games'][name]
    record = json.loads(proof['row'][4])
    items = c.roots(game)
    for (_,dst,_),(_,kind),prior in zip(plan.objects[:-1],items,record['prior'],strict=True):
        require(c.state(dst,kind)==prior)
    require(c.state(Path(game['cloud'])/record['version'],'file')==record['source'])
    notice = plan.objects[-1][1]
    require(guard() is True and db.device==proof['owner'][0])
    c.check_notice(notice,proof['stamps'][notice][0],plan.operation,record)
    require(all(_stat(p.lstat())==_stat(st) for p,st in proof['stats'].items()))
    require(all(r._stamp(p)==stamp for p,stamp in proof['stamps'].items()))
    require(c.physical_path(path)==proof['pin'] and path.stat().st_nlink==1)
    require(conn.execute('PRAGMA data_version').fetchone()==revision)


def close(db,name,reviewed,*,confirm,guard):
    """Guard must be a fast read-only probe, including under BEGIN IMMEDIATE."""
    require(type(reviewed) is archive.Plan and 0<=monotonic()-reviewed.issued<=120)
    fresh = archive.plan(db,name)
    require(fresh==reviewed and all(state!='origin' for _,_,state in fresh.objects))
    with archive._exclusive(fresh), archive._reader(db) as observer:
        require(guard() is True and confirm(fresh) is True)
        consent = monotonic()
        require(guard() is True and archive._inspect(db,name,observer)==fresh)
        for parent in {dst.parent for _,dst,state in fresh.objects if state=='archived'}:
            archive._sync(parent)
        require(guard() is True)
        proof = {'stats':{}}
        require(archive._inspect(db,name,observer,proof=proof)==fresh)
        try:
            final = _commit(db,name,observer,fresh,proof,consent,guard)
            _ack(db,name,observer,fresh,proof,final,guard)
        except Exception as exc:
            try:
                phase = outcome(db,fresh.operation)
            except Exception:
                phase = 'unknown'
            raise UncertainClose(phase) from exc
    return fresh.operation
