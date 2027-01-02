"""Explicit local PG export via the signed-in drive.file session.

Requires the already selected application root. Above 5 MB use a
private temporary snapshot and resumable PUTs. Session URLs stay in memory
for one attempt only. On interruption restart with the same reserved ID.
Retry with a fresh view after any exception. Persist generated IDs *before*
create so even a stale Drive listing cannot duplicate an unacknowledged POST
on this store. Final metadata GETs verify each ID once after pagination.
This is not an atomic snapshot: changes after each last GET can go unseen.
No global uniqueness guarantee between disconnected devices.
"""
from contextlib import closing
from graphlib import TopologicalSorter
import hashlib
import io
import json
import os
from pathlib import Path
from typing import NamedTuple
import sqlite3
import tempfile
import re
from urllib.parse import urlsplit, parse_qs
import zipfile

import drive_folders as drive
import nube
from . import archive, classifier as c, lineage, local_backup as b, operations, portable, registry
from .classifier import require
from ubicaciones import check_private_name


_FIELDS=drive.FIELDS+',ownedByMe,size,sha256Checksum,shared'


def _exact(session,tag):
    with closing(session.get(drive.FILES+'/'+tag,params={'fields':_FIELDS},timeout=30)) as reply:
        reply.raise_for_status()
        row=reply.json()
    require(row['id']==tag and row['ownedByMe'] is True and row['shared'] is False and row['trashed'] is False)
    return row


def _list(session,query,check):
    params=dict(q='trashed=false and '+query,fields='nextPageToken,incompleteSearch,files('+
                _FIELDS+')')
    tokens=set()
    while True:
        check()
        with closing(session.get(drive.FILES,params=params.copy(),timeout=30)) as reply:
            reply.raise_for_status()
            page=reply.json()
        require(not page.get('incompleteSearch') and isinstance(page['files'],list))
        for row in page['files']:
            require(row['ownedByMe'] is True and row['shared'] is False and row['trashed'] is False)
            drive._id(row['id'])
            yield row
        token=page.get('nextPageToken')
        if not token:return
        require(token not in tokens)
        tokens.add(token)
        params['pageToken']=token


def _reserve(db,view,session,scope,name,sha,found,check):
    key='drive-export-v1/'+c.digest([scope,name])
    with archive._reader(db) as reader:
        row=reader.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
    if row:
        tag,seal=json.loads(row[0])
        require(seal==c.digest([key,tag,sha]) and found in (None,tag))
        return drive._id(tag)
    tag=found
    if tag is None:
        check()
        with closing(session.get(drive.FILES+'/generateIds',params={'count':1,'space':'drive'},timeout=30)) as reply:
            reply.raise_for_status()
            tag,=reply.json()['ids']
    drive._id(tag)
    check()
    with closing(sqlite3.connect(Path(db.path).absolute().as_uri()+'?mode=rw',uri=True,timeout=.05)) as conn,conn:
        conn.execute('PRAGMA synchronous=FULL')
        conn.execute('BEGIN IMMEDIATE')
        registry._profile_store(conn,db.device)
        require(operations._inspect(db,view.name,conn)==view)
        conn.execute('INSERT INTO meta(key,value) VALUES(?,?)',(key,c.encode([tag,c.digest([key,tag,sha])])))
        require(conn.total_changes==1)
    return tag


def _post(session,meta,data=None):
    if data is None:
        response=session.post(drive.FILES,json=meta,params={'fields':'id'},timeout=30)
    else:
        boundary=os.urandom(24).hex()
        mark=b'--'+boundary.encode()
        body=io.BytesIO(mark+b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+
                        c.encode(meta).encode()+b'\r\n'+mark+b'\r\nContent-Type: application/zip\r\n\r\n'+
                        data+b'\r\n'+mark+b'--\r\n')
        response=session.post(nube.UPLOAD,params={'uploadType':'multipart','fields':'id'},data=body,
                              headers={'Content-Type':'multipart/related; boundary='+boundary},timeout=(20,180))
    with closing(response):
        response.raise_for_status()
        require(response.json()['id']==meta['id'])


_MULTIPART=5_000_000
_CHUNK=4*1024*1024


