"""UI-thread projection and targeted writes. No engine dispatch or new tables."""
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import dataclass
import json
import re
from pathlib import Path
import sqlite3

from perfil_db import _private_fields_removed
from . import operations as op
from .operations import archive, b, c, coordination, metadata, pending, r, require


def _read(db,conn):
    _,_,_,account,rows,roots,_ = metadata._snapshot(conn,db.device)
    games = {}
    for name,owner,raw in rows:
        g = json.loads(raw,object_pairs_hook=c.app._unique_fields)
        require(owner==g.get('account'))
        games[name] = g
    return games,(account,roots)


def _pin(g):
    # Direct files may be replaced by a game. Pin the containing directory.
    paths = [p if k=='folder' else p.parent for p,k in c.roots(g)]
    paths.extend(Path(g[k]) for k in ('cloud','mirror','exe') if g.get(k))
    return tuple(c.footprint(p) for p in paths)


def _local(db,conn,games):
    """A disconnected optional queue is not a local input. Never project
    away its binding in the presence of experimental evidence."""
    if not any(g.get('external') for g in games.values()):return games
    _,rows,_,_,_,_,retired = metadata._snapshot(conn,db.device)
    if rows or retired or conn.execute('SELECT 1 FROM meta WHERE key GLOB ? OR key GLOB ? LIMIT 1',
                                      (b.PREFIX+'*',b.EMPTY+'*')).fetchone():
        return games
    return {name:{k:v for k,v in g.items() if k!='external'} for name,g in games.items()}


def _local_gate(db,reader,games,name,prior=()):
    _,rows,keys,_,_,_,retired = metadata._snapshot(reader,db.device)
    require(not rows and not retired)
    flags,orphan,reserved = pending._map(db.device,games,rows,keys,retired,prior,
        coordination=c.footprint(coordination.directory(db)))
    require(not orphan and not flags.get(name))
    if name in games:c.isolated(games,name)
    return reserved


@dataclass(frozen=True,slots=True,repr=False)
class BackupTicket:
    name: str
    nonce: object
    identity: tuple
    owner: tuple
    generation: int


def _backup_owner(ticket,row):
    active,roots = ticket.owner
    folders = {a:(folder,title) for a,folder,title in roots}
    accounts = sorted({row.get('account'),active[0] if active else None}-{None})
    return ticket.identity[0],ticket.name,active,tuple((a,folders.get(a)) for a in accounts)


@dataclass(frozen=True,slots=True,repr=False)
class BackupRequest:
    name: str
    ticket: BackupTicket
    row_json: str
    owner: tuple
    observed: bool

    def expected(self):
        """Fresh R2 inputs for one invocation. No shared mutable containers."""
        return {self.name:json.loads(self.row_json)},(*self.owner[:3],list(self.owner[3]))


