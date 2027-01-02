"""Explicit Drive selection -> isolated local PG chain. Never imports or extracts.

Keep the reviewed session alive. A failed operation leaves an untrusted
private directory beside the store, never reused or automatically removed.
An empty swap before the first post-mkdir observation cannot be ruled out
without atomic create-and-open. External changes after checks remain possible.
Only a returned receipt may be reviewed again, never a discovered directory.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from typing import NamedTuple
import uuid
import zipfile

import drive_folders as drive
from ubicaciones import check_private_name
from . import archive, classifier as c, drive_review as remote, local_backup as b, operations, portable, registry
from .classifier import require
from . import drive_catalog, drive_eligibility as eligibility

_FILE=16*1024**3
_TOTAL=32*1024**3
_COUNT=64


class Part(NamedTuple):
    version: remote.Version
    parents: tuple[str,...]
    stamp: tuple


class _CatalogSource(NamedTuple):
    """The remote identity is never substituted into the local game row."""
    plan: eligibility.Plan

    @property
    def view(self):return self.plan.view

    @property
    def versions(self):return self.plan.library.versions

    @property
    def game_key(self):return self.plan.library.game_key

    @property
    def account(self):return self.plan.catalog.context[3]

    def client(self):return self.plan.catalog.client()

    def select(self,db,connection,name,*,guard):
        fresh=self.plan.recheck(db,connection,guard=guard)
        item,=(v for v in fresh.library.versions if v.name==name)
        return item

    def local(self,db):
        p=self.plan
        require(eligibility._local(db,p.view,p.catalog,p.library,p.version)==p)

    def finish(self,db,valid):
        # Local observation after the final file checks, not a new Drive snapshot.
        require(valid() is True)
        self.local(db)
        require(drive_catalog._context(db,self.account)==self.plan.catalog.context)


class Receipt(NamedTuple):
    inventory: remote.Inventory | _CatalogSource
    selected: str
    folder: Path
    pin: tuple
    parts: tuple[Part,...]

    def recheck(self,db,*,guard):
        """Local verification only. Recheck remote selection separately before a future import."""
        inv=self.inventory
        require(self.parts and self.parts[0].version.name==self.selected and len(self.parts)<=_COUNT)
        with operations.admit(db,inv.view,'transfer') as lease:
            def check():
                require(guard() is True)
                lease()
                if type(inv) is _CatalogSource:inv.local(db)
                _isolated(db,self.folder,self.pin,inv.view.name)
            check()
            game=db.restore_context(inv.view.name)[0][inv.view.name]
            available={v.name:v for v in inv.versions}
            nodes={}
            remaining=_TOTAL
            for i,part in enumerate(self.parts):
                v=part.version
                require(v.name not in nodes and available[v.name]==v)
                path=_path(self.folder,i)
                parents,size=_verify(path,part.stamp,v,game,inv,check,remaining)
                require(parents==part.parents)
                remaining-=size
                nodes[v.name]={'parents':parents}
            heads,_=c.app.archive_graph([Path(n) for n in nodes],lambda p:nodes[p.name])
            require(heads==[self.selected])
            check()
            self._files()
        return True

    def _files(self):
        require(portable.destination(self.folder)==self.pin)
        stamps={_path(self.folder,i):part.stamp for i,part in enumerate(self.parts)}
        require(set(self.folder.iterdir())==set(stamps))
        require(all(registry._stamp(p)==s for p,s in stamps.items()))


def _path(folder,i):
    return folder/f'part-{i:03d}.zip'


def _members(folder,pin,stamps):
    require(c.physical_path(folder)==pin)
    expected={p.name for p in stamps}
    with os.scandir(folder) as entries:
        for entry in entries:
            require(entry.name in expected)
            expected.remove(entry.name)
    require(not expected and all(registry._stamp(p)==s for p,s in stamps.items()))
    require(c.physical_path(folder)==pin)


def _isolated(db,folder,pin,db_name):
    require(folder.parent==Path(db.path).absolute().parent and
            re.fullmatch(r'\.savephoenix-download-[0-9a-f]{32}',folder.name))
    require(c.physical_path(folder)==pin)
    chain=b._chains(folder)
    with archive._reader(db) as conn:
        for g in db._restore_context(conn,db_name)[0].values():
            b._separate([chain],b._configured(g))
        for prefix in (b.PREFIX,b.EMPTY):
            for raw, in conn.execute('SELECT value FROM meta WHERE key GLOB ?',(prefix+'*',)):
                row=json.loads(raw)[0]
                b._separate([chain],(row if prefix==b.PREFIX else row['reservation'])['claims'])


def _verify(path,stamp,v,game,inv,check,remaining):
    check()
    require(0<v.size<=min(remaining,_FILE) and stamp[1][1]==v.size)
    require(b._residue(stamp)[0] not in inv.view.excluded and registry._stamp(path)==stamp)
    with path.open('rb') as stream:
        require(os.path.samestat(os.fstat(stream.fileno()),path.lstat()) and registry._stamp(path)==stamp)
        digest=hashlib.sha256()
        left=v.size
        while left:
            block=stream.read(min(left,1024**2))
            require(block)
            left-=len(block)
            digest.update(block)
            check()
        require(not stream.read(1) and digest.hexdigest()==v.sha256)
        stream.seek(0)
        require(stream.read(4)==b'PK\x03\x04')
        # Bound the central directory before ZipFile allocates it.
        stream.seek(-22,2)
        end=stream.read(22)
        require(end[:4]==b'PK\x05\x06' and end[-2:]==bytes(2)
                and int.from_bytes(end[12:16],'little')<=8*1024**2)
        stream.seek(-42,2)
        require(stream.read(4)!=b'PK\x06\x07')
        with zipfile.ZipFile(stream) as z:
            size=sum(m.file_size for m in z.infolist())
            require(size<=min(_FILE,remaining) and all(not m.comment and not m.extra
                    and m.orig_filename==m.filename and (m.external_attr>>16)&0o170000 in (0,0o100000)
                    for m in z.infolist()))
            index=c.app._read_index(z)
            require(set(index)<={'created','device','layout','game_key','files','parent','parents'})
            require(index.get('layout')==c.app.layout(game) and index.get('game_key')==inv.game_key)
            if type(inv) is _CatalogSource:
                require(game['game_key']==inv.plan.local_key and tuple(index['layout'])==inv.plan.layout)
            else:
                require(inv.game_key==game['game_key'])
            for field in ('device','created'):
                require(not any(x in index.get(field,'') for x in '/\\'))
            for rel in index['files']:
                for part in rel.split('/'):check_private_name(part)
        stream.seek(0)
        c.app.verify_cloud_zip(stream,inv.game_key,check)
    parents=tuple(index.get('parents',[index['parent']] if index.get('parent') else []))
    require(len(set(parents))==len(parents) and (not index.get('parent') or index['parent'] in parents))
    check()
    require(registry._stamp(path)==stamp)
    return parents,max(size,v.size)


def download(db,inventory,connection,selected,*,guard):
    require(type(inventory) is remote.Inventory and type(selected) is str)
    return _download(db,inventory,connection,selected,guard)


class CatalogReceipt(NamedTuple):
    """Pre-association evidence only. Deliberately not an import receipt."""
    plan: eligibility.Plan
    folder: Path
    pin: tuple
    parts: tuple[Part,...]

    def recheck(self,db,connection,*,guard):
        require(type(self.plan) is eligibility.Plan and type(self.parts) is tuple and self.parts)
        source=_CatalogSource(self.plan)
        selected=self.plan.version
        require(all(type(p) is Part and type(p.version) is remote.Version and type(p.version.size) is int
                    and type(p.parents) is tuple for p in self.parts))
        require(self.parts[0].version==selected)
        session,user=connection
        def valid():
            return (guard() is True and connection[0] is session is source.client()
                    and connection[1] is user and user['permissionId']==source.account)
        source.select(db,connection,selected.name,guard=valid)
        chain=Receipt(source,selected.name,self.folder,self.pin,self.parts)
        chain.recheck(db,guard=valid)
        source.select(db,connection,selected.name,guard=valid)
        _isolated(db,self.folder,self.pin,source.view.name)
        chain._files()
        source.finish(db,valid)
        return True


def download_catalog(db,plan,connection,*,guard):
    """Stage only the exact choice in an eligible plan and its PG ancestors."""
    require(type(plan) is eligibility.Plan)
    result=_download(db,_CatalogSource(plan),connection,plan.version.name,guard)
    return CatalogReceipt(plan,result.folder,result.pin,result.parts)


def _download(db,inventory,connection,selected,guard):
    session,user=connection
    view=inventory.view
    def valid():
        return (guard() is True and connection[0] is session is inventory.client()
                and connection[1] is user and user['permissionId']==inventory.account)
    folder=Path(db.path).absolute().parent/('.savephoenix-download-'+uuid.uuid4().hex)
    pin=None
    todo=[selected]
    parts={}
    stamps={}
    remaining=_TOTAL
    while todo:
        name=todo.pop()
        if name in parts:continue
        require(len(parts)<_COUNT)
        v=inventory.select(db,connection,name,guard=valid)
        require(0<v.size<=min(_FILE,remaining))
        with operations.admit(db,view,'transfer') as lease:
            def check():
                require(valid())
                lease()
                if type(inventory) is _CatalogSource:inventory.local(db)
                _isolated(db,folder,pin,view.name)
                if pin[-1] is not None:
                    _members(folder,pin,stamps)
            if pin is None:
                parent=portable.destination(folder.parent)
                pin=parent+(None,)
                check()
                if portable._ANCHORED and os.mkdir in os.supports_dir_fd:
                    fd=os.open(folder.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
                    try:
                        st=os.fstat(fd)
                        require((st.st_dev,st.st_ino)==parent[-1])
                        os.mkdir(folder.name,0o700,dir_fd=fd)
                        child=os.open(folder.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                        try:
                            st=os.fstat(child)
                            pin=parent+((st.st_dev,st.st_ino),)
                            require(portable.destination(folder)==pin)
                            _members(folder,pin,stamps)
                        finally:
                            os.close(child)
                    finally:
                        os.close(fd)
                else:
                    folder.mkdir(mode=0o700)
                    st=folder.lstat()
                    pin=parent+((st.st_dev,st.st_ino),)
                    require(portable.destination(folder)==pin)
                    _members(folder,pin,stamps)
            check()
            game=db.restore_context(view.name)[0][view.name]
            require(shutil.disk_usage(folder).free>=v.size+1024**2)
            path=_path(folder,len(parts))
            check()
            with closing(session.get(drive.FILES+'/'+drive._id(v.tag),params={'alt':'media'},
                                     timeout=(20,60),stream=True,allow_redirects=False)) as reply:
                require(reply.status_code==200)
                check()
                left=v.size
                with portable._new_file(path,pin) as write:
                    stamps[path]=registry._stamp(path)
                    identity,info=stamps[path]
                    require(identity[:-1]==pin and info[1]==0 and info[-1]==1)
                    check()
                    for block in reply.iter_content(1024**2):
                        require(0<len(block)<=min(left,1024**2))
                        check()
                        write(block)
                        left-=len(block)
                        stamps[path]=registry._stamp(path)
                        current,info=stamps[path]
                        require(current==identity and info[1]==v.size-left and info[-1]==1)
                        _members(folder,pin,stamps)
                    require(left==0)
                # Closing a Windows writer can finalize timestamps.
                stamp=registry._stamp(path)
                require(stamp[0]==identity and stamp[1][1]==v.size and stamp[1][-1]==1)
                stamps[path]=stamp
            check()
            parents,size=_verify(path,stamp,v,game,inventory,check,remaining)
            remaining-=size
            parts[name]=Part(v,parents,stamp)
            todo.extend(parents)
            archive._sync(folder)
            archive._sync(folder.parent)
    result=Receipt(inventory,selected,folder,pin,tuple(parts.values()))
    result.recheck(db,guard=valid)
    inventory.select(db,connection,selected,guard=valid)
    _isolated(db,folder,pin,view.name)
    result._files()
    if type(inventory) is _CatalogSource:inventory.finish(db,valid)
    return result
