"""Explicit abandonment of a local RESERVED intent. Never consume partial bytes."""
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
    observed: bool = field(default=False,kw_only=True)
    issued: float = field(default_factory=monotonic,compare=False)


@dataclass(frozen=True,kw_only=True)
class PartialReview(Review):
    path: Path
    residue: tuple

    @property
    def warning(self):
        return 'Residuo no verificado. No es un respaldo.'


def _inspect(db,name,conn,partial=False,*,observed=False):
    require(type(observed) is bool)
    revision = conn.execute('PRAGMA data_version').fetchone()
    context = b._context(db,name,conn,observed=observed)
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
    excluded = set()
    stamps = b._terminal_stamps(conn,owner,g,intent,excluded=excluded)
    stamps.update(b._gate_stamps(db,owner,g))
    tmp,final = b._paths(folder,intent)
    stamps[tmp],stamps[final] = r._stamp(tmp),r._stamp(final)
    require(stamps[final][1] is None)
    residue = None
    if partial:
        residue = b._residue(stamps[tmp])
        require(residue[0] not in excluded)
        excluded.add(residue[0])
    else:
        require(stamps[tmp][1] is None)
    for i,p in enumerate(paths):
        stamps[p] = r._stamp(p)
        attrs = stamps[p][1]
        if i and items[i-1][1]=='file':
            require(attrs is None or (stat.S_ISREG(attrs[0]) and attrs[-1]==1))
            require(b._chains(p)[1][:-1]==intent['claims'][i][1][:-1])
        else:
            require(attrs and stat.S_ISDIR(attrs[0]) and b._chains(p)==intent['claims'][i])
    stamps.update(lineage._inventory(folder))
    require(b._history(g,excluded=excluded,conn=conn,owner=owner)[:2]==(intent['parent'],intent['history']))
    require(b._context(db,name,conn,observed=observed)==context and b._raw(conn,key)==raw)
    require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
    require(conn.execute('PRAGMA data_version').fetchone()==revision)
    fields = name,intent['operation'],intent['created'],intent['parent'],folder,c.digest(raw)
    view = PartialReview(*fields,path=tmp,residue=residue,observed=observed) if partial else Review(*fields,observed=observed)
    return view,(db,name,key,raw,None,context,conn,revision,stamps),b._terminal(intent,residue)


def _preliminary(db,name,conn,partial=False,*,observed=False):
    # Acquire before collecting exclusions, and release before human consent.
    # The final inspection already holds this lock through the receipt CAS.
    with b._interlock(db):
        return _inspect(db,name,conn,partial,observed=observed)[0]


def review(db,name,*,observed=False):
    """Read-only. Any uncertainty requires separate review, never cleanup."""
    try:
        with archive._reader(db) as conn:
            return _preliminary(db,name,conn,observed=observed)
    except BlockingIOError:
        raise
    except Exception as exc:
        raise b.ReviewRequired('no verified empty reservation') from exc


def review_partial(db,name,*,observed=False):
    """Explicitly request the retain-in-place alternative, never an empty cancel."""
    try:
        with archive._reader(db) as conn:
            return _preliminary(db,name,conn,True,observed=observed)
    except BlockingIOError:
        raise
    except Exception as exc:
        raise b.ReviewRequired('unverified partial reservation') from exc


def recorded(db,view):
    """Check the exact receipt after uncertain commit. Never a backup permit."""
    require(type(view) in (Review,PartialReview) and type(view.observed) is bool)
    with archive._reader(db) as conn:
        revision = conn.execute('PRAGMA data_version').fetchone()
        games,owner,_ = b._context(db,view.name,conn,observed=view.observed)
        raw = b._raw(conn,b.EMPTY+view.operation)
        if raw is None:
            return False
        body,_ = json.loads(raw)
        intent = body['reservation']
        if type(view) is PartialReview:
            require(view.path==b._paths(view.cache,intent)[0])
            require(b._terminal(intent,view.residue)[1]==raw)
        else:
            require(b._terminal(intent)[1]==raw)
        require(intent['profile']==c.digest(owner[:2]) and Path(games[view.name]['cloud'])==view.cache)
        require(c.digest(b._encode(intent))==view.evidence and intent['operation']==view.operation)
        require(view.created==intent['created'] and view.parent==intent['parent'])
        require(conn.execute('PRAGMA data_version').fetchone()==revision)
        return True


def cancel(db,view,*,guard,confirm=None):
    """Confirm only the reviewed operation. An exception may mean lost acknowledgment."""
    require(type(view) is Review)
    return _retire(db,view,guard,confirm,False)


def retain(db,view,*,guard,confirm=None):
    """Release only the reservation. Keep the unverified object in place."""
    require(type(view) is PartialReview)
    return _retire(db,view,guard,confirm,True)


def _retire(db,view,guard,confirm,partial):
    require(confirm is not None)
    prefix = b.PREFIX+c.digest([db.device,view.name])
    with coordination.exclusive(db,c.digest(prefix)[:32]) as lock, archive._reader(db) as conn:
        require(guard() is True and 0<=monotonic()-view.issued<=120)
        require(_preliminary(db,view.name,conn,partial,observed=view.observed)==view)
        require(confirm(view) is True and guard() is True)
        # Never hold the DB-wide interlock across human confirmation.
        with b._interlock(db) as shared:
            fresh,args,terminal = _inspect(db,view.name,conn,partial,observed=view.observed)
            require(fresh==view and guard() is True)
            lock()
            shared()
            require(0<=monotonic()-view.issued<=120)
            b._cas(*args,terminal=terminal,guard=guard)
            # After commit, any failure requires recorded() inspection, never a retry.
            require(guard() is True)
            require(b._raw(conn,terminal[0])==terminal[1] and b._raw(conn,args[2]) is None)
            b._context(db,view.name,conn,observed=view.observed)
            require(guard() is True)
            # Final ACK snapshot after the last callback. A disjoint B may have changed.
            revision = conn.execute('PRAGMA data_version').fetchone()
            _,_,key,_,_,expected,_,_,stamps = args
            games,owner,binding = b._context(db,view.name,conn,observed=view.observed)
            require(binding==expected[2] and b._same_profile(view.name,expected,games,owner))
            require(b._raw(conn,terminal[0])==terminal[1] and b._raw(conn,key) is None)
            require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
            require(conn.execute('PRAGMA data_version').fetchone()==revision)
    return view.operation
