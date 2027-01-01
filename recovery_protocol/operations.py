"""Experimental R3 admission. No payload reads, engine dispatch or automation."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3

from . import archive, classifier as c, coordination, local_backup as b, metadata, pending, registry as r
from .classifier import require

_RESCUE = {'legacy-marker','legacy-proof','previous','notice','staging','prepared',
           'committed','archive-open','parent-review','pending-backup','incomplete'}
_NORMAL = {'backup','history','transfer','restore','edit','usb'}


@dataclass(frozen=True)
class View:
    name: str
    reasons: frozenset
    fingerprint: str = ''
    operation: str | None = None
    excluded: frozenset = frozenset()
    connected: bool = False
    prepared_version: str | None = None

    def allows(self, action, operation=None):
        if action == 'diagnose':
            return operation is None  # this view only
        if not self.fingerprint:
            return False
        if action == 'reconcile':
            return self.reasons == {'r2-prepared'} and operation == self.operation
        if operation is not None:
            return False
        if action == 'rescue':
            return self.reasons <= _RESCUE
        return not self.reasons and (action in _NORMAL or (action=='drive' and self.connected))


def _intent(db,conn,games,owner):
    # Validate shapes even for orphan claims. Only derive physical object
    # names under the selected profile's trusted cache.
    rows = metadata._rows(conn,'SELECT value FROM meta WHERE key GLOB ?', (b.PREFIX+'*',))
    metadata._rows(conn,'SELECT value FROM meta WHERE key GLOB ?', (b.EMPTY+'*',))
    b._reservations(conn,games,owner)
    g = games[owner[1]]
    profile = c.digest(owner[:2])
    seen,excluded = set(),set()
    intent = None
    for raw, in rows:
        obj = json.loads(raw)[0]
        fields = obj.copy()
        if fields['phase']=='prepared':
            fields['phase']='reserved'
            require(re.fullmatch('[0-9a-f]{64}',fields.pop('proof')))
            if 'source_ids' in fields:
                ids = fields.pop('source_ids')
                require(isinstance(ids,list) and ids and ids==sorted(set(ids)))
                require(all(re.fullmatch('[0-9a-f]{64}',i) for i in ids))
        b._reserved(fields)
        require(obj['profile'] not in seen)
        seen.add(obj['profile'])
        b._paths(Path(g['cloud']),obj)
        if obj['profile']==profile:
            intent = obj
    terminals = b._terminal_stamps(conn,owner,g,intent,excluded=excluded)
    stamps = [(str(p),s) for p,s in terminals.items()]
    if intent:
        prepared = intent['phase']=='prepared'
        # Older PREPARED cannot prove separation from retained identities.
        # Apply this veto only to the intent being reconciled.
        if prepared and excluded:
            require('source_ids' in intent and excluded.isdisjoint(intent['source_ids']))
        require(intent['binding']==b._binding(db,owner,g))
        tmp,target = b._paths(Path(g['cloud']),intent)
        pair = [r._stamp(p) for p in (tmp,target)]
        present = [s for s in pair if s[1] is not None]
        require(len(present)==1 if prepared else pair[1][1] is None)
        for stamp in present:
            require(b._residue(stamp)[0] not in excluded)
        stamps.extend([(str(tmp),pair[0]),(str(target),pair[1])])
    return intent,frozenset(excluded),sorted(stamps)


def _revision(conn):
    return conn.execute('PRAGMA data_version').fetchone()


def _pins(db,g):
    return (c.physical_path(Path(db.path).absolute()),sorted(b._configured(g)),
            c.physical_path(Path(g['exe'])) if g.get('exe') else None)


def _inspect(db,name,conn):
    rev = _revision(conn)
    conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,2**22)
    metadata._rows(conn,'SELECT profile FROM games WHERE device_id=?',(db.device,))
    games,owner = db._restore_context(conn,name)
    g = games[name]
    pins = _pins(db,g)
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    if index.review or index.rejected:
        return View(name,frozenset({index.review or 'unverified'}))
    reasons = set(index.reasons[name])
    if name in index.parent_review:
        reasons.add('parent-review')
    if g.get('pending_backup'):
        reasons.add('pending-backup')
    if g.get('account') and index.owner and g['account']!=index.owner:
        reasons.add('account')
    if reasons - _RESCUE:
        return View(name,frozenset(reasons))
    c.isolated(games,name)
    c.app.validate_roots(g)
    if g.get('trial'):
        reasons.add('trial')
    if (not Path(g['cloud']).is_dir() or not g.get('game_key') or
            any(not (p if k=='folder' else p.parent).is_dir() for p,k in c.roots(g))):
        reasons.add('incomplete')
    intent,excluded,stamps = _intent(db,conn,games,owner)
    if intent:
        reasons.add('r2-'+intent['phase'])
    require(rev==_revision(conn) and pins==_pins(db,g))
    root = dict(owner[3]).get(index.owner)
    return View(name,frozenset(reasons),c.digest([owner,g,pins,intent,stamps]),
                intent and intent['operation'],excluded,
                bool(root and root[0] and root[0]==g.get('drive_root') and
                     g.get('account')==index.owner and g.get('drive_folder')),
                b._paths(Path(g['cloud']),intent)[1].name if intent and intent['phase']=='prepared' else None)


def inspect(db,name):
    try:
        with archive._reader(db) as conn:
            return _inspect(db,name,conn)
    except sqlite3.Error as exc:
        reason = 'busy' if getattr(exc,'sqlite_errorcode',None) in (5,6) else 'database'
    except (RuntimeError,ValueError,OSError,KeyError,TypeError,AttributeError,IndexError):
        reason = 'unverified'
    return View(name,frozenset({reason}))


@contextmanager
def _locked(db,view,action,operation=None):
    """After consent only. Yield a checkpoint; pass each input before opening."""
    require(action!='diagnose' and view.allows(action,operation))
    key = c.digest(b.PREFIX+c.digest([db.device,view.name]))[:32]
    require(inspect(db,view.name)==view)
    with coordination.exclusive(db,key) as lock, b._interlock(db) as shared:
        with archive._reader(db) as reader:
            revision = _revision(reader)
            profile = db._restore_context(reader,view.name)[0][view.name]
            require(_inspect(db,view.name,reader)==view and _revision(reader)==revision)
        cache = Path(profile['cloud'])
        roots = c.roots(profile)
        live = True

        def check(path=None):
            require(live)
            lock()
            shared()
            require(inspect(db,view.name)==view)
            if path is not None:
                # Only ordinary local inputs. Dedicated rescue/stage validators remain mandatory.
                path = Path(path)
                c.canonical(path)
                pg = path.parent==cache and re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',path.name)
                active = any(path==root if kind=='file' else root in path.parents for root,kind in roots)
                require((pg and action not in ('edit','rescue')) or
                        (active and action in ('backup','rescue')))
                stamp = r._stamp(path)
                require(b._residue(stamp)[0] not in view.excluded)
                return stamp

        try:
            yield check
        finally:
            live = False


@contextmanager
def admit(db,view,action,*,operation=None):
    """Read lease, not an engine permit. Recheck at each consumption boundary."""
    with _locked(db,view,action,operation) as check:
        check()
        yield check
        check()


def edit(db,view,changes):
    """First narrow CAS: pause observation or change a manual single save folder."""
    require(type(changes) is dict and changes and changes.keys() <= {'observe','save'})
    require(changes.get('observe',False) is False)
    name = view.name
    with _locked(db,view,'edit') as check, archive._reader(db) as reader:
        rev = _revision(reader)
        games,owner = db._restore_context(reader,name)
        g = games[name]
        updated = dict(g,**changes)
        if 'save' in changes:
            require(type(updated['save']) is str and g.get('mode')=='manual'
                    and not g.get('locations') and not g.get('external') and not g.get('id')
                    and not g.get('base') and not g.get('account') and not g.get('mirror')
                    and not updated.get('observe') and Path(updated['save']).is_dir())
        future = dict(games,**{name:updated})
        check()
        index = pending.inspect(db,expected=games,proposed=future)
        require(not index.rejected and not index.automation_blocked(name))
        c.isolated(future,name)
        c.app.validate_roots(updated)
        _,_,terms = _intent(db,reader,future,owner)
        stamps = {Path(path):stamp for path,stamp in terms}
        pins = [_pins(db,item) for item in (g,updated)]
        for item in (g,updated):
            stamps.update(b._gate_stamps(db,owner,item))
        raw, = reader.execute('SELECT profile FROM games WHERE device_id=? AND name=?',
                              (db.device,name)).fetchone()
        check()
        path = Path(db.path).absolute()
        with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=.05)) as conn,conn:
            conn.execute('PRAGMA synchronous=FULL')
            conn.execute('BEGIN IMMEDIATE')
            metadata._profile_store(conn,db.device)
            require(_revision(reader)==rev)

            def verify(mapping):
                require(c.encode(db._restore_context(conn,name))==c.encode((mapping,owner)))
                require(pins==[_pins(db,item) for item in (g,updated)])
                require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))

            verify(games)
            conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=? AND profile=?',
                         (json.dumps(updated,ensure_ascii=False,allow_nan=False),db.device,name,raw))
            require(conn.total_changes==1)
            verify(future)
    return updated
