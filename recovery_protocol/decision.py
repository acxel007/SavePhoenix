"""Immutable acknowledgment only. Never a capability or an automation exemption."""
from dataclasses import asdict, dataclass
import json
import re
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
    previous: tuple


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
    previous,proof["latest"],proof["head"] = _chain(observer,operation,c.digest(receipt))
    require(observer.execute("PRAGMA data_version").fetchone()==proof["revision"])
    view = Proposal(name,operation,report,tuple((str(p),k) for p,k in roots),
                    c.digest(proof['archives'][report.parent]),c.digest(proof['actual']),
                    c.digest(game['base']),c.digest(receipt),c.digest([owner,game,list(pins.values())]),
                    c.digest(proof['archives']),c.digest([proof['cache'],stamps]),previous)
    return view,proof


def propose(db,name,operation):
    with archive._reader(db) as observer:
        return _review(db,name,operation,observer)[0]


def _data(view):
    data = asdict(view)
    del data['previous']
    data.update(version=1,accepted=True,name=c.digest(view.name),roots=c.digest(view.roots))
    return data


def _prefix(op):
    return 'parent-decision/v2/'+op+'/'


def _entry(view):
    number = view.previous[0]+1
    link = [number,view.previous[1],_data(view)]
    return _prefix(view.operation)+str(number),c.encode([link,c.digest(link)])


def _chain(conn,op,receipt):
    """Verify every link, including optional immutable pre-renewal evidence."""
    prefix = _prefix(op)
    old = _read(conn,'parent-decision/v1/'+op)
    latest = seal = None
    if old:
        latest,seal = json.loads(old[0])
        require(old[0]==c.encode([latest,c.digest(latest)]))
        _validate(latest,op,receipt)
    head = _read(conn,prefix+'head')
    rows = dict(conn.execute("SELECT key,value FROM meta WHERE key>=? AND key<?",
                             (prefix,prefix[:-1]+'0')))
    rows.pop(prefix+'head',None)
    count = len(rows)
    for number in range(1,count+1):
        raw = rows.get(prefix+str(number))
        require(type(raw) is str)
        link,signature = json.loads(raw)
        data = link[2]
        _validate(data,op,receipt)
        expected = [number,seal,data]
        require(raw==c.encode([expected,c.digest(expected)]))
        require(c.encode(data)!=c.encode(latest))
        latest,seal = data,signature
    require(head==((c.encode([count,seal]),) if count else None))
    return (count,seal),c.encode(latest),head


def _validate(data,op,receipt):
    hashes = {'name','roots','reference','active','base','receipt','context','history','stamps'}
    require(type(data) is dict and set(data)==hashes|{'operation','report','version','accepted'})
    require(all(type(data[k]) is str and re.fullmatch('[0-9a-f]{64}',data[k]) for k in hashes))
    require(data['operation']==op and data['receipt']==receipt and data['accepted'] is True)
    require(type(data['version']) is int and data['version']==1)
    report = data['report']
    require(type(report) is dict and set(report)==set(asdict(lineage.Report('aligned'))))
    require(type(report['changed_since_close']) is bool and report['rule'] in ('unique-head','profile-id'))
    require(type(report['versions']) is int and report['versions']>0)
    require(type(report['fingerprint']) is str and re.fullmatch('[0-9a-f]{64}',report['fingerprint']))
    require(type(report['parent']) is str and re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',report['parent']))
    require(report['status']=='aligned' and report['local'] in ('pending','unchanged'))
    require(report['heads']==[report['parent']] and report['parent']==report['profile_id'])


def _read(conn,key):
    return conn.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()


def matches(db,name,operation,*,_expected=None):
    """Exact evidence still present at inspection time. No permission implied."""
    try:
        with archive._reader(db) as observer:
            view,proof = _review(db,name,operation,observer)
            return ((_expected is None or proof["head"]==(_expected,)) and
                    proof["latest"]==c.encode(_data(view)) and
                    observer.execute('PRAGMA data_version').fetchone()==proof['revision'])
    except Exception:
        return False


def record(db,view,*,guard,confirm=None):
    """Append only against the reviewed head. On uncertain commit consult matches."""
    require(type(view) is Proposal and guard() is True)
    name,op = view.name,view.operation
    key,value = _entry(view)
    with archive._reader(db) as observer:
        initial,state = _review(db,name,op,observer)
        require(initial==view and state["latest"]!=c.encode(_data(view)))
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
        head_key = _prefix(op)+'head'
        new_head = c.encode([view.previous[0]+1,json.loads(value)[1]])
        old_head = proof['head']
        with r._write(db) as conn:
            start = monotonic()
            require(observer.execute('PRAGMA data_version').fetchone()==proof['revision'])

            def check(expected,head):
                require(_read(conn,head_key)==head)
                require(c.physical_path(path)==proof['pin'] and path.stat().st_nlink==1)
                require(db._restore_context(conn,name)==(games,owner))
                require(conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',
                                     (op,)).fetchone()==receipt)
                require(_read(conn,key)==expected and r._stamp(folder)==proof['cache'])
                require(all(c.physical_path(p)==pin for p,pin in proof['roots'].items()))
                for p,stamp in stats:
                    require(monotonic()-start<=.15 and closure._stat(p.lstat())==stamp)
                require(monotonic()-start<=.15 and monotonic()-consent<=120)

            check(None,old_head)
            conn.execute('INSERT INTO meta(key,value) VALUES (?,?)',(key,value))
            if old_head is None:
                conn.execute('INSERT INTO meta(key,value) VALUES (?,?)',(head_key,new_head))
            else:
                conn.execute('UPDATE meta SET value=? WHERE key=? AND value=?',
                             (new_head,head_key,old_head[0]))
            require(conn.total_changes==2)
            check((value,),(new_head,))
    require(matches(db,name,op,_expected=new_head))
