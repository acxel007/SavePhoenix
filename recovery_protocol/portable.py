"""Local R2 history export. Each version and its descriptor publish together.

The caller chooses an existing local folder, pins it before dispatch and passes
the reviewed operations.View. A failure may leave complete versions or a
.partial directory. Neither is removed or overwritten on retry.
"""
from contextlib import contextmanager
import stat
import hashlib
import json
import os
from pathlib import Path
from typing import NamedTuple
import re
import shutil
import uuid

from ubicaciones import validate_feedback_path, check_private_name
from . import archive, classifier as c, lineage, local_backup as b, operations, registry
from .classifier import require


def usb_volume(path,api=None):
    """Drive letters only. For DRIVE_FIXED ask STORAGE_DEVICE_DESCRIPTOR.BusType."""
    import ctypes as ct
    if not re.fullmatch(r'[A-Za-z]:\\',path):return False
    if api is None:
        if os.name!='nt':return False
        api=ct.WinDLL('kernel32')
    kind=api.GetDriveTypeW(path)
    if kind in (0,1):raise OSError()
    if kind!=3:return kind==2
    api.CreateFileW.restype=ct.c_void_p
    handle=api.CreateFileW('\\\\.\\'+path[:2],0,3,None,3,0,None)
    if handle in (None,ct.c_void_p(-1).value):raise OSError()
    handle=ct.c_void_p(handle)
    try:
        query=ct.create_string_buffer(12)  # StorageDeviceProperty, PropertyStandardQuery
        buf=ct.create_string_buffer(4096)
        count=ct.c_uint32()
        if not api.DeviceIoControl(handle,0x2d1400,query,len(query),buf,len(buf),ct.byref(count),None):
            raise OSError()
        if count.value<32 or int.from_bytes(buf.raw[4:8],'little')<32:raise OSError()
        bus=int.from_bytes(buf.raw[28:32],'little')
        if not bus:raise OSError()
        return bus==7  # BusTypeUsb
    finally:
        api.CloseHandle(handle)


def _volume_root(folder):
    return folder==folder.parent


def destination(folder):
    folder = Path(folder)
    require(folder.is_absolute() and '..' not in folder.parts)
    if _volume_root(folder):require(usb_volume(str(folder)))
    require(not any(p.casefold().startswith('.savephoenix-v2-') for p in folder.parts))
    pin = c.physical_path(folder)
    require(pin[-1] and folder.is_dir())
    return pin


_ANCHORED = os.open in os.supports_dir_fd and hasattr(os, 'O_NOFOLLOW')


@contextmanager
def _new_file(path,pin):
    """Anchor creation where supported and check the open handle on every write."""
    folder = path.parent
    require(destination(folder)==pin)
    directory = None
    try:
        if _ANCHORED:
            directory = os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            st = os.fstat(directory)
            require((st.st_dev,st.st_ino)==pin[-1])
            fd = os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=directory)
            stream = os.fdopen(fd,'wb',buffering=0)
        else:
            stream = path.open('xb',buffering=0)
        with stream:
            def write(data):
                st = os.fstat(stream.fileno())
                require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==stream.tell())
                require(c.physical_path(path)==pin+((st.st_dev,st.st_ino),))
                require(stream.write(data)==len(data))
            yield write
            os.fsync(stream.fileno())
    finally:
        if directory is not None:os.close(directory)


def _stream(path,stamp,excluded,guard,out=None):
    require(b._residue(stamp)[0] not in excluded and registry._stamp(path)==stamp)
    digest = hashlib.sha256()
    with path.open('rb') as source:
        require(os.path.samestat(os.fstat(source.fileno()),path.lstat()) and registry._stamp(path)==stamp)
        while chunk:=source.read(1024*1024):
            require(guard() is True)
            digest.update(chunk)
            if out is not None:out(chunk)
    require(registry._stamp(path)==stamp)
    return digest.hexdigest()


