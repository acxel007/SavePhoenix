"""Read-only preflight for a different Drive key. No binding authority.

Before consent a future staging adapter must recheck the selected catalog,
validate the PG chain against its remote key and the local layout separately,
then present the exact local destinations. Never put a provisional key in DB.
"""
from pathlib import Path
from typing import NamedTuple

import drive_folders as drive
from . import archive, classifier as c, drive_catalog, drive_review, metadata, operations, registry
from .classifier import require


class Plan(NamedTuple):
    view: operations.View
    catalog: drive_catalog.Catalog
    library: drive_catalog.Library
    version: drive_review.Version
    local_key: str
    destinations: tuple
    layout: tuple
    cache: str
    stamp: tuple

    def recheck(self,db,connection,*,guard):
        fresh=plan(db,self.view,connection,self.catalog,self.library,self.version,guard=guard)
        require(fresh==self)
        return fresh


def _local(db,view,remote,library,version):
    require(view.allows('edit') and view.allows('transfer') and operations.inspect(db,view.name)==view)
    with archive._reader(db) as conn:
        conn.execute('BEGIN')
        games,owner=db._restore_context(conn,view.name)
        g=games[view.name]
        require(set(g)<={'game_key','game_id','game_name','save','locations','cloud','mode',
                         'observe','on_exit','exe','device','auto','pending_backup'})
        flags={'observe','on_exit','auto','pending_backup'}
        require({'game_key','save','cloud','mode'}<=g.keys())
        require(all(type(g[k]) is bool for k in flags & g.keys()))
        require(all(type(g[k]) is str for k in g.keys()-flags-{'locations'}))
        if 'locations' in g:
            rows=g['locations']
            require(type(rows) is list and rows)
            for row in rows:
                require(type(row) is dict and {'path','kind'}<=row.keys()<={'path','kind','label'}
                        and all(type(v) is str for v in row.values()) and row['kind'] in ('folder','file'))
        require(g.get('mode') in ('manual','auto','launcher') and g.get('pending_backup',False) is False)
        key=g['game_key']
        require(drive.GAME.fullmatch(key) and key!=library.game_key and g.get('game_id',key)==key
                and g.get('game_name',view.name)==view.name and not c.app.manual_data(g))
        require(all(item.game_key!=key for item in remote.libraries))
        for name,other in games.items():
            if name==view.name:continue
            require(name.strip().casefold()!=view.name.strip().casefold())
            for field in ('game_key','game_id','key'):
                require(other.get(field) not in (key,library.game_key))
        items=c.roots(g)
        require(items and all(p.is_absolute() and (p.is_dir() if kind=='folder' else
                (not p.exists() or (p.is_file() and p.stat().st_nlink==1))) for p,kind in items))

        profile,slots=c.keys(owner,items)
        if metadata.receipt_schema(conn):
            require(not conn.execute('SELECT 1 FROM retirement_v2 WHERE profile=? OR slots=?',
                                     (profile,slots)).fetchone())
        cache=Path(g['cloud'])
        require(cache.is_absolute())
        stamp=registry._stamp(cache)
        require(cache.is_dir() and not any(cache.iterdir()) and registry._stamp(cache)==stamp)
    require(operations.inspect(db,view.name)==view)
    return Plan(view,remote,library,version,key,tuple((str(p),kind) for p,kind in items),
                tuple(c.app.layout(g)),str(cache),stamp)


def plan(db,view,connection,catalog,library,version,*,guard):
    require(type(view) is operations.View and type(catalog) is drive_catalog.Catalog
            and type(library) is drive_catalog.Library and type(version) is drive_review.Version)
    require(any(item is library for item in catalog.libraries)
            and any(item is version for item in library.versions))
    session,user=connection
    require(guard() is True)
    before=_local(db,view,catalog,library,version)
    fresh=catalog.recheck(db,connection,guard=guard)
    selected,=(item for item in fresh.libraries if item.folder==library.folder)
    chosen,=(item for item in selected.versions if item.tag==version.tag)
    require(guard() is True and connection[0] is session is fresh.client() and connection[1] is user
            and connection[1]['permissionId']==fresh.context[3])
    after=_local(db,view,fresh,selected,chosen)
    require(before==after and drive_catalog._context(db,fresh.context[3])==fresh.context)
    return after