def _large(session,meta,body,total,check):
    # Never propagate an HTTP exception containing a resumable session URL.
    check()
    try:
        with closing(session.post(nube.UPLOAD,params={'uploadType':'resumable','fields':'id'},
                data=c.encode(meta).encode(),headers={'Content-Type':'application/json; charset=UTF-8',
                'X-Upload-Content-Type':'application/zip','X-Upload-Content-Length':str(total)},
                timeout=(20,30),allow_redirects=False)) as reply:
            require(reply.status_code==200)
            url=reply.headers['Location']
            require(0<len(url)<=8192 and url.isascii() and url.isprintable() and ' ' not in url)
            dest=urlsplit(url)
            require(dest.scheme=='https' and dest.netloc in ('www.googleapis.com','content.googleapis.com')
                    and dest.path=='/upload/drive/v3/files' and not dest.fragment)
            query=parse_qs(dest.query,strict_parsing=True,keep_blank_values=True)
            require(query.get('uploadType')==['resumable'] and len(query.get('upload_id',()))==1
                    and query['upload_id'][0])
    except Exception:
        raise OSError('Drive session unverified') from None
    start=0
    # Allow a few partial acknowledgements, never spin on missing progress.
    for _ in range((total+_CHUNK-1)//_CHUNK+4):
        body.seek(start)
        chunk=body.read(min(_CHUNK,total-start))
        end=start+len(chunk)
        require(end==min(start+_CHUNK,total))
        check()
        try:
            with closing(session.put(url,data=chunk,timeout=(20,120),allow_redirects=False,
                    headers={'Content-Length':str(len(chunk)),'Content-Type':'application/zip',
                             'Content-Range':f'bytes {start}-{end-1}/{total}'})) as reply:
                if reply.status_code==308:
                    match=re.fullmatch(r'bytes=0-([0-9]{1,16})',reply.headers.get('Range',''))
                    require(match and start<=int(match[1])<min(end,total-1))
                    start=int(match[1])+1
                else:
                    require(reply.status_code in (200,201) and end==total and reply.json()['id']==meta['id'])
                    return
        except Exception:
            raise OSError('Drive upload unconfirmed') from None
    raise OSError('Drive upload incomplete')


class CopyReceipt(NamedTuple):
    view: operations.View
    account: str
    root: str
    version: str
    stamp: tuple
    remote_id: str
    sha256: str

    def recheck(self,db,key):
        scope=drive._scope(self.account,self.root,key)
        slot='drive-export-v1/'+c.digest([scope,self.version])
        with archive._reader(db) as reader:
            require(reader.execute('SELECT value FROM meta WHERE key=?',(slot,)).fetchone()==
                    (c.encode([self.remote_id,c.digest([slot,self.remote_id,self.sha256])]),))


def export_history(db,view,connection,*,guard,selected=None):
    """Copy all, or just a selected PG and its required ancestors with a receipt."""
    session,user=connection
    account=drive._id(user['permissionId'])
    with operations.admit(db,view,'transfer') as check, archive._reader(db) as conn:
        games,owner=db._restore_context(conn,view.name)
        game=games[view.name]
        require(owner[2]==(account,) and 'account' not in game and not c.app.manual_data(game))
        require(not any(game.get(k) for k in ('mirror','external','drive_folder','drive_root','pending_upload')))
        root=drive._id(dict(owner[3])[account][0])
        key=game['game_key']
        require(drive.GAME.fullmatch(key))
        scope=drive._scope(account,root,key)
        cache=Path(game['cloud'])
        local=lineage._inventory(cache)
        require(local and all(0<s[1][1]<=16*1024**3 for s in local.values()))

        if selected is not None:
            require(type(selected) is str and selected in {p.name for p in local})

        def live():
            require(guard() is True and user['permissionId']==account)
            check()
            require(lineage._inventory(cache)==local)

        def remote():
            live()
            with closing(session.get(drive.FILES.rsplit('/',1)[0]+'/about',
                                     params={'fields':'user(permissionId)'},timeout=20)) as reply:
                reply.raise_for_status()
                require(reply.json()['user']['permissionId']==account)
            row=_exact(session,root)
            require(drive._writable(row) and (selected is None or row['name']==dict(owner[3])[account][1]) and
                    row['appProperties']=={'sp_root':'1','sp_default':drive._default_marker(account)})
            live()

        live()
        b._history(game,excluded=view.excluded,conn=conn,owner=owner)
        graph,hashes={},{}
        for path,stamp in local.items():
            require(check(path)==stamp)
            # Inspect the very same byte sequence later authorized for upload.
            with tempfile.SpooledTemporaryFile(max_size=_MULTIPART) as snapshot:
                hashes[path.name]=portable._stream(path,stamp,view.excluded,guard,snapshot.write)
                require(snapshot.tell()==stamp[1][1])
                snapshot.seek(0)
                require(snapshot.read(4)==b'PK\x03\x04')
                snapshot.seek(-22,2)
                require(snapshot.read(4)==b'PK\x05\x06')
                index=c.app.info(snapshot)
                require(set(index)<={'created','device','layout','game_key','files','parent','parents'})
                for field in ('device','created'):
                    require(not any(x in index.get(field,'') for x in '/\\'))
                for rel in index['files']:
                    for part in rel.split('/'):check_private_name(part)
                graph[path.name]=index.get('parents',[index['parent']] if index.get('parent') else [])
                with zipfile.ZipFile(snapshot) as z:
                    require(not z.comment and all(not i.comment and not i.extra and i.orig_filename==i.filename
                            and (i.external_attr>>16)&0o170000 in (0,0o100000) for i in z.infolist()))
                c.app.verify_cloud_zip(snapshot,key,lambda:require(guard() is True))
            require(check(path)==stamp)

        def folder():
            remote()
            rows=list(_list(session,f"'{root}' in parents and appProperties has {{ key='sp_game' and value='{scope}' }}",live))
            if not rows:return None
            item,=rows
            require(drive._writable(item) and item['parents']==[root] and item['appProperties']['sp_game']==scope)
            return item['id']

        found=folder()
        parent=_reserve(db,view,session,scope,'folder',None,found,live)
        if not found:
            remote()
            _post(session,dict(id=parent,name='SavePhoenix '+key[:16],mimeType=drive.FOLDER,
                               parents=[root],appProperties={'sp_game':scope}))

        def verify(row,name):
            require(name in hashes and row['name']==name and row['parents']==[parent] and
                    row['mimeType']=='application/zip' and row['appProperties']=={'pg':key} and
                    row['size']==str(local[cache/name][1][1]) and row['sha256Checksum']==hashes[name])

        def inventory():
            require(folder()==parent)
            result={}
            for row in _list(session,f"'{parent}' in parents",live):
                name=row['name']
                require(name not in result)
                verify(row,name)
                result[name]=row['id']
            return result

        existing=inventory()
        initial=len(existing)
        wanted=set(graph)
        if selected is not None:
            wanted=set(existing)
            todo=[selected]
            seen=set()
            while todo:
                node=todo.pop()
                if node not in seen:
                    seen.add(node)
                    todo.extend(graph[node])
            wanted.update(seen)
        ids={n:_reserve(db,view,session,scope,n,hashes[n],existing.get(n),live) for n in graph if n in wanted}
        require(len(set(ids.values()))==len(ids))
        for name in TopologicalSorter(graph).static_order():
            if name not in wanted or name in existing:continue
            path=cache/name
            meta=dict(id=ids[name],name=name,parents=[parent],mimeType='application/zip',
                      appProperties={'pg':key})
            def ready():
                remote()
                item=_exact(session,parent)
                require(drive._writable(item) and item['parents']==[root] and item['appProperties']['sp_game']==scope)
                live()
            with tempfile.SpooledTemporaryFile(max_size=_MULTIPART) as buf:
                require(portable._stream(path,local[path],view.excluded,guard,buf.write)==hashes[name])
                size=buf.tell()
                require(size==local[path][1][1] and inventory()==existing)
                if size>_MULTIPART:
                    _large(session,meta,buf,size,ready)
                else:
                    buf.seek(0)
                    ready()
                    _post(session,meta,buf.read())
            existing[name]=ids[name]
        require(inventory()==ids)
        for name,tag in ids.items():
            live()
            verify(_exact(session,tag),name)
        live()
        item=_exact(session,parent)
        require(drive._writable(item) and item['parents']==[root] and item['appProperties']['sp_game']==scope)
        remote()
        for name,tag in {**ids,'folder':parent}.items():
            slot='drive-export-v1/'+c.digest([scope,name])
            require(conn.execute('SELECT value FROM meta WHERE key=?',(slot,)).fetchone()==
                    (c.encode([tag,c.digest([slot,tag,hashes.get(name)])]),))
        check()
        require(lineage._inventory(cache)==local)
        if selected is not None:
            live()
            return CopyReceipt(view,account,root,selected,local[cache/selected],ids[selected],hashes[selected])
        return parent,len(ids)-initial,initial