def export_history(db,view,folder,pin,alias,*,guard):
    """Return (game directory, added, already verified) only after final checks."""
    folder = Path(folder)
    alias = c.app.export_alias(alias)
    name = view.name
    require(guard() is True and destination(folder)==pin)
    with operations.admit(db,view,'usb') as check, archive._reader(db) as conn:
        games,owner = db._restore_context(conn,name)
        g = games[name]
        key = g['game_key']
        require(re.fullmatch('[a-f0-9]{64}',key) and not c.app.manual_data(g))
        require('account' not in g and not any(g.get(k) for k in ('mirror','external','drive_root','drive_folder','pending_upload')))
        cache = Path(g['cloud'])
        sources = lineage._inventory(cache)
        require(sources)
        profile = alias+'-'+c.digest(owner[2] or db.device)[:12]
        title = re.sub(r'[^\w -]','_',name)[:30].strip() or 'Game'
        shared = folder/'SavePhoenix'
        game = shared/profile/(title+'-'+key[:16])
        directories = {}
        verified = {}
        def safe():
            require(guard() is True)
            check()
            require(destination(folder)==pin)
            require(all(c.physical_path(p)==s for p,s in directories.items()))
            require(lineage._inventory(cache)==sources)
            current,who = db._restore_context(conn,name)
            require(b._same_profile(name,(games,owner),current,who))
            validate_feedback_path(folder/'index.json',current.values(),removable=True)
            # A volume has no leaf. Reserve the whole library subtree there.
            dest = b._chains(shared if _volume_root(folder) else folder)
            b._separate([dest],[b._chains(Path(db.path).absolute())])
            for other in current.values():
                b._separate([dest],b._configured(other))
            for raw, in conn.execute('SELECT value FROM meta WHERE key GLOB ?',(b.PREFIX+'*',)):
                b._separate([dest],json.loads(raw)[0]['claims'])
            for raw, in conn.execute('SELECT value FROM meta WHERE key GLOB ?',(b.EMPTY+'*',)):
                b._separate([dest],json.loads(raw)[0]['reservation']['claims'][:1])
        safe()
        b._history(g,excluded=view.excluded,conn=conn,owner=owner)
        records = {}
        for path,stamp in sources.items():
            require(check(path)==stamp)
            index = c.app.info(path)
            require(set(index)<={'created','device','layout','game_key','files','parent','parents'})
            for field in ('device','created'):
                require(not re.search(r'[/\\:]' if field=='device' else r'[/\\]',index.get(field,'')))
            for rel in index['files']:
                for part in rel.split('/'):
                    check_private_name(part)
                    require(not c.app.private_part(part))
            sha = _stream(path,stamp,view.excluded,guard)
            descriptor = dict(format='savephoenix-local-v1',game_key=key,profile=profile,
                              version=path.name,sha256=sha,size=stamp[1][1])
            records[path] = sha,c.encode(descriptor).encode()
        for p in (shared,game.parent,game):
            safe()
            if c.physical_path(p)[-1] is None:
                p.mkdir()
                archive._sync(p.parent)
            directories[p] = destination(p)

        def verify(base,path):
            pins = {}
            sha,data = records[path]
            require(destination(base)==directories[base])
            require({p.name for p in base.iterdir()}=={path.name,'version.json'})
            for target,size,expected in ((base/path.name,sources[path][1][1],sha),
                                         (base/'version.json',len(data),hashlib.sha256(data).hexdigest())):
                stamp = registry._stamp(target)
                require(stamp[1] and stamp[1][1]==size)
                require(_stream(target,stamp,view.excluded,guard)==expected)
                pins[target] = stamp
            require(destination(base)==directories[base])
            return pins

        safe()
        present = set(game.iterdir())
        require(present<={game/p.stem for p in sources})
        missing = []
        for path in sources:
            base = game/path.stem
            if base in present:
                directories[base] = destination(base)
                verify(base,path)
            else:missing.append(path)
        required = sum(sources[p][1][1]+len(records[p][1])+8192 for p in missing)
        if shutil.disk_usage(game).free<required:raise OSError('insufficient space')
        for path in missing:
            safe()
            temp = game/('.'+uuid.uuid4().hex+'.partial')
            temp.mkdir()
            directories[temp] = destination(temp)
            sha,data = records[path]
            require(check(path)==sources[path] and destination(temp)==directories[temp])
            with _new_file(temp/path.name,directories[temp]) as write:
                require(_stream(path,sources[path],view.excluded,guard,write)==sha)
            with _new_file(temp/'version.json',directories[temp]) as write:
                write(data)
            archive._sync(temp)
            pins = verify(temp,path)
            safe()
            require(set(temp.iterdir())==set(pins) and all(registry._stamp(p)==s for p,s in pins.items()))
            base = game/path.stem
            archive._move(temp,base)
            directories[base] = directories.pop(temp)
            archive._sync(game)
        safe()
        for path in sources:verified.update(verify(game/path.stem,path))
        safe()
        require(set(game.iterdir())=={game/p.stem for p in sources})
        require(all(registry._stamp(p)==s for p,s in verified.items()))
        return game,len(missing),len(present)


