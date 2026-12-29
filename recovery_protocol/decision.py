"""Immutable acknowledgment only. Never a capability or an automation exemption."""
from dataclasses import asdict, dataclass
from pathlib import Path
from time import monotonic

from . import archive, classifier as c, closure, lineage, registry as r
from .classifier import require


@dataclass(frozen=True)
class Proposal:
    name: str
    operation: str
    report: lineage.Report
    roots: tuple
    reference: str
    active: str
    base: str
    receipt: str
    context: str
    history: str
    stamps: str


def _review(db,name,operation,observer):
    proof = {}
    report = lineage._inspect(db,name,operation,observer,proof=proof)
    require(report.status=='aligned' and report.local in ('unchanged','pending'))
    require(report.parent==report.profile_id and report.heads==(report.parent,))
    games,owner,receipt,_ = proof['binding']
    game = games[name]
    roots = tuple(c.roots(game))
    pins = proof['roots'] = {p:c.physical_path(p) for p,_ in roots}
    stamps = {str(p):closure._stat(st) for p,st in proof['stats'].items()}
    view = Proposal(name,operation,report,tuple((str(p),k) for p,k in roots),
                    c.digest(proof['archives'][report.parent]),c.digest(proof['actual']),
                    c.digest(game['base']),c.digest(receipt),c.digest([owner,game,list(pins.values())]),
                    c.digest(proof['archives']),c.digest([proof['cache'],stamps]))
    return view,proof


def propose(db,name,operation):
    with archive._reader(db) as observer:
        return _review(db,name,operation,observer)[0]


def _entry(view):
    data = asdict(view)
    data.update(version=1,accepted=True,name=c.digest(view.name),roots=c.digest(view.roots))
    return 'parent-decision/v1/'+view.operation,c.encode([data,c.digest(data)])


def _read(conn,key):
    return conn.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()


def matches(db,name,operation):
    """Exact evidence still present at inspection time. No permission implied."""
    try:
        with archive._reader(db) as observer:
            view,proof = _review(db,name,operation,observer)
            key,value = _entry(view)
            return (_read(observer,key)==(value,) and
                    observer.execute('PRAGMA data_version').fetchone()==proof['revision'])
    except Exception:
        return False


def record(db,view,*,guard,confirm=None):
    """One explicit decision per operation. On uncertain commit consult matches."""
    require(type(view) is Proposal and guard() is True)
    name,op = view.name,view.operation
    key,value = _entry(view)
    with archive._reader(db) as observer:
        require(_read(observer,key) is None and propose(db,name,op)==view)
        require(confirm is not None and confirm(view) is True)
        consent = monotonic()
        require(guard() is True)
        fresh,proof = _review(db,name,op,observer)
        require(fresh==view and _entry(fresh)==(key,value))
        games,owner,receipt,_ = proof['binding']
        folder = Path(games[name]['cloud'])
        path = Path(db.path).absolute()
        stats = [(p,closure._stat(st)) for p,st in proof['stats'].items()]
        require(guard() is True)
        require(lineage._binding(db,name,op,observer)==proof['binding'])
        with r._write(db) as conn:
            start = monotonic()
            require(observer.execute('PRAGMA data_version').fetchone()==proof['revision'])

            def check(expected):
                require(c.physical_path(path)==proof['pin'] and path.stat().st_nlink==1)
                require(db._restore_context(conn,name)==(games,owner))
                require(conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',
                                     (op,)).fetchone()==receipt)
                require(_read(conn,key)==expected and r._stamp(folder)==proof['cache'])
                require(all(c.physical_path(p)==pin for p,pin in proof['roots'].items()))
                for p,stamp in stats:
                    require(monotonic()-start<=.15 and closure._stat(p.lstat())==stamp)
                require(monotonic()-start<=.15 and monotonic()-consent<=120)

            check(None)
            conn.execute('INSERT INTO meta(key,value) VALUES (?,?)',(key,value))
            require(conn.total_changes==1)
            check((value,))
    require(matches(db,name,op))