class Session:
    def __init__(self,db):
        self.db = db
        self.path = Path(db.path).absolute()
        self.identity = self._identity()
        self._backup_nonce = object()
        with archive._reader(db) as conn:
            self.before,self.owner = _read(db,conn)
        self.pins = {}
        for name,g in self.before.items():
            try:self.pins[name] = _pin(g)
            except (ValueError,OSError,KeyError,TypeError):pass
        self.waiting = set()
        self.unconfirmed = {}
        self.generation = {n:0 for n in self.before}
        self.conflicts = set()
        self.model = deepcopy(self.before)

    def check_inventory(self,name):
        # Historical metadata remains browseable with a legacy marker.
        # Do not feed an old reader a cache containing excluded identities.
        with archive._reader(self.db) as conn:
            if not conn.execute('SELECT 1 FROM meta WHERE key GLOB ? OR key GLOB ? LIMIT 1',
                                (b.PREFIX+'*',b.EMPTY+'*')).fetchone():return
            games,owner = _read(self.db,conn)
            self._expected(name,games,owner)
            _,binding = self.db._restore_context(conn,name)
            intent,excluded,_ = op._intent(self.db,conn,games,binding)
            require(not intent and not excluded)

    def ticket(self,name):
        return self.owner,self.generation.get(name)

    def check_ticket(self,name,ticket):
        require(ticket==self.ticket(name) and name not in self.conflicts and name not in self.waiting)

    def _identity(self):
        return self.db.device,c.physical_path(self.path)

    def _expected(self,name,games,owner):
        require(self.identity==self._identity() and owner==self.owner)
        require(c.encode(games.get(name))==c.encode(self.before.get(name)))
        if name in games:
            require(self.pins.get(name)==_pin(games[name]))

    def guard(self,name):
        require(name not in self.conflicts and name not in self.waiting and name not in self.unconfirmed)
        with archive._reader(self.db) as conn:
            revision = op._revision(conn)
            games,owner = _read(self.db,conn)
            self._expected(name,games,owner)
            if games[name].get('account') and owner[0] and owner[0][0] not in (None,games[name]['account']):
                raise ValueError(c.app.tr('Conectá la cuenta de Google original.'))
            local = _local(self.db,conn,games)
            if local is not games:
                _local_gate(self.db,conn,local,name)
                c.app.validate_roots(local[name])
                require(op._revision(conn)==revision)
                return
            view = op._inspect(self.db,name,conn)
            # Legacy profiles can lack a generated game key. The legacy
            # engines cannot enforce per-file exclusions, so refuse byte work.
            require(view.fingerprint and view.reasons <= {'incomplete','pending-backup','trial'})
            require(not view.excluded)
            require(revision==op._revision(conn))
            return view

    @contextmanager
    def _writer(self,reader,revision,stamps):
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=rw',uri=True,timeout=.05)) as conn,conn:
            conn.execute('PRAGMA synchronous=FULL')
            conn.execute('BEGIN IMMEDIATE')
            require(op._revision(reader)==revision)
            def verify():
                require(self._identity()==self.identity)
                require(all(r._stamp(p)==v for p,v in stamps.items()))
            verify()
            yield conn
            require(conn.total_changes==1)
            verify()

    def commit(self,name,after,*,kind='update'):
        """Persist exactly one reviewed row. A missing key never implies deletion."""
        db = self.db
        require(kind in ('update','observe','backup','edit','add'))
        db._text(name,'game name')
        after = _private_fields_removed(deepcopy(after))
        old = self.before.get(name)
        require((old is None)==(kind=='add'))
        if kind=='add':
            require('local_branch' not in after)
            require(after.get('id') in (None,'') and after.get('base') in (None,{}))
        if name in self.unconfirmed:
            require(kind=='backup' and after==self.unconfirmed[name])
        require(name not in self.conflicts and (kind=='observe' or name not in self.waiting))
        if kind=='observe':
            require(old is not None and old.get('observe') and not old.get('trial'))
            require(c.encode(after)==c.encode(self.model[name]))
            after = dict(old,pending_backup=True)
        if kind!='observe' and after.get('pending_backup'):
            require(old and old.get('pending_backup') is True)
        if kind in ('update','edit'):
            require(all((k in old)==(k in after) and c.encode(old.get(k))==c.encode(after.get(k))
                        for k in ('id','base','local_branch')))
        if kind=='backup':
            require('local_branch' not in old and 'local_branch' not in after)
            require(after.get('id') and 'base' in after and not after.get('pending_backup'))
            require(all(old.get(k)==after.get(k) for k in
                        ('save','locations','cloud','account','exe','observe','mode','drive_folder','drive_root')))
            require(not old.get('game_key') or old['game_key']==after.get('game_key'))
        elif old and old.get('pending_backup'):
            require(after.get('pending_backup') is True)
            require(all(old.get(k)==after.get(k) for k in
                        ('save','locations','cloud','account','exe','observe','mode','id','base')))
        key = c.digest(b.PREFIX+c.digest([db.device,name]))[:32]
        with coordination.exclusive(db,key) as lock,b._interlock(db) as shared,archive._reader(db) as reader:
            rev = op._revision(reader)
            games,owner = _read(db,reader)
            self._expected(name,games,owner)
            if c.encode(old)==c.encode(after) and kind=='update':return
            future = dict(games,**{name:after})
            # A route edit must compare the full bindings, even if that
            # requires reconnecting a previously configured external target.
            if not old or any(old.get(k)!=after.get(k) for k in ('save','cloud','locations','mirror')):
                local,proposed = games,future
            else:
                local = _local(db,reader,games)
                proposed = _local(db,reader,future)
            if local is games and proposed is future:
                index = pending.inspect(db,expected=games,proposed=future)
                require(not index.rejected and name not in index.parent_review)
                if old is not None:require(not index.blocked(name))
            else:
                prior = _local_gate(db,reader,local,name)
                _local_gate(db,reader,proposed,name,prior)
            active = owner[0][0] if owner[0] else None
            account = after.get('account')
            if account and account!=active:
                require(old and old.get('account')==account and not active)
            stamps = {}
            for mapping in ([local,proposed] if old else [proposed]):
                g = mapping[name]
                c.isolated(mapping,name)
                c.app.validate_roots(g)
                roots = dict((a,(f,t)) for a,f,t in owner[1])
                ids = sorted({g.get('account'),active}-{None})
                binding = db.device,name,owner[0],[(a,roots.get(a)) for a in ids]
                intent,excluded,terms = op._intent(db,reader,mapping,binding)
                require(not intent and (not excluded or kind in ('observe','edit','add')))
                stamps.update({Path(p):s for p,s in terms})
                stamps.update(b._gate_stamps(db,binding,g))
            if kind=='backup':
                from nube import VERSION
                def verified(version,base):
                    require(isinstance(version,str) and VERSION.fullmatch(version))
                    path = Path(after['cloud'])/version
                    stamps[path] = r._stamp(path)
                    b._residue(stamps[path])
                    index = c.app.verified_library_version(after,path,lambda:None)
                    require(index['files']==base)
                    return index

                index = verified(after['id'],after['base'])
                parent = old.get('id')
                if after['id']==parent:
                    require(after['base']==old.get('base'))
                else:
                    if parent:verified(parent,old.get('base'))
                    else:require(not old.get('base'))
                    require(index.get('parent')==parent and 'parents' not in index)
                def inventory():
                    require(all(p.is_file() for p,k in c.roots(after) if k=='file'))
                    return b._sources(after,excluded)
                sources = inventory()
                current = c.app.local_files(after)
                require(sources==inventory())
                stamps.update(sources.values())
                if current!=after['base']:
                    # Only an in-session retry of a new verified child can
                    # advance metadata while leaving another close due.
                    require(old.get('pending_backup') and name in self.unconfirmed and after['id']!=parent)
                    after['pending_backup']=True
            pin = _pin(after)
            raw = json.dumps(after,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            lock()
            shared()
            # Metadata only around SQL. External writers can still change
            # files after the last check, outside SQLite's control.
            with self._writer(reader,rev,stamps) as conn:
                require(_pin(after)==pin)
                if kind=='backup':require(inventory()==sources)
                if old is not None:
                    if self.pins[name]!=_pin(old):raise PermissionError()
                    previous, = conn.execute('SELECT profile FROM games WHERE device_id=? AND name=?',
                                             (db.device,name)).fetchone()
                    require(c.encode(json.loads(previous))==c.encode(old))
                    conn.execute('UPDATE games SET profile=?,account_id=? WHERE device_id=? AND name=? AND profile=?',
                                 (raw,account,db.device,name,previous))
                else:
                    normalized = name.strip().casefold()
                    names = conn.execute('SELECT name FROM games WHERE device_id=?',(db.device,))
                    require(all(existing.strip().casefold()!=normalized for existing, in names))
                    conn.execute('INSERT INTO games SELECT ?,?,?,coalesce(max(position),-1)+1,? '
                                 'FROM games WHERE device_id=?',(db.device,name,account,raw,db.device))
                require(_pin(after)==pin)
                if kind=='backup':require(inventory()==sources)
        self.unconfirmed.pop(name,None)
        self.generation[name] = self.generation.get(name,0)+1
        self.before[name] = after
        self.pins[name] = pin
        if kind=='observe':
            self.model[name]['pending_backup'] = True
            self.waiting.discard(name)
        else:self.model[name] = deepcopy(after)

    def _backup_ticket(self,name):
        require(name in self.before and name not in self.waiting and name not in self.conflicts)
        require(name not in self.unconfirmed and c.encode(self.model[name])==c.encode(self.before[name]))
        self._expected(name,self.before,self.owner)
        account,roots = self.owner
        return BackupTicket(name,self._backup_nonce,self.identity,(account,tuple(roots)),self.generation[name])

    def backup_ticket(self,name):
        """In-session correlation only. Cannot detect external change and exact reversal."""
        ticket = self._backup_ticket(name)
        with archive._reader(self.db) as reader:
            revision = op._revision(reader)
            self._expected(name,*_read(self.db,reader))
            require(op._revision(reader)==revision)
        return ticket

    def backup_request(self,name):
        """Snapshot the session projection. R2 must still validate it at use."""
        ticket = self._backup_ticket(name)
        row = self.before[name]
        observed = row.get('pending_backup',False)
        require(type(observed) is bool)
        request = BackupRequest(name,ticket,c.encode(row),_backup_owner(ticket,row),observed)
        with archive._reader(self.db) as reader:
            revision = op._revision(reader)
            games,owner = _read(self.db,reader)
            self._expected(name,games,owner)
            require(request.row_json==c.encode(games[name]))
            require(op._revision(reader)==revision)
        require(ticket==self._backup_ticket(name) and request.row_json==c.encode(self.before[name]))
        return request

    def adopt_backup(self,name,receipt,*,ticket):
        """Project a trusted in-process R2 result on the session thread only."""
        from nube import VERSION
        require(type(ticket) is BackupTicket and ticket.nonce is self._backup_nonce)
        require(type(ticket.generation) is int and ticket==self._backup_ticket(name))
        require(type(receipt) is b.BackupReceipt and type(receipt.row_json) is str)
        old = self.before[name]
        owner = _backup_owner(ticket,old)
        require(receipt.owner==owner and receipt.original_binding==b._binding(self.db,owner,old))
        row = json.loads(receipt.row_json,object_pairs_hook=c.app._unique_fields)
        require(type(row) is dict and c.encode(row)==receipt.row_json)
        require(type(receipt.version) is str and VERSION.fullmatch(receipt.version))
        require(row.get('id')==receipt.version and type(row.get('base')) is dict and row['base'])
        expected = dict(old)
        if receipt.outcome=='completed':
            require(old.get('pending_backup') is True)
            expected['pending_backup'] = False
        elif receipt.outcome in ('created','reconciled'):
            require(old.get('id')!=receipt.version)
            expected.update(id=receipt.version,base=row['base'])
            expected.pop('manual_restore',None)
            if old.get('manual_restore') is True or 'local_branch' in old:
                expected.pop('local_branch',None)
                if 'local_branch' in row:
                    require(type(row['local_branch']) is str and re.fullmatch('[0-9a-f]{64}',row['local_branch']))
                    expected['local_branch'] = row['local_branch']
            if 'account' in old or old.get('mirror'):expected['pending_upload'] = True
        else:
            require(receipt.outcome=='unchanged')
        require(c.encode(expected)==receipt.row_json)
        with archive._reader(self.db) as reader:
            revision = op._revision(reader)
            games,current = _read(self.db,reader)
            require(current==self.owner and c.encode(games.get(name))==receipt.row_json)
            require(ticket==self._backup_ticket(name))
            require(op._revision(reader)==revision)
        self.before[name] = row
        self.model[name] = deepcopy(row)
        self.generation[name] += 1

    def accepted(self,name,exact,visible):
        """Adopt only the known output of another durable CAS, never a newer row."""
        self.conflicts.add(name)
        with archive._reader(self.db) as conn:
            games,owner = _read(self.db,conn)
        if (self.identity!=self._identity() or owner!=self.owner
                or c.encode(games.get(name))!=c.encode(exact)):
            raise PermissionError()
        self.pins[name] = _pin(exact)
        self.conflicts.discard(name)
        self.generation[name] += 1
        self.before[name] = deepcopy(exact)
        self.model[name] = deepcopy(visible)

    def change_owner(self,account,folder=None,*,login=False):
        db = self.db
        if account is not None:db._text(account,'account ID')
        with archive._reader(db) as reader:
            rev = op._revision(reader)
            games,owner = _read(db,reader)
            require(owner[0]==self.owner[0] and self._identity()==self.identity)
            # A different account may have acquired a folder before first login.
            # Never accept changes to a previously bound folder.
            require(set(self.owner[1])<=set(owner[1]))
            if login:
                # OAuth can establish the first binding or reconnect it, never switch.
                require(folder is None and account and owner==self.owner and
                        (not owner[0] or owner[0][0] in (None,account)))
                require(not self.waiting and not self.conflicts and not self.unconfirmed)
                require(c.encode(games)==c.encode(self.before))
                for name,g in games.items():
                    self._expected(name,games,owner)
                    if not owner[0] or owner[0][0] is None:require(g.get('account') in (None,account))
                require(op._revision(reader)==rev)
            if folder:require(owner==self.owner)
            active,roots = owner
            if folder:
                require(active==(account,))
                for v in folder:db._text(v,'folder')
                roots = sorted([row for row in roots if row[0]!=account]+[(account,*folder)])
            else:active = (account,)
            if (active,roots)==owner==self.owner:return
            require(not self.waiting and not self.conflicts and not self.unconfirmed)
            index = pending.inspect(db,expected=games,owner=active[0])
            require(not index.review and not index.rejected and not index.parent_review and not any(index.reasons.values()))
            require(not any(g.get('pending_backup') for g in games.values()))
            require(not reader.execute('SELECT 1 FROM meta WHERE key GLOB ? LIMIT 1',(b.PREFIX+'*',)).fetchone())
            stamps = {}
            for name,g in games.items():
                self._expected(name,games,self.owner)
                stamps.update(b._gate_stamps(db,(db.device,name),g))
                intent,excluded,_ = op._intent(db,reader,games,(db.device,name))
                require(not intent and not excluded)
            if (active,roots)==owner:
                require(op._revision(reader)==rev)
                self.owner=owner
                return
            with self._writer(reader,rev,stamps) as conn:
                if folder:
                    conn.execute('INSERT INTO drive_roots VALUES (?,?,?) ON CONFLICT(account_id) DO UPDATE SET '
                                 'folder_id=excluded.folder_id,name=excluded.name',(account,*folder))
                else:
                    conn.execute('INSERT INTO settings VALUES (?,?) ON CONFLICT(device_id) DO UPDATE SET '
                                 'last_account=excluded.last_account',(db.device,account))
            if login:
                rows,who=_read(db,reader)
                require(who==(active,roots) and self._identity()==self.identity and c.encode(rows)==c.encode(games))
        self.owner = active,roots
        for name in self.generation:self.generation[name]+=1