class IncompleteHistory(ValueError):pass
class DifferentGame(ValueError):pass


class ReviewReceipt(NamedTuple):
    summary: tuple
    folder: Path
    pin: tuple
    stamps: tuple
    context: tuple
    local: tuple

    def check_local(self):
        cache=self.summary[1]
        require(destination(cache)==self.context[2] and lineage._inventory(cache)==dict(self.local))

    def recheck(self):
        """Metadata check for display only. Never an import permit."""
        require(destination(self.folder)==self.pin)
        entries={}
        for path,stamp in self.stamps:
            entries.setdefault(path.parent,set()).add(path.name)
            require(registry._stamp(path)==stamp)
        for directory,names in entries.items():
            require({p.name for p in directory.iterdir()}==names)
        require(destination(self.folder)==self.pin)


def review_history(db,view,folder,pin,*,guard,selected=None,receipt=False):
    """Review one SavePhoenix/profile/game folder. Selection never grants write access."""
    return _review(db,view,folder,pin,guard,selected,receipt,None)


class HistoryConflict(ValueError):
    """Keep the current history and the portable library separate."""


class ImportReceipt(NamedTuple):
    approved: ReviewReceipt
    local: tuple

    def recheck(self):
        self.approved.recheck()
        self.approved._replace(local=self.local).check_local()
        require({path.name for path,_ in self.local}=={v[0] for v in self.approved.summary[2]})


def import_history(db,view,preview,*,consent,guard,receipt=False,boundary=None):
    """Copy into an unbound history or extend a verified linear prefix. No restoration or profile write.

    Consent runs before acquiring the lease. After any exception review again:
    complete parents and unpublished .partial files are deliberately preserved.
    """
    require(type(preview) is ReviewReceipt and preview.summary[-1] is not None)
    require(guard() is True and consent(preview) is True)
    return _review(db,view,preview.folder,preview.pin,guard,preview.summary[-1],receipt,preview,boundary)


