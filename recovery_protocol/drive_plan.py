"""Review and explicit history import of one explicitly selected, downloaded Drive chain.

A plan alone never authorizes publication. No restore or profile writes.
"""
from graphlib import TopologicalSorter
import os
from pathlib import Path
import zipfile
from typing import NamedTuple

from . import archive, classifier as c, drive_review, drive_stage, lineage, operations, portable
from .classifier import require


class Plan(NamedTuple):
    receipt: drive_stage.Receipt
    cache: Path
    pin: tuple
    local: tuple
    status: str
    missing: tuple[str,...]

    def recheck(self,db,view,connection,selected,*,guard):
        fresh=review(db,view,connection,self.receipt,selected,guard=guard)
        require(self==fresh)
        return True


def review(db,view,connection,receipt,selected,*,guard):
    return _review(db,view,connection,receipt,selected,guard,None)


class ImportReceipt(NamedTuple):
    approved: Plan
    local: tuple

    def recheck(self,db,view,connection,selected,*,guard):
        current=review(db,view,connection,self.approved.receipt,selected,guard=guard)
        require(current.status=='existing' and current.local==self.local
                and current.pin==self.approved.pin and current.cache==self.approved.cache)
        return True


def import_history(db,view,connection,plan,selected,*,consent,guard):
    """Consent outside locks. After any failure review again, never infer rollback."""
    require(type(plan) is Plan and plan.status in ('new','compatible','existing'))
    require(type(plan.receipt) is drive_stage.Receipt and plan.receipt.selected==selected
            and plan.receipt.inventory.view==view)
    require(guard() is True and consent(plan) is True)
    return _review(db,view,connection,plan.receipt,selected,guard,plan)


def _review(db,view,connection,receipt,selected,guard,approved):
    require(type(receipt) is drive_stage.Receipt and type(receipt.inventory) is drive_review.Inventory)
    inv=receipt.inventory
    require(type(view) is operations.View and view==inv.view and type(selected) is str
            and selected==receipt.selected and type(receipt.parts) is tuple)
    require(receipt.parts and all(type(p) is drive_stage.Part and type(p.version) is drive_review.Version
            and type(p.parents) is tuple and type(p.version.size) is int for p in receipt.parts))
    session,user=connection
    def valid():
        return (guard() is True and connection[0] is session is inv.client()
                and connection[1] is user and user['permissionId']==inv.account)
    def remote():
        require(inv.select(db,connection,selected,guard=valid)==receipt.parts[0].version)
    remote()
    require(receipt.recheck(db,guard=valid) is True)
    graph={p.version.name:p.parents for p in receipt.parts}
    hashes={p.version.name:p.version.sha256 for p in receipt.parts}
    with operations.admit(db,view,'transfer') as lease, archive._reader(db) as conn:
        games,owner=db._restore_context(conn,view.name)
        game=games[view.name]
        require(not game.get('trial') and game.get('pending_backup',False) is False)
        cache=Path(game['cloud'])
        pin=portable.destination(cache)
        local=lineage._inventory(cache)
        def checkpoint(lease):
            require(valid())
            lease()
            drive_stage._isolated(db,receipt.folder,receipt.pin,view.name)
            receipt._files()
            require(portable.destination(cache)==pin and lineage._inventory(cache)==local)
        checkpoint(lease)
        base=None
        for i,part in enumerate(receipt.parts):
            if part.version.name==game.get('id'):
                path=drive_stage._path(receipt.folder,i)
                with path.open('rb') as stream:
                    require(os.path.samestat(os.fstat(stream.fileno()),path.lstat()))
                    checkpoint(lease)
                    with zipfile.ZipFile(stream) as z:
                        base=c.app._read_index(z)['files']
                checkpoint(lease)
        missing=()
        try:
            existing,needed=portable._check_subset(game,cache,graph,hashes,(selected,),local,
                                                  view.excluded,valid,lambda:checkpoint(lease),conn,owner,base)
        except portable.HistoryConflict:
            status='divergent' if any(p.name not in graph for p in local) else 'conflict'
        else:
            missing=tuple(n for n in TopologicalSorter(graph).static_order() if n in needed)
            status='existing' if not missing else ('compatible' if existing else 'new')
        checkpoint(lease)
        if approved is not None:
            fresh=Plan(receipt,cache,pin,tuple(sorted(local.items())),status,missing)
            require(fresh==approved and status in ('new','compatible','existing'))
            paths={part.version.name:drive_stage._path(receipt.folder,i)
                   for i,part in enumerate(receipt.parts)}
            stamps={paths[p.version.name]:p.stamp for p in receipt.parts}

            def check():
                checkpoint(lease)
                return True

            def boundary():
                current=drive_review._locked_review(db,view,connection,valid,lease)
                require(c.encode(current[1:-1])==c.encode(inv[1:-1]))
                check()

            portable._publish(cache,pin,missing,paths.__getitem__,stamps,hashes,local,
                              view.excluded,check,check,boundary,'.drive-')
            archive._sync(cache)
            boundary()
            require({p.name for p in local}==graph.keys())
            return ImportReceipt(fresh,tuple(sorted(local.items())))
    remote()
    with operations.admit(db,view,'transfer') as lease:
        checkpoint(lease)
    return Plan(receipt,cache,pin,tuple(sorted(local.items())),status,missing)
