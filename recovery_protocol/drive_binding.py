"""Explicit local identity change only. Never imports, restores or writes to Drive.

Run the receipt checks on a worker. Consent must review this exact source and
the local destinations outside locks. The guard inside SQL must be lightweight.
After an uncertain commit inspect durable state; never replay automatically.
Remote GETs and the local transaction cannot share an atomic snapshot.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from typing import NamedTuple

from . import archive, classifier as c, drive_catalog, drive_eligibility, drive_stage, metadata, operations, registry
from .classifier import require


class Review(NamedTuple):
    receipt: drive_stage.CatalogReceipt
    name: str
    account: str
    root: str
    folder: str
    version: str
    remote_key: str
    destinations: tuple
    cache: str


class Binding(NamedTuple):
    approved: Review
    row_json: str
    view: operations.View


class UnconfirmedBinding(RuntimeError):
    """Commit acknowledgement or final verification failed."""


def _writer(db):
    return sqlite3.connect(Path(db.path).absolute().as_uri()+'?mode=rw',uri=True,timeout=.05)


def bind(db,receipt,connection,*,consent,guard):
    require(type(receipt) is drive_stage.CatalogReceipt and type(receipt.plan) is drive_eligibility.Plan)
    p=receipt.plan
    name=p.view.name
    session,user=connection
    source=drive_stage._CatalogSource(p)

    def valid():
        return (guard() is True and connection[0] is session is source.client()
                and connection[1] is user and user['permissionId']==source.account)

    require(receipt.recheck(db,connection,guard=valid) is True)
    choice=Review(receipt,name,source.account,p.catalog.context[4],p.library.folder,
                  p.version.name,p.library.game_key,p.destinations,p.cache)
    require(consent(choice) is True)
    require(receipt.recheck(db,connection,guard=valid) is True)
    cache=Path(p.cache)
    stamps={drive_stage._path(receipt.folder,i):part.stamp for i,part in enumerate(receipt.parts)}

    def evidence():
        drive_stage._isolated(db,receipt.folder,receipt.pin,name)
        drive_stage._members(receipt.folder,receipt.pin,stamps)
        require(not any(cache.iterdir()) and registry._stamp(cache)==p.stamp)
        require(drive_catalog._context(db,choice.account)==p.catalog.context)

    commit_attempted=False
    try:
        with operations._locked(db,p.view,'edit') as lease:
            source.finish(db,valid)
            evidence()
            # No network, dialog or ZIP reads under the SQLite writer lock.
            with closing(_writer(db)) as conn,conn:
                conn.execute('PRAGMA synchronous=FULL')
                conn.execute('BEGIN IMMEDIATE')
                metadata._profile_store(conn,db.device)
                games,owner=db._restore_context(conn,name)
                original=games[name]
                raw,=conn.execute('SELECT profile FROM games WHERE device_id=? AND name=?',
                                  (db.device,name)).fetchone()
                require(c.encode(json.loads(raw,object_pairs_hook=c.app._unique_fields))==c.encode(original))
                require(original['game_key']==p.local_key and choice.remote_key!=p.local_key)
                updated=dict(original,game_key=choice.remote_key,game_id=choice.remote_key)
                encoded=c.encode(updated)
                pins=operations._pins(db,original)

                def checkpoint(expected):
                    # Separate readers still see the committed preimage until commit.
                    require(valid())
                    lease()
                    source.local(db)
                    evidence()
                    require(operations._pins(db,original)==pins)
                    require(c.encode(db._restore_context(conn,name))==c.encode((expected,owner)))

                checkpoint(games)
                conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=? AND profile=?',
                             (encoded,db.device,name,raw))
                checkpoint({**games,name:updated})
                require(conn.total_changes==1)
                commit_attempted=True
            p.catalog.recheck(db,connection,guard=valid)
            require(valid())
            evidence()
            view=operations.inspect(db,name)
            require(view.allows('transfer') and operations._pins(db,updated)==pins)
            # Cancellation during local inspection invalidates the acknowledgement.
            # Recheck durable evidence after the last guard, outside the old snapshot.
            require(valid())
            evidence()
            require(operations._pins(db,updated)==pins)
            with archive._reader(db) as reader:
                reader.execute('BEGIN')
                rows,who=db._restore_context(reader,name)
                require(who==owner and c.encode(rows[name])==encoded)
                for other,g in rows.items():
                    if other!=name:
                        require(all(g.get(k)!=choice.remote_key for k in ('game_key','game_id','key')))
            require(connection[0] is session and connection[1] is user and user['permissionId']==choice.account)
            return Binding(choice,encoded,view)
    except Exception as exc:
        if commit_attempted:raise UnconfirmedBinding(name) from exc
        raise
