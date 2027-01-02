"""Discover private SavePhoenix folders without a local game or media requests.

Only metadata is checked. The folder suffix is a key prefix, never a title.
A future picker should ask for an explicit label or use a separately verified
manifest. Empty folders lack a full key and require review. No Drive snapshot
is atomic: repeat the scan at selection and before any later operation.
"""
from datetime import datetime
from pathlib import Path
import re
from typing import NamedTuple
import weakref

import drive_folders as drive
import nube
from . import archive, classifier as c, drive_export as export, drive_review as review
from .classifier import require


class Library(NamedTuple):
    folder: str
    game_key: str
    versions: tuple[review.Version,...]


class Catalog(NamedTuple):
    context: tuple
    libraries: tuple[Library,...]
    evidence: str
    client: weakref.ReferenceType

    def recheck(self,db,connection,*,guard):
        require(self.client() is connection[0])
        require(_context(db,drive._id(connection[1]['permissionId']))==self.context)
        fresh=discover(db,connection,guard=guard)
        require(c.encode(self[:-1])==c.encode(fresh[:-1]))
        return fresh


def _context(db,uid):
    path=Path(db.path).absolute()
    pin=c.physical_path(path)
    device=db.device
    with archive._reader(db) as conn:
        conn.execute('BEGIN')
        require(conn.execute('SELECT last_account FROM settings WHERE device_id=?',
                             (device,)).fetchone()==(uid,))
        root,title=conn.execute('SELECT folder_id,name FROM drive_roots WHERE account_id=?',
                                (uid,)).fetchone() or (None,None)
        drive._id(root)
        require(drive._name(title)==title and title.isprintable() and '/' not in title and chr(92) not in title)
        require(not conn.execute('SELECT 1 FROM drive_roots WHERE folder_id=? AND account_id<>?',
                                 (root,uid)).fetchone())
    require(pin==c.physical_path(path))
    return (str(path),pin,device,uid,root,title)


def discover(db,connection,*,guard):
    session,user=connection
    uid=drive._id(user['permissionId'])
    context=_context(db,uid)
    root,title=context[-2:]

    def check():
        require(guard() is True and connection[0] is session and connection[1] is user
                and user['permissionId']==uid and _context(db,uid)==context)

    def account():
        data=review._get(session,drive.FILES.rsplit('/',1)[0]+'/about',{'fields':'user(permissionId)'},check)
        require(data['user']['permissionId']==uid)

    def exact(tag):
        row=review._get(session,drive.FILES+'/'+drive._id(tag),{'fields':export._FIELDS},check)
        require(review._private(row)==tag)
        return row

    def children(parent):
        rows={}
        for row in review._pages(session,f"'{parent}' in parents",check):
            tag=review._private(row)
            require(tag not in rows and row['parents']==[parent] and len(rows)<512)
            rows[tag]=row
        return rows

    account()
    base=exact(root)
    require(drive._writable(base) and base['name']==title and
            base['appProperties']=={'sp_root':'1','sp_default':drive._default_marker(uid)})
    parents=base.get('parents',[])
    require(type(parents) is list and len(parents)<=1)
    if parents:require(drive._id(parents[0])!=root)
    folders=children(root)
    require(not set(parents).intersection(folders) and root not in folders and len(folders)<=64)
    objects={root:base,**folders}
    libraries={}
    sets={}
    slots={}
    for tag,folder in sorted(folders.items()):
        require(drive._writable(folder) and re.fullmatch('SavePhoenix [0-9a-f]{16}',folder['name'])
                and c.encode(exact(tag))==c.encode(folder))
        rows=children(tag)
        require(rows and not set(parents).intersection(rows) and not objects.keys() & rows.keys() and len(objects)+len(rows)<=1024)
        key=next(iter(rows.values()))['appProperties']['pg']
        require(drive.GAME.fullmatch(key) and key not in libraries and folder['name']=='SavePhoenix '+key[:16])
        scope=drive._scope(uid,root,key)
        require(folder['appProperties']=={'sp_game':scope})
        slots[scope,'folder']=(tag,None)
        versions={}
        for fid,row in rows.items():
            name=row['name']
            require(name not in versions and nube.VERSION.fullmatch(name) and name.isascii()
                    and row['appProperties']=={'pg':key} and row['mimeType']=='application/zip'
                    and re.fullmatch('[1-9][0-9]{0,10}',row['size']) and int(row['size'])<=16*1024**3
                    and re.fullmatch('[a-f0-9]{64}',row['sha256Checksum']))
            datetime.strptime(name[3:18],'%Y%m%d-%H%M%S')
            versions[name]=review.Version(name,fid,int(row['size']),row['sha256Checksum'])
            slots[scope,name]=(fid,row['sha256Checksum'])
        libraries[key]=Library(tag,key,tuple(sorted(versions.values())))
        objects.update(rows)
        sets[tag]=rows
    require(len({row['name'] for row in folders.values()})==len(folders))
    for parent,rows in sets.items():
        require(c.encode(children(parent))==c.encode(rows))
    require(c.encode(children(root))==c.encode(folders))
    for tag,row in reversed(objects.items()):
        require(c.encode(exact(tag))==c.encode(row))
    account()
    check()
    with archive._reader(db) as conn:
        conn.execute('BEGIN')
        for pair,(tag,sha) in slots.items():
            slot='drive-export-v1/'+c.digest(list(pair))
            row=conn.execute('SELECT value FROM meta WHERE key=?',(slot,)).fetchone()
            require(row is None or row==(c.encode([tag,c.digest([slot,tag,sha])]),))
    require(_context(db,uid)==context)
    return Catalog(context,tuple(libraries.values()),c.digest(objects),weakref.ref(session))
