"""Private destination for an already connected local profile.

Usuario actual should review on a worker, display the account and target,
then pass the same review after explicit consent. Refresh session ownership
after binding: the prior view is stale. No OAuth or profile writes here.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
from typing import NamedTuple

import drive_folders as drive
from . import archive, classifier as c, drive_export as export, local_backup, operations, pending, registry
from .classifier import require


class Review(NamedTuple):
    view: operations.View
    account: str
    folder: str | None
    name: str
    configured: bool


def _account(connection,account):
    session,user=connection
    require(user['permissionId']==account)
    with closing(session.get(drive.FILES.rsplit('/',1)[0]+'/about',
                             params={'fields':'user(permissionId)'},timeout=20)) as reply:
        reply.raise_for_status()
        require(reply.json()['user']['permissionId']==account)


def _private(connection,account,check):
    session=connection[0]
    check()
    _account(connection,account)
    props={'sp_root':'1','sp_default':drive._default_marker(account)}
    query=f"mimeType='{drive.FOLDER}' and appProperties has {{ key='sp_root' and value='1' }}"
    rows=list(export._list(session,query,check))
    if not rows:return None
    require(len(rows)==1)
    row=rows[0]
    check()
    exact=export._exact(session,row['id'])
    for item in (row,exact):
        require(drive._writable(item) and item['appProperties']==props and item['name']==row['name'])
    name=drive._name(row['name'])
    require(name==row['name'] and name.isprintable() and '/' not in name and '\\' not in name)
    return row['id'],name


def _clear(db,conn,account,tag):
    # A root enters the owner binding of every local operation on this account.
    index=pending.inspect(db,expected_owner=account)
    require(not index.review and not index.rejected and not any(index.reasons.values())
            and not index.parent_review)
    require(not conn.execute('SELECT 1 FROM meta WHERE key GLOB ?',(local_backup.PREFIX+'*',)).fetchone())
    require(not conn.execute('SELECT 1 FROM drive_roots WHERE account_id<>? AND folder_id=?',
                             (account,tag)).fetchone())


def review(db,view,connection,*,guard):
    account=drive._id(connection[1]['permissionId'])
    def check():
        require(guard() is True and view.allows('transfer') and operations.inspect(db,view.name)==view)
    check()
    with archive._reader(db) as conn:
        games,owner=db._restore_context(conn,view.name)
        require(owner[2]==(account,) and 'account' not in games[view.name])
        current=dict(owner[3])[account]
        found=_private(connection,account,check)
        require(current is None or current==found)
        tag,name=found or (None,'SavePhoenix')
        _clear(db,conn,account,tag)
        _account(connection,account)
        check()
        require(connection[1]['permissionId']==account)
        return Review(view,account,tag,name,current is not None)


def bind(db,choice,connection,*,consent,guard):
    """Insert only. On any exception review again, never assume rollback."""
    require(type(choice) is Review and guard() is True and consent(choice) is True)
    view,account,tag,name,configured=choice
    # The normal admit exit check expects an unchanged owner. Use the same
    # lease with an explicit postcondition for the single root insertion.
    with operations._locked(db,view,'transfer') as lease, archive._reader(db) as reader:
        require(review(db,view,connection,guard=guard)==choice)
        if configured:return choice
        games,owner=db._restore_context(reader,view.name)
        pins=operations._pins(db,games[view.name])
        def check():
            require(guard() is True and connection[1]['permissionId']==account)
            lease()
        scope=c.digest(['private-root',account])
        target=export._reserve(db,view,connection[0],scope,'root',None,tag,check)
        def validate(conn):
            require(guard() is True and connection[1]['permissionId']==account)
            require(operations._inspect(db,view.name,conn)==view)
            _clear(db,conn,account,target)
            key='drive-export-v1/'+c.digest([scope,'root'])
            require(conn.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()==
                    (c.encode([target,c.digest([key,target,None])]),))
        if tag is None:
            require(_private(connection,account,check) is None)
            validate(reader)
            check()
            export._post(connection[0],dict(id=target,name=name,mimeType=drive.FOLDER,
                         appProperties={'sp_root':'1','sp_default':drive._default_marker(account)}))
        require(_private(connection,account,check)==(target,name))
        _account(connection,account)
        check()
        with closing(sqlite3.connect(Path(db.path).absolute().as_uri()+'?mode=rw',uri=True,timeout=.05)) as conn,conn:
            conn.execute('PRAGMA synchronous=FULL')
            conn.execute('BEGIN IMMEDIATE')
            registry._profile_store(conn,db.device)
            validate(conn)
            check()
            conn.execute('INSERT INTO drive_roots(account_id,folder_id,name) VALUES(?,?,?)',(account,target,name))
            # The lease still sees the committed preimage. Check the new
            # owner binding on the writer after the last guard callback.
            check()
            rows,who=db._restore_context(conn,view.name)
            require(conn.total_changes==1 and who==(*owner[:3],[(account,(target,name))]))
            require(c.encode(rows[view.name])==c.encode(games[view.name]) and
                    operations._pins(db,rows[view.name])==pins and connection[1]['permissionId']==account)
        expected=Review(view,account,target,name,True)
        fresh=operations.inspect(db,view.name)
        result=review(db,fresh,connection,guard=guard)
        require(result==expected._replace(view=fresh))
        rows,who=db._restore_context(reader,view.name)
        require(operations._pins(db,rows[view.name])==pins and operations.inspect(db,view.name)==fresh)
        require(c.encode(rows[view.name])==c.encode(games[view.name]) and
                who==(*owner[:3],[(account,(target,name))]))
        return result
