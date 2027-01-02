"""Read-only Drive v3 metadata for a configured local game.

The remote SHA-256 is a claim, not verification of ZIP bytes or ancestry.
After explicit selection, recheck before downloading by ID. Only a verified
PG manifest can identify the next required parent. Never use a remote name
as a staging path. GETs are not an atomic snapshot across Drive objects.
"""
from contextlib import closing
from datetime import datetime
import json
import re
import weakref
from typing import NamedTuple

import drive_folders as drive
import nube
from . import archive, classifier as c, drive_export as export, operations
from .classifier import require


class Version(NamedTuple):
    name: str
    tag: str
    size: int
    sha256: str


class Inventory(NamedTuple):
    view: operations.View
    account: str
    root: str
    title: str
    game_key: str
    folder: str | None
    versions: tuple[Version,...]
    client: weakref.ReferenceType

    def select(self,db,connection,name,*,guard):
        """Re-read even siblings. Return only the explicitly selected metadata."""
        require(type(name) is str)
        require(self.client() is connection[0])
        fresh=review(db,self.view,connection,guard=guard)
        require(fresh.view==self.view and c.encode(fresh[1:-1])==c.encode(self[1:-1]))
        item,=(v for v in fresh.versions if v.name==name)
        return item


def _get(session,url,params,check):
    check()
    with closing(session.get(url,params=params,timeout=30,stream=True,allow_redirects=False)) as reply:
        require(reply.status_code==200)
        data=bytearray()
        for block in reply.iter_content(65536):
            require(len(data)+len(block)<=1024**2)
            data.extend(block)
        obj=json.loads(data.decode('utf8'),object_pairs_hook=c.app._unique_fields)
    check()
    require(type(obj) is dict)
    return obj


def _pages(session,query,check):
    params=dict(q='trashed=false and '+query,pageSize=100,
                fields='nextPageToken,incompleteSearch,files('+export._FIELDS+')')
    seen=set()
    for _ in range(32):
        page=_get(session,drive.FILES,params.copy(),check)
        require(page.get('incompleteSearch',False) is False and type(page['files']) is list
                and len(page['files'])<=100)
        yield from page['files']
        if 'nextPageToken' not in page:return
        token=page['nextPageToken']
        require(type(token) is str and 0<len(token)<=4096 and token not in seen)
        seen.add(token)
        params['pageToken']=token
    raise ValueError('Drive pagination limit')


def _private(row):
    require(row['ownedByMe'] is True and row['shared'] is False and row['trashed'] is False)
    return drive._id(row['id'])


def review(db,view,connection,*,guard):
    require(type(view) is operations.View)
    with operations.admit(db,view,'transfer') as lease:
        return _locked_review(db,view,connection,guard,lease)


def _locked_review(db,view,connection,guard,lease):
    session,user=connection
    uid=drive._id(user['permissionId'])
    with archive._reader(db) as conn:
        games,owner=db._restore_context(conn,view.name)
        game=games[view.name]
        require(owner[2]==(uid,) and 'account' not in game and not c.app.manual_data(game))
        require(not any(game.get(k) for k in ('mirror','external','drive_folder','drive_root','pending_upload')))
        key=game['game_key']
        require(drive.GAME.fullmatch(key))
        require(dict(owner[3]).get(uid) is not None)
        root,title=dict(owner[3])[uid]
        drive._id(root)
        require(drive._name(title)==title and title.isprintable() and '/' not in title and '\\' not in title)
        scope=drive._scope(uid,root,key)

        def check():
            require(guard() is True and connection[0] is session and connection[1] is user
                    and user['permissionId']==uid)
            lease()

        def exact(tag):
            row=_get(session,drive.FILES+'/'+drive._id(tag),{'fields':export._FIELDS},check)
            require(_private(row)==tag)
            return row

        def account():
            about=_get(session,drive.FILES.rsplit('/',1)[0]+'/about',{'fields':'user(permissionId)'},check)
            require(about['user']['permissionId']==uid)

        def reserved(name,tag,sha=None):
            slot='drive-export-v1/'+c.digest([scope,name])
            row=conn.execute('SELECT value FROM meta WHERE key=?',(slot,)).fetchone()
            require(row is None or row==(c.encode([tag,c.digest([slot,tag,sha])]),))

        account()
        base=exact(root)
        require(drive._writable(base) and base['name']==title and
                base['appProperties']=={'sp_root':'1','sp_default':drive._default_marker(uid)})
        query=f"'{root}' in parents and appProperties has {{ key='sp_game' and value='{scope}' }}"
        folders=list(_pages(session,query,check))
        require(len(folders)<=1)
        parent=None
        versions={}
        if folders:
            folder=folders[0]
            parent=_private(folder)
            require(parent!=root and drive._writable(folder) and folder['parents']==[root]
                    and folder['name']=='SavePhoenix '+key[:16] and folder['appProperties']=={'sp_game':scope}
                    and c.encode(exact(parent))==c.encode(folder))
            reserved('folder',parent)
            ids={parent,root}
            for row in _pages(session,f"'{parent}' in parents",check):
                tag=_private(row)
                name=row['name']
                require(len(versions)<512 and tag not in ids and name not in versions
                        and nube.VERSION.fullmatch(name) and name.isascii() and row['parents']==[parent]
                        and row['appProperties']=={'pg':key} and row['mimeType']=='application/zip'
                        and re.fullmatch('[1-9][0-9]{0,10}',row['size']) and int(row['size'])<=16*1024**3
                        and re.fullmatch('[a-f0-9]{64}',row['sha256Checksum']))
                datetime.strptime(name[3:18],'%Y%m%d-%H%M%S')
                versions[name]=row
                ids.add(tag)
            for name,row in versions.items():
                require(c.encode(exact(row['id']))==c.encode(row))
                reserved(name,row['id'],row['sha256Checksum'])
            require(c.encode(exact(parent))==c.encode(folder))
        require(c.encode(exact(root))==c.encode(base))
        account()
        check()
        return Inventory(view,uid,root,title,key,parent,tuple(
            Version(name,row['id'],int(row['size']),row['sha256Checksum'])
            for name,row in sorted(versions.items())),weakref.ref(session))
