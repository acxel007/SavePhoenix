"""Terminal CAS for a provably empty STAGING intent. No filesystem writes."""
from dataclasses import dataclass, field
import json
from pathlib import Path
from time import monotonic

from . import archive, classifier as c, closure, metadata, pending, registry as r, staging
from .classifier import require


@dataclass(frozen=True)
class Review:
    name: str
    operation: str
    version: str
    originals: tuple  # (path, kind, unchanged fingerprint or None for absent)
    binding: str
    issued: float = field(default_factory=monotonic, compare=False)


def _inspect(db,name,observer):
    revision = observer.execute('PRAGMA data_version').fetchone()
    require(r.receipt_schema(observer))
    path = Path(db.path).absolute()
    pin = c.physical_path(path)
    games,owner,rows,legacy = c.read(db,name)
    require(not legacy and len(rows)==1 and rows[0][3]=='staging')
    row = rows[0]
    profile,slots,op,_,raw,seal = row
    require(c.digest(row[:-1])==seal)
    record = json.loads(raw)
    version = record['version']
    args = (db,name,op,version,row)
    _,_,items,source,temp,stages,absent,binding = staging._context(*args)
    absent.update([temp,*stages])
    retired = r._retired(db,slots)
    absent.update(r.retired_stages(items,retired))
    require(r.retired_stages_clear(absent))
    stamps = {p:r._stamp(p) for p in [source,*(p for p,_ in items)]}
    stats = {}
    originals = tuple((p,k,c.state(p,k,stats=stats)) for p,k in items)
    game = games[name]
    fingerprint,files = c.source(game,version)
    target = dict(game,id=version,base=files,manual_restore=True)
    expected = dict(before=c.context(owner,items,game),after=c.context(owner,items,target),
                    source=fingerprint,version=version,prior=[v for _,_,v in originals])
    require(c.encode(expected)==raw and c.keys(owner,items)==(profile,slots))
    # Protect enclosing roots even after a rename or removal of this profile.
    ancestors = {c.digest(key) for p,_ in items for parent in p.parents if parent.name
                 for key in (c.canonical(parent),c.physical_path(parent)[-1])}
    order = [c.digest(c.canonical(p)) for p,_ in items]
    identities = [[kind,c.digest(stamps[p][0][-2]),
                   c.digest(stamps[p][0][-1]) if stamps[p][0][-1] else None] for p,kind in items]
    evidence = dict(format='empty-staging-v2',row=row,order=order,identities=identities,parent_review=True,
                    notice=c.paths(items)[0].name.rsplit('-',1)[1],ancestors=sorted(ancestors))
    values = (op,profile,slots,'retired',c.encode(evidence))
    receipt = (*values,c.digest(values))
    metadata._receipt(*receipt)
    require(staging._context(*args)[-1]==binding and r.retired_stages_clear(absent))
    require(observer.execute('PRAGMA data_version').fetchone()==revision)
    require(all(closure._stat(p.lstat())==closure._stat(st) for p,st in stats.items()))
    review = Review(name,op,version,originals,c.digest([receipt,binding]))
    return review,(pin,revision,games,owner,row,receipt,absent,stamps,stats,retired)


def review(db,name):
    with archive._reader(db) as observer:
        return _inspect(db,name,observer)[0]


def _commit(db,observer,view,proof,lock):
    pin,revision,games,owner,row,receipt,absent,stamps,stats,retired = proof
    entries = [(p,closure._stat(st)) for p,st in stats.items()]
    with r._validated_write(db,row[1],retired) as conn:
        start = monotonic()
        def check(done):
            lock()
            require(c.physical_path(Path(db.path).absolute())==pin)
            require(observer.execute('PRAGMA data_version').fetchone()==revision)
            require(db._restore_context(conn,view.name)==(games,owner))
            require(conn.execute('SELECT * FROM recovery_v2 WHERE profile=? OR slots=? OR operation=?',
                                 row[:3]).fetchall()==([] if done else [row]))
            require(conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',
                                 (view.operation,)).fetchone()==(receipt if done else None))
            require(r.retired_stages_clear(absent))
            require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
            for i,(p,stamp) in enumerate(entries):
                if i%64==0:
                    require(monotonic()-start<=.15)
                require(closure._stat(p.lstat())==stamp)
            require(monotonic()-start<=.15 and 0<=monotonic()-view.issued<=120)

        check(False)
        conn.execute('INSERT INTO retirement_v2 VALUES (?,?,?,?,?,?)',receipt)
        require(conn.total_changes==1)
        deleted = conn.execute("""DELETE FROM recovery_v2 WHERE profile=? AND slots=? AND operation=?
                                  AND phase=? AND record=? AND seal=?""",row)
        require(deleted.rowcount==1 and conn.total_changes==2)
        check(True)


def cancel(db,reviewed,*,guard,confirm=None):
    """Return the retired operation ID. Parent review remains mandatory."""
    require(type(reviewed) is Review and 0<=monotonic()-reviewed.issued<=120)
    name,op = reviewed.name,reviewed.operation
    with staging._exclusive(db,op) as lock, archive._reader(db) as observer:
        require(guard() is True and review(db,name)==reviewed)
        require(confirm is not None and confirm(reviewed) is True)
        require(guard() is True)
        fresh,proof = _inspect(db,name,observer)
        require(fresh==reviewed)
        try:
            _commit(db,observer,reviewed,proof,lock)
            require(observer.execute('SELECT * FROM retirement_v2 WHERE operation=?',(op,)).fetchone()==proof[5])
            require(closure.outcome(db,op)=='retired')
            index = pending.inspect(db,expected=proof[2])
            require(not index.blocked(name) and index.automation_blocked(name))
        except Exception as exc:
            try:
                phase = closure.outcome(db,op)
            except Exception:
                phase = 'unknown'
            raise closure.UncertainClose(phase) from exc
    return op