def _review(db,view,folder,pin,guard,selected,receipt,approved,boundary=None):
    import nube
    import zipfile
    folder=Path(folder)
    profile=folder.parent.name
    require(folder.parent.parent.name=='SavePhoenix' and destination(folder)==pin)
    require(re.fullmatch(r'[\w -]{1,24}-[a-f0-9]{12}',profile))
    require(c.app.export_alias(profile[:-13])==profile[:-13])
    with operations.admit(db,view,'usb') as check, archive._reader(db) as conn:
        games,owner=db._restore_context(conn,view.name)
        game=games[view.name]
        key=game['game_key']
        require(re.fullmatch('[a-f0-9]{64}',key) and not c.app.manual_data(game))
        if not folder.name.endswith('-'+key[:16]):raise DifferentGame()
        def safe():
            require(guard() is True)
            if boundary is not None:require(boundary() is True)
            check()
            require(destination(folder)==pin)
            current,who=db._restore_context(conn,view.name)
            require(b._same_profile(view.name,(games,owner),current,who))
            source=b._chains(folder)
            b._separate([source],[b._chains(Path(db.path).absolute())])
            for other in current.values():b._separate([source],b._configured(other))
            for prefix in (b.PREFIX,b.EMPTY):
                for raw, in conn.execute('SELECT value FROM meta WHERE key GLOB ?',(prefix+'*',)):
                    row=json.loads(raw)[0]
                    b._separate([source],(row if prefix==b.PREFIX else row['reservation'])['claims'])
        safe()
        entries=set(folder.iterdir())
        if not entries:raise IncompleteHistory()
        nodes,stamps,versions={},{},[]
        assigned_base=None
        for base in sorted(entries):
            if base.name.endswith('.partial'):raise IncompleteHistory()
            path=base/(base.name+'.zip')
            meta=base/'version.json'
            require(nube.VERSION.fullmatch(path.name))
            stamps[base]=registry._stamp(base)
            require(destination(base)[:-1]==pin)
            if set(base.iterdir())!={meta,path}:raise IncompleteHistory()
            for file in (path,meta):
                stamps[file]=registry._stamp(file)
                require(b._residue(stamps[file])[0] not in view.excluded)
            safe()
            sha=_stream(path,stamps[path],view.excluded,guard)
            desc=c.encode(dict(format='savephoenix-local-v1',game_key=key,profile=profile,
                               version=path.name,sha256=sha,size=stamps[path][1][1])).encode()
            require(stamps[meta][1][1]==len(desc))
            require(_stream(meta,stamps[meta],view.excluded,guard)==hashlib.sha256(desc).hexdigest())
            require(registry._stamp(path)==stamps[path])
            with path.open('rb') as stream:
                require(os.path.samestat(os.fstat(stream.fileno()),path.lstat()) and registry._stamp(path)==stamps[path])
                with zipfile.ZipFile(stream) as z:
                    index=c.app._read_index(z)
                    if index.get('game_key')!=key or index.get('layout')!=c.app.layout(game):raise DifferentGame()
                    require(set(index)<={'created','device','layout','game_key','files','parent','parents'})
                    require(sum(i.file_size for i in z.infolist())<=16*1024**3)
                    for rel in index['files']:
                        member=z.getinfo('data/'+rel)
                        require(member.orig_filename==member.filename and
                                (member.external_attr>>16)&0o170000 in (0,0o100000))
                        for part in rel.split('/'):check_private_name(part)
                stream.seek(0)
                c.app.verify_cloud_zip(stream,key,lambda:require(guard() is True))
            parents=index.get('parents',[index['parent']] if index.get('parent') else [])
            require(len(parents)==len(set(parents)) and (not index.get('parent') or index['parent'] in parents))
            if path.name==game.get('id'):assigned_base=index['files']
            nodes[path.name]={'parents':parents}
            versions.append((path.name,tuple(parents),sha))
        if any(set(node['parents'])-nodes.keys() for node in nodes.values()):raise IncompleteHistory()
        heads,_=c.app.archive_graph([Path(k) for k in nodes],lambda p:nodes[p.name])
        require(selected is None or selected in nodes)
        safe()
        require(set(folder.iterdir())==entries and all(registry._stamp(f)==s for f,s in stamps.items()))
        summary=profile,Path(game['cloud']),tuple(versions),tuple(heads),selected
        if approved is None and not receipt:return summary
        cache=summary[1]
        local=lineage._inventory(cache)
        preview=ReviewReceipt(summary,folder,pin,tuple(stamps.items()),
                              (view.name,view.fingerprint,destination(cache)),tuple(sorted(local.items())))
        if approved is None:return preview
        require(approved==preview and not game.get('pending_backup') and 'account' not in game)
        require(not any(game.get(k) for k in ('mirror','external','drive_root','drive_folder','pending_upload','trial')))
        def checkpoint():
            safe()
            preview.recheck()
            require(destination(cache)==preview.context[2] and lineage._inventory(cache)==local)
        result=_copy_history(game,preview,local,view.excluded,guard,checkpoint,conn,owner,assigned_base)
        if receipt:return ImportReceipt(preview,tuple(sorted(local.items())))
        return result


