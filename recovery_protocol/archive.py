"""Experimental sibling archival only. Requires the caller's single coordinator."""
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace, field
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from time import monotonic

from rescate_local import _publish
from . import classifier as c, pending, registry as r, retirement
from .classifier import require


@dataclass(frozen=True)
class Plan:
    operation: str
    context: str
    objects: tuple  # (source, target, 'absent' | 'origin' | 'archived')
    issued: float = field(compare=False)


class UnverifiedArchive(OSError):
    """A move was attempted. Keep OPEN, inspect again before doing anything."""


def _inspect(db, name, conn, *, proof=None):
    revision = conn.execute('PRAGMA data_version').fetchone()
    path = Path(db.path).absolute()
    pin = c.physical_path(path)
    require(pin[-1] and path.stat().st_nlink == 1)
    games, owner, rows, old = c.read(db,name)
    game = games[name]
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    required = {'committed','archive-open'}
    require(not index.review and required <= index.reasons[name] <= required | {'notice','previous'})
    require(not old and len(rows)==1)
    profile, slots, op, phase, raw, seal = row = rows[0]
    receipt = conn.execute("SELECT evidence,seal FROM retirement_v2 WHERE operation=? AND phase='open'",
                           (op,)).fetchone()
    require(receipt and phase=='committed')
    evidence = json.loads(receipt[0])
    require(evidence['row']==list(row) and evidence['db']==json.loads(c.encode(pin)))
    record = json.loads(raw)
    items = c.roots(game)
    c.isolated(games,name)
    c.validate_roots(game)
    c.app.check_overlap(name,game,{k:v for k,v in games.items() if k!=name})
    require(c.keys(owner,items)==(profile,slots) and c.context(owner,items,game)==record['after'])
    pairs, absent, _ = retirement._layout(games,game,items,op,record)
    watched = absent | {p for src,dst,_ in pairs for p in (src,dst)}
    watched.update([Path(game['cloud'])/record['version'],*(p for p,_ in items)])
    stamps = {p:r._stamp(p) for p in watched}
    require(all(stamps[p][0][-1] is None for p in absent))
    for p, kind in items:
        _, attrs = stamps[p]
        require(attrs and (stat.S_ISDIR(attrs[0]) if kind=='folder' else
                           stat.S_ISREG(attrs[0]) and attrs[-1]==1))

    objects = []
    moving = False
    for i,(src,dst,present) in enumerate(pairs):
        a,b = stamps[src][0],stamps[dst][0]
        stored = evidence['objects'][i]
        require(stored[:2]==[src.name,dst.name] and a[:-1]==b[:-1])
        if not present:
            require(a[-1] is None and b[-1] is None and c.encode(a)==c.encode(stored[2]))
            objects.append((src,dst,'absent'))
            continue
        require((a[-1] is None) != (b[-1] is None))
        archived = b[-1] is not None
        require(not (archived and moving))
        moving = not archived
        current = dst if archived else src
        actual = stamps[current][0]
        require(c.encode(actual)==c.encode(stored[2]))
        require(actual[-1][0]==actual[-2][0])
        if i==len(items):
            require(c.digest([*row[:-1],actual])==seal)
            c.check_notice(current,actual,op,record)
        else:
            options = {} if proof is None else {'stats':proof['stats']}
            require(c.state(current,items[i][1],**options)==record['prior'][i])
        objects.append((src,dst,'archived' if archived else 'origin'))

    source, files = c.source(game,record['version'])
    require(source==record['source'] and game.get('id')==record['version']
            and game.get('base')==files and game.get('manual_restore') is True)
    require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
    require(c.physical_path(path)==pin and db.device==owner[0])
    require(conn.execute('PRAGMA data_version').fetchone()==revision)
    if proof is not None:
        proof.update(pin=pin,revision=revision,games=games,owner=owner,row=row,
                     receipt=(op,profile,slots,'open',*receipt),stamps=stamps)
    return Plan(op,c.digest([owner,games,receipt]),tuple(objects),monotonic())


def _reader(db):
    path = Path(db.path).absolute()
    require(c.physical_path(path)[-1] and path.is_file() and path.stat().st_nlink==1)
    return closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.05))


def plan(db,name):
    with _reader(db) as conn:
        return _inspect(db,name,conn)


def _move(src,dst):
    if os.name=='nt':
        import ctypes
        move = ctypes.WinDLL('kernel32',use_last_error=True).MoveFileExW
        move.argtypes = [ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint32]
        move.restype = ctypes.c_int
        if not move(str(src),str(dst),8):  # WRITE_THROUGH, no replace or copy
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        _publish(src,dst)  # renameat2 NOREPLACE, or fail closed


def _sync(parent):
    if os.name!='nt':
        fd = os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def _exclusive(fresh):
    """Serialize cooperating archive writers without creating a lock file."""
    src,dst,state = fresh.objects[-1]
    with _notice_lock(fresh.operation, dst if state=='archived' else src):
        yield


@contextmanager
def _notice_lock(operation, notice):
    """Shared by PREPARED publication and subsequent archival/closure."""
    if sys.platform=='linux':
        import fcntl
        fd = os.open(notice,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            st = os.fstat(fd)
            require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and
                    c.physical_path(notice)[-1]==(st.st_dev,st.st_ino))
            yield
        finally:
            os.close(fd)
    elif os.name=='nt':
        import ctypes
        kernel = ctypes.WinDLL('kernel32',use_last_error=True)
        create = kernel.CreateMutexW
        create.argtypes = [ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
        create.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        ctypes.set_last_error(0)
        handle = create(None,0,'Local\\SavePhoenixArchive-'+operation)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        try:
            require(error==0)  # keep the unique named handle alive, never wait
            yield
        finally:
            kernel.CloseHandle(handle)
    else:
        raise OSError('exclusive archive unavailable')


def archive(db,name,reviewed,*,confirm,guard):
    """Return a verified all-archived plan, still OPEN. No background retries."""
    require(type(reviewed) is Plan and 0<=monotonic()-reviewed.issued<=120)
    initial = plan(db,name)
    require(initial==reviewed)
    attempted = False
    try:
        with _exclusive(initial), _reader(db) as conn:
            require(guard() is True and confirm(initial) is True)
            expected = initial
            for i in range(len(expected.objects)):
                if expected.objects[i][2]!='origin':
                    continue
                require(guard() is True)
                fresh = _inspect(db,name,conn)
                require(fresh==expected)
                src,dst,_ = fresh.objects[i]
                attempted = True
                _move(src,dst)
                _sync(dst.parent)
                updated = fresh.objects[:i]+((src,dst,'archived'),)+fresh.objects[i+1:]
                expected = replace(fresh,objects=updated)
                require(guard() is True and _inspect(db,name,conn)==expected)
            # A previous process may have exited between rename and directory flush.
            require(guard() is True)
            final = _inspect(db,name,conn)
            require(final==expected and all(s!='origin' for _,_,s in final.objects))
            for parent in {dst.parent for _,dst,s in final.objects if s=='archived'}:
                _sync(parent)
            require(_inspect(db,name,conn)==final)
            return final
    except Exception as exc:
        if attempted:
            raise UnverifiedArchive('pending-review') from exc
        raise
