"""Experimental PG -> durable intent -> isolated stages -> PREPARED only."""
from contextlib import contextmanager
import sys
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
from time import monotonic
import uuid
import zipfile

from . import archive, classifier as c, closure, pending, prepared, registry as r, retirement
from .classifier import require


@dataclass(frozen=True)
class Review:
    name: str
    operation: str
    version: str
    items: tuple
    context: str
    size: int
    issued: float = field(default_factory=monotonic, compare=False)


class InspectPending(OSError):
    """Attempted durable admission. Read the index again, never retry blindly."""


def _target(key, items, stages):
    if len(items)==1 and items[0][1]=='folder':
        i, relative = 0, key
    else:
        number, relative = key.split('/', 1)
        i = int(number)
    root = stages[i]
    if items[i][1]=='file':
        require(relative=='slot')
        return root
    result = root.joinpath(*relative.split('/'))
    require(root in result.parents and '..' not in result.parts)
    return result


def _context(db, name, op, version, intent=None):
    games, owner, rows, legacy = c.read(db,name)
    require(not legacy and rows == ([] if intent is None else [intent]))
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    require(index.schema=='v2' and not index.review and
            index.reasons[name] == (set() if intent is None else {'staging'}))
    g = games[name]
    c.isolated(games,name)
    c.validate_roots(g)
    c.app.check_overlap(name,g,{k:v for k,v in games.items() if k!=name})
    items = c.roots(g)
    temp, stages = r.staging(items,op)
    pairs, absent, _ = retirement._layout(games,g,items,op,{'prior':[None]*len(items)})
    working = {temp,*stages}
    if intent is not None:
        absent -= working
    absent.update(p for a,b,_ in pairs for p in (a,b))
    for other in games.values():
        data, reserved = c.namespace(other,foreign=True)
        data.append(c.footprint(c.foreign_location(Path(other['save']))))
        for path in working:
            chain = c.footprint(path)
            require(all(chain[-1] not in t and t[-1] not in chain for t in data+reserved))
    require(r.retired_stages_clear(absent))
    require(re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',version))
    source = Path(g['cloud'])/version
    stamps = {p:r._stamp(p) for p in [source, *(p for p,_ in items)]}
    attrs = stamps[source][1]
    require(attrs and stat.S_ISREG(attrs[0]) and attrs[-1]==1)
    for root,_ in items:
        require(root.parent.is_dir() and os.access(root.parent,os.W_OK))
        dev = root.parent.stat().st_dev
        require(not stamps[root][1] or root.stat().st_dev==dev)
    pin = c.physical_path(Path(db.path).absolute())
    binding = c.digest([pin, games, owner, [*stamps.values()]])
    return games, owner, items, source, temp, stages, absent, binding


def _review(db,name,op,version):
    games, owner, items, source, temp, stages, _, binding = _context(db,name,op,version)
    g = games[name]
    sizes = {}
    with zipfile.ZipFile(source) as z:
        files = c.app.verified_index(g,z)['files']
        for key in files:
            _target(key,items,stages)
            info = z.getinfo('data/'+key)
            require(info.orig_filename==info.filename and
                    (info.external_attr>>16)&0o170000 in (0,0o100000))
            parent = stages[0 if len(items)==1 else int(key.partition('/')[0])].parent
            sizes[parent] = sizes.get(parent,0)+info.file_size
    space = {}
    for parent,size in sizes.items():
        device = parent.stat().st_dev
        space[device] = space.get(device,0)+size
        require(shutil.disk_usage(parent).free >= space[device]+4096)
    fingerprint, verified = c.source(g,version)
    require(verified==files)
    record = dict(before=c.context(owner,items,g), after=c.context(owner,items,
                  dict(g,id=version,base=files,manual_restore=True)), version=version,
                  source=fingerprint, prior=[c.state(p,k) for p,k in items])
    values = (*c.keys(owner,items),op,'staging',c.encode(record))
    intent = (*values,c.digest(values))
    require(_context(db,name,op,version)[-1]==binding)
    return Review(name,op,version,tuple(items),c.digest([binding,intent]),sum(sizes.values())), intent, record, binding


def review(db,name,version):
    return _review(db,name,uuid.uuid4().hex,version)[0]


def _cas(db, view, intent, record, binding, complete=None):
    name, op, version = view.name, view.operation, view.version
    old = intent if complete else None
    with archive._reader(db) as observer:
        revision = observer.execute('PRAGMA data_version').fetchone()
        games,owner,items,source,temp,stages,absent,current = _context(db,name,op,version,old)
        require(current==binding)
        retired = r._retired(db,intent[1])
        historical = tuple(r.retired_stages(items,retired))
        watched = absent | {source,temp,*stages,*(p for p,_ in items)}
        stamps = {p:r._stamp(p) for p in watched}
        stats = {}
        require([c.state(p,k,stats=stats) for p,k in items]==record['prior'])
        fingerprint,files = c.source(games[name],version)
        require(fingerprint==record['source'])
        new = intent
        if complete:
            installed, notice_pin = complete
            staged = [(p,k) for p,(_,k) in zip(stages,items)]
            require([c.state(p,k,stats=stats) for p,k in staged]==installed['installed'])
            require(c.app.fingerprints(staged)==files)
            c.check_notice(temp,notice_pin,op,installed)
            values = (*intent[:3],'prepared',c.encode(installed))
            new = (*values,c.digest([*values,notice_pin]))
        dbpin = c.physical_path(Path(db.path).absolute())
        require(_context(db,name,op,version,old)[-1]==binding)
        require(all(closure._stat(p.lstat())==closure._stat(st) for p,st in stats.items()))
        with r._validated_write(db,intent[1],retired) as conn:
            def check(expected):
                require(observer.execute('PRAGMA data_version').fetchone()==revision)
                require(c.physical_path(Path(db.path).absolute())==dbpin)
                require(db._restore_context(conn,name)==(games,owner))
                r._unused(conn,op,*intent[:2])
                require(conn.execute('SELECT * FROM recovery_v2 WHERE profile=? OR slots=? OR operation=?',
                                     intent[:3]).fetchall()==([expected] if expected else []))
                require(r.retired_stages_clear(historical) and r.retired_stages_clear(absent))
                require(all(r._stamp(p)==stamp for p,stamp in stamps.items()))
                if complete:
                    c.check_notice(temp,notice_pin,op,installed)
            check(old)
            if complete:
                conn.execute("""UPDATE recovery_v2 SET phase=?,record=?,seal=?
                    WHERE profile=? AND slots=? AND operation=? AND phase=? AND record=? AND seal=?""",
                    (*new[3:],*intent))
            else:
                conn.execute('INSERT INTO recovery_v2 VALUES (?,?,?,?,?,?)',new)
            require(conn.total_changes==1)
            check(new)


def _copy(game,source,items,stages,check,fingerprint):
    dirs = {}
    def create(path):
        if path in dirs:
            require(c.physical_path(path)==dirs[path])
            return
        if path not in stages:
            create(path.parent)
        path.mkdir()
        dirs[path] = c.physical_path(path)

    pins = {}
    last = monotonic()
    def pulse():
        nonlocal last
        if monotonic()-last >= .25:
            check()
            last = monotonic()

    with zipfile.ZipFile(source) as z:
        require(os.path.samestat(source.lstat(),os.fstat(z.fp.fileno())))
        # Bind extraction to the open descriptor, including replacement with identical bytes.
        st = os.fstat(z.fp.fileno())
        z.fp.seek(0)
        digest = hashlib.sha256()
        while block := z.fp.read(1024*1024):
            pulse()
            digest.update(block)
        require(c.digest([('.', (st.st_dev,st.st_ino),digest.hexdigest())])==fingerprint)
        files = c.app.verified_index(game,z)['files']
        check()
        for p,(_,kind) in zip(stages,items):
            if kind=='folder':
                create(p)
        for key,expected in files.items():
            pulse()
            dst = _target(key,items,stages)
            if dst not in stages:
                create(dst.parent)
            digest = hashlib.sha256()
            with z.open('data/'+key) as src, dst.open('xb') as out:
                pins[dst] = c.physical_path(dst)
                require(os.path.samestat(dst.lstat(),os.fstat(out.fileno())))
                while block := src.read(1024*1024):
                    pulse()
                    out.write(block)
                    digest.update(block)
                require(digest.hexdigest()==expected)
                out.flush()
                os.fsync(out.fileno())
    check()
    for path,pin in reversed(list(dirs.items())):
        require(c.physical_path(path)==pin)
        archive._sync(path)
    for parent in {p.parent for p in stages}:
        archive._sync(parent)
    require(all(c.physical_path(p)==pin for p,pin in pins.items()))
    staged = [(p,k) for p,(_,k) in zip(stages,items)]
    require(c.app.fingerprints(staged)==files)
    stats = {}
    installed = [c.state(p,k,stats=stats) for p,k in staged]
    require(stats.keys()==dirs.keys() | pins.keys())
    require(all(c.physical_path(p)==pin for p,pin in {**dirs,**pins}.items()))
    return installed


@contextmanager
def _exclusive(op):
    """No file or notice required. Never wait for another coordinator."""
    require(re.fullmatch('[0-9a-f]{32}',op))
    if sys.platform=='linux':
        import socket
        with socket.socket(socket.AF_UNIX) as lock:
            lock.bind('\0SavePhoenix-stage-'+op)
            yield
    elif os.name=='nt':
        # Different prefix from the nested notice lock.
        with archive._notice_lock('stage-'+op,None):
            yield
    else:
        raise OSError('exclusive staging unavailable')


def stage(db, reviewed, *, guard, confirm=None):
    require(type(reviewed) is Review)
    with _exclusive(reviewed.operation):
        return _stage(db,reviewed,guard,confirm)


def _stage(db, reviewed, guard, confirm):
    require(type(reviewed) is Review and 0<=monotonic()-reviewed.issued<=120)
    args = (db,reviewed.name,reviewed.operation,reviewed.version)
    require(guard() is True and _review(*args)[0]==reviewed)
    require(confirm is not None and confirm(reviewed) is True and guard() is True)
    view,intent,record,binding = _review(*args)
    require(view==reviewed and 0<=monotonic()-reviewed.issued<=120)
    try:
        _cas(db,view,intent,record,binding)
        def check():
            require(guard() is True)
            context = _context(*args,intent)
            require(context[-1]==binding)
            return context
        games,_,items,source,temp,stages,_,_ = check()
        require(r.retired_stages_clear([temp,*stages]))
        installed = _copy(games[view.name],source,items,stages,check,record['source'])
        require(all(installed))
        complete = dict(record,installed=installed)
        check()
        with temp.open('xb') as out:
            pin = c.physical_path(temp)
            require(os.path.samestat(temp.lstat(),os.fstat(out.fileno())))
            out.write(c.notice(view.operation,complete))
            out.flush()
            os.fsync(out.fileno())
        archive._sync(temp.parent)
        with archive._notice_lock(view.operation,temp):
            check()
            _cas(db,view,intent,record,binding,(complete,pin))
            result = prepared.plan(db,view.name)
            require(result.operation==view.operation and result.notice=='temporary')
            return result
    except Exception as exc:
        raise InspectPending('inspect-pending') from exc