def _check_subset(game,cache,graph,hashes,heads,local,excluded,guard,checkpoint,conn,owner,assigned_base):
    """Read-only preflight shared by USB publication and Drive review."""
    existing={p.name for p in local}
    missing=graph.keys()-existing
    if existing-graph.keys():
        raise HistoryConflict()
    checkpoint()
    for path,stamp in local.items():
        if not set(graph[path.name])<=existing or _stream(path,stamp,excluded,guard)!=hashes[path.name]:
            raise HistoryConflict()
    if missing and (game.get('id') or game.get('base') or 'local_branch' in game or game.get('manual_restore')):
        # The verified DAG has no missing parents. One tip and no merges make
        # every parent-closed local subset a prefix, even after a lost move ACK.
        current=game.get('id')
        if (not isinstance(current,str) or current not in existing or 'local_branch' in game or len(heads)!=1
                or any(len(parents)>1 for parents in graph.values())
                or c.encode(game.get('base'))!=c.encode(assigned_base)):
            raise HistoryConflict()
        checkpoint()
        if 'manual_restore' in game and (game['manual_restore'] is not True or
                not b._restored(conn,owner,game,c.state(cache/current,'file'))):
            raise HistoryConflict()
        checkpoint()
    return existing,missing


def _copy_history(game,preview,local,excluded,guard,checkpoint,conn,owner,assigned_base):
    from graphlib import TopologicalSorter
    _,cache,versions,_,_=preview.summary
    graph={name:parents for name,parents,_ in versions}
    hashes={name:sha for name,_,sha in versions}
    stamps=dict(preview.stamps)
    existing,missing=_check_subset(game,cache,graph,hashes,preview.summary[3],local,excluded,
                                   guard,checkpoint,conn,owner,assigned_base)
    def source(name):
        return preview.folder/Path(name).stem/name
    order=tuple(n for n in TopologicalSorter(graph).static_order() if n in missing)
    _publish(cache,preview.context[2],order,source,stamps,hashes,local,excluded,guard,checkpoint,checkpoint,'.usb-')
    return cache,len(missing),len(existing)


def _publish(cache,pin,order,source,stamps,hashes,local,excluded,guard,checkpoint,boundary,prefix):
    """Publish a verified parent-first subset. Preserve partials on every error."""
    required=sum(stamps[source(name)][1][1]+4096 for name in order)
    if shutil.disk_usage(cache).free<required:raise OSError('insufficient space')
    for name in order:
        boundary()
        src=source(name)
        tmp=cache/(prefix+uuid.uuid4().hex+'.partial')
        dst=cache/name
        with _new_file(tmp,pin) as write:
            require(_stream(src,stamps[src],excluded,guard,write)==hashes[name])
        staged=registry._stamp(tmp)
        require(_stream(tmp,staged,excluded,guard)==hashes[name])
        boundary()
        require(registry._stamp(tmp)==staged)
        archive._move(tmp,dst)
        archive._sync(cache)
        local[dst]=registry._stamp(dst)
        require(local[dst][0]==staged[0])
        checkpoint()
    for path,stamp in local.items():
        require(_stream(path,stamp,excluded,guard)==hashes[path.name])
    checkpoint()
