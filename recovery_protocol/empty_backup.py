"""Explicit abandonment only for a local RESERVED operation with no artifacts."""
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic
import json
import stat

from . import archive, classifier as c, coordination, lineage, local_backup as b, registry as r
from .classifier import require


@dataclass(frozen=True)
class Review:
    name: str
    operation: str
    created: str
    parent: str | None
    cache: Path
    evidence: str
    issued: float = field(default_factory=monotonic,compare=False)


def _inspect(db,name,conn):
    revision = conn.execute('PRAGMA data_version').fetchone()
    context = b._context(db,name,conn)
    games,owner,binding = context
    g = games[name]
    folder = Path(g['cloud'])
    profile = c.digest(owner[:2])
    items = c.roots(g)
    paths = [folder,*(p for p,_ in items)]
    key = '/'.join([b.PREFIX+profile,*(c.digest(c.canonical(p)) for p in paths)])
    raw = b._raw(conn,key)
    require(raw is not None)
    intent,_ = json.loads(raw)
    b._reserved(intent)
    require(b._encode(intent)==raw and intent['binding']==binding)
    stamps = b._terminal_stamps(conn,owner,g,intent)
    stamps.update(b._gate_stamps(db,owner,g))
    for p in b._paths(folder,intent):
        stamps[p] = r._stamp(p)
        require(stamps[p][1] is None)
    for i,p in enumerate(paths):
        stamps[p] = r._stamp(p)
        attrs = stamps[p][1]
        if i and items[i-1][1]=='file':
            require(attrs is None or (stat.S_ISREG(attrs[0]) and attrs[-1]==1))
            require(b._chains(p)[1][:-1]==intent['claims'][i][1][:-1])
        else:
            require(attrs and stat.S_ISDIR(attrs[0]) and b._chains(p)==intent['claims'][i])
    stamps.update(lineage._inventory(folder))
    require(b._history(g)==(intent['parent'],intent['history']))
    require(b._context(db,name,conn)==context and b._raw(conn,key)==raw)
    require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
    require(conn.execute('PRAGMA data_version').fetchone()==revision)
    view = Review(name,intent['operation'],intent['created'],intent['parent'],folder,c.digest(raw))
    return view,(db,name,key,raw,None,context,conn,revision,stamps),b._terminal(intent)


def review(db,name):
    """Read-only. Any uncertainty requires separate review, never cleanup."""
    try:
        with archive._reader(db) as conn:
            return _inspect(db,name,conn)[0]
    except Exception as exc:
        raise b.ReviewRequired('no verified empty reservation') from exc


def recorded(db,view):
    """Check the exact receipt after uncertain commit. Never a backup permit."""
    require(type(view) is Review)
    with archive._reader(db) as conn:
        revision = conn.execute('PRAGMA data_version').fetchone()
        games,owner,_ = b._context(db,view.name,conn)
        raw = b._raw(conn,b.EMPTY+view.operation)
        if raw is None:
            return False
        body,_ = json.loads(raw)
        intent = body['reservation']
        require(intent['profile']==c.digest(owner[:2]) and Path(games[view.name]['cloud'])==view.cache)
        require(c.digest(b._encode(intent))==view.evidence and intent['operation']==view.operation)
        require(view.created==intent['created'] and view.parent==intent['parent'])
        require(conn.execute('PRAGMA data_version').fetchone()==revision)
        return True


def cancel(db,view,*,guard,confirm=None):
    """Confirm only the reviewed operation. An exception may mean lost acknowledgment."""
    require(type(view) is Review and confirm is not None)
    prefix = b.PREFIX+c.digest([db.device,view.name])
    with coordination.exclusive(db,c.digest(prefix)[:32]) as lock, archive._reader(db) as conn:
        require(guard() is True and 0<=monotonic()-view.issued<=120)
        require(_inspect(db,view.name,conn)[0]==view)
        require(confirm(view) is True and guard() is True)
        fresh,args,terminal = _inspect(db,view.name,conn)
        require(fresh==view and guard() is True)
        lock()
        require(0<=monotonic()-view.issued<=120)
        b._cas(*args,terminal=terminal)
        require(b._raw(conn,terminal[0])==terminal[1] and b._raw(conn,args[2]) is None)
        b._context(db,view.name,conn)
    return view.operation
