import idiomas
from idiomas import tr
import hashlib,json,os,re,shutil,subprocess,tempfile,uuid,zipfile,datetime,sys,time,queue,threading
from pathlib import Path
from typing import NamedTuple

def digest(data):
    return hashlib.sha256(data).hexdigest()

from ubicaciones import (restore_binding, ReviewedSwap, physical_path, cleanup_stage, check, roots, layout, source_files, fingerprints, validate_roots,
                         journal, location_rows, previous, recovery_moves, restore_set, hash_file, manual_data, check_manual_tree, check_private_name)

def manual_key(category,name):
    return digest(('manual/'+category+'/'+name.casefold()).encode())

def scan(folder):
    return fingerprints([(folder,'folder')])

def local_files(g):
    if manual_data(g):check_manual_tree(g)
    return fingerprints(roots(g))

def restore_marker(s):
    key=digest(os.fsencode(os.path.normcase(str(s))))[:24]
    return s.parent/('.savephoenix-restore-'+key+'.json')

def fsync_directory(p):
    # Windows does not expose portable directory fsync through os.open.
    if os.name!='nt':
        try:
            fd=os.open(p,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
            try: os.fsync(fd)
            finally: os.close(fd)
        except OSError:
            pass

def write_restore_marker(s,old,record=None):
    marker=restore_marker(s)
    fd,name=tempfile.mkstemp(prefix='.savephoenix-journal-',dir=s.parent)
    tmp=Path(name)
    created=None
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            created=os.fstat(f.fileno())
            data=dict(previous=old.name)
            if record:record.bind(data,created)
            json.dump(data,f)
            f.flush()
            os.fsync(f.fileno())
        if record:record.prepare(tmp,created,marker,data)
        # Never silently replace an outstanding record.
        if os.path.lexists(marker):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        tmp.rename(marker)
        fsync_directory(s.parent)
        return marker
    finally:
        if created is not None:
            try:
                if os.path.samestat(created,tmp.lstat()):tmp.unlink()
            except FileNotFoundError:
                pass

def previous_directory(s,marker):
    check(marker)
    try:
        if not marker.is_file() or marker.stat().st_size>8192:raise ValueError()
        record=json.loads(marker.read_text(encoding='utf-8'),object_pairs_hook=_unique_fields)
        restore_binding(record)
        if set(record)!={'previous'}:raise ValueError()
        name=record['previous']
        if not isinstance(name,str) or not re.fullmatch(re.escape(s.name)+r'\.previa-[a-f0-9]{8}',name):
            raise ValueError()
    except (OSError,RecursionError,TypeError,ValueError) as exc:
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.')) from exc
    return s.with_name(name)

def recover_interrupted_restore(s,check_record):
    marker=restore_marker(s)
    check_record()
    old=previous_directory(s,marker)
    if not os.path.lexists(s):
        if not os.path.lexists(old):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        check(old)
        if not old.is_dir():
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        # Restore the known previous directory; do not promote an incomplete staging directory.
        check_record()
        old.rename(s)
        fsync_directory(s.parent)
        check_record()
        marker.unlink()
        return True
    check(s)
    if not s.is_dir():
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    # The first rename never happened, or the replacement already completed.
    # Keep an existing save and any previous copy exactly as they are.
    check_record()
    marker.unlink()
    return False

def recovery_records(g):
    # Keep both the original GUI order and the later logical slot order.
    original=[(Path(row['path']),row['kind']) for row in location_rows(g)]
    candidates={restore_marker(Path(g['save'])):None}
    for items in (original,roots(g)):
        candidates[journal(items)]=items
    found={}
    for marker,items in candidates.items():
        try:marker.lstat()
        except FileNotFoundError:continue
        found[marker]=items
    return found

def recovery_pending(g):
    try:return bool(recovery_records(g))
    except (OSError,RuntimeError,ValueError):return True

def require_clear(g):
    if recovery_pending(g):
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))

def _seal(value):
    return digest(json.dumps(value,sort_keys=True,allow_nan=False).encode())

def _marker_key(marker):
    return 'restore-marker/'+digest(os.fsencode(os.path.normcase(str(marker))))

class RestoreCommit:
    """One reviewed profile. Only the marker fingerprint is retained with the DB commit."""
    def __init__(self,db,name,g,kind='history',defer=False):
        self.saved=False
        self.db,self.name,self.kind,self.defer=db,name,kind,defer
        self.expected=db.restore_context(name)
        profiles,self.owner=self.expected
        self.before=profiles[name]
        normalized=dict(self.before)
        self.operational={}
        for key in ('device','game_key'):
            if key in g:normalized.setdefault(key,g[key])
        # A successful sync immediately before choosing a branch can have
        # acknowledged the old head in memory. Never carry a changed identity.
        if g.get('synced_id')==g.get('id') and 'synced_id' in g and not g.get('pending_upload'):
            normalized['synced_id']=g['synced_id']
            normalized.pop('pending_upload',None)
            self.operational['synced_id']=g['synced_id']
        if normalized!=g:raise PermissionError()
        check_overlap(name,g,{n:v for n,v in profiles.items() if n!=name})

    def state(self,g):
        # Defaults for legacy device labels can be regenerated at startup.
        canonical=dict(g)
        canonical.pop('device',None)
        canonical.setdefault('game_key',digest(self.name.strip().casefold().encode()))
        return _seal([self.owner,canonical,
                      [physical_path(p.parent) for p,_ in roots(g)],physical_path(Path(g['cloud']))])

    def inventory(self):
        return sorted((p.name,physical_path(p),p.stat().st_size,p.stat().st_mtime_ns)
                      for p in Path(self.before['cloud']).glob('PG-*.zip'))

    def target(self,path,files,manual,before):
        self.path=path
        self.versions=self.inventory()
        self.original=_seal(before)
        self.preserve=False
        self.slots=[]
        for slot,kind in roots(self.before):
            self.slots.append(_seal(ReviewedSwap.state(slot,kind)))
        if fingerprints(roots(self.before))!=before:raise ValueError(tr('Falló la verificación.'))
        self.updated=dict(self.before,**self.operational)
        if self.operational:self.updated.pop('pending_upload',None)
        if self.kind=='trial':
            del self.updated['trial']
        elif self.kind=='import':
            self.updated['manual_restore']=True
        else:
            self.updated.update(id=path.name,base=files)
            if manual:self.updated['manual_restore']=True
            else:self.updated.pop('manual_restore',None)
        self.binding=[self.state(self.before),self.state(self.updated),self.original]

    def verify(self):
        if (self.db.restore_context(self.name)!=self.expected or
                self.state(self.before)!=self.binding[0] or self.inventory()!=self.versions or
                (physical_path(self.path),hash_file(self.path))!=self.source):
            raise ValueError(tr('Revisá el perfil y las copias pendientes.'))

    def commit(self,library=None):
        self.swap.check()
        self.verify()
        self.record.check()
        if library:
            account,folder,expected,manual=library
            result=self.db.commit_library_restore(account,folder,expected,self.name,self.path.name,
                self.updated['base'],manual,transaction=self)
            self.saved=True
            return result
        self.db.commit_restore(self.name,self.expected,self.updated,self.record)
        self.saved=True

    def reflect(self,g):
        if self.saved:
            for key in ('id','base','manual_restore','trial','pending_upload','synced_id'):
                if key in self.updated:g[key]=self.updated[key]
                else:g.pop(key,None)

    def remove(self):
        self.record.check_marker()
        self.record.marker.unlink()
        fsync_directory(self.record.marker.parent)
        self.retire(self.record.marker)

    def retire(self,marker):
        # An interrupted cleanup is harmless. Only retire this exact proof.
        import sqlite3
        try:self.db.marker_evidence(_marker_key(marker),retire=self.evidence)
        except sqlite3.Error:pass

    def committed(self,marker,checksum):
        return self.db.restore_proof(self.name)==_seal([checksum,physical_path(marker)])

class RestoreRecord:
    """Bind a transaction to its staged record, including legacy journal aliases."""
    def __init__(self,g,source_pin=None,transaction=None):
        self.transaction=transaction
        self.profile=g
        self.source_pin=source_pin

    def clear(self):
        if self.source_pin:self.source_pin.verify(profile=self.profile)
        require_clear(self.profile)

    def bind(self,data,created):
        if self.transaction:
            before,after,original=self.transaction.binding
            data['format']='SavePhoenix-R1'
            data['r1']=[before,after,_seal([original,data,created.st_dev,created.st_ino])]

    def finish(self,swap):
        tx=self.transaction
        if not tx:
            self.marker.unlink()
            return
        tx.record,tx.swap=self,swap
        self.proof=_seal([digest(self.payload),self.pin])
        if not tx.defer:tx.commit()

    def prepare(self,tmp,created,marker,data):
        if self.transaction:self.transaction.verify()
        self.marker=marker
        self.pin=physical_path(tmp)
        self.payload=json.dumps(data).encode()
        if not os.path.samestat(created,tmp.lstat()):
            raise ValueError(tr('Falló la verificación.'))
        self.clear()
        tx=self.transaction
        if tx:
            tx.evidence=json.dumps([_seal([digest(self.payload),self.pin]),tx.slots])
            tx.db.marker_evidence(_marker_key(marker),prepare=tx.evidence,context=(tx.name,tx.expected))
            self.clear()

    def check(self):
        if self.source_pin:self.source_pin.verify(profile=self.profile)
        self.check_marker()

    def check_marker(self):
        marker=self.marker
        if (set(recovery_records(self.profile))!={marker} or physical_path(marker)!=self.pin
                or marker.stat().st_nlink!=1 or marker.stat().st_size!=len(self.payload)
                or marker.read_bytes()!=self.payload):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))

def recovery_plan(g,others=(),*,suffix=None,transaction=None):
    """Inspect the record and pin the affected paths without replaying it."""
    protected=set(validate_roots(g))
    records=recovery_records(g)
    invalid=tr('Hay una restauración pendiente. Revisá la carpeta de partidas.')
    if len(records)!=1:raise ValueError(invalid)
    marker,items=next(iter(records.items()))
    pin=physical_path(marker)
    if not marker.is_file() or marker.stat().st_nlink!=1:raise ValueError(invalid)
    if marker.stat().st_size>(8192 if items is None else 65536):raise ValueError(invalid)
    checksum=hash_file(marker)
    data=json.loads(marker.read_text(encoding='utf8'),object_pairs_hook=_unique_fields)
    link=restore_binding(data)
    if transaction:
        transaction.preserve=False
        transaction.evidence=transaction.db.marker_evidence(_marker_key(marker))
        if transaction.evidence is not None:
            proof,slots=json.loads(transaction.evidence)
            if not link or proof!=_seal([checksum,pin]):raise ValueError(invalid)
    if link:
        if not transaction or not transaction.evidence or transaction.db.restore_context(transaction.name)!=transaction.expected:
            raise ValueError(invalid)
        committed=transaction.committed(marker,checksum)
        if transaction.state(transaction.before)!=link[int(committed)]:raise ValueError(invalid)
        transaction.cleanup_only=committed
        if committed:
            # SQLite attests to these exact marker bytes and this inode. The player
            # may have continued playing since then. Never inspect or move saves.
            return marker,items,pin,checksum,{},(),suffix
    elif transaction:transaction.cleanup_only=False
    if suffix is None:suffix=uuid.uuid4().hex[:10]
    if not re.fullmatch('[0-9a-f]{10}',suffix):raise ValueError(invalid)
    moves=[]
    if items is None:
        if layout(g)!=['/']:raise ValueError(invalid)
        save=Path(g['save'])
        old=previous_directory(save,marker)
        pairs=[(save,old,'folder')]
        if link and os.path.lexists(old) and os.path.lexists(save):
            moves=[(save,save.with_name(save.name+'.interrumpida-'+suffix)),(old,save)]
    else:
        if layout(g)==['/']:raise ValueError(invalid)
        token,moves=recovery_moves(items,suffix=suffix)
        pairs=[(path,previous(path,token),kind) for path,kind in items]
    # A prior folder is outside the configured roots. It may have been
    # assigned to another profile since the interruption.
    for other in others:
        protected.update(p.resolve() for p,_ in roots(other))
        protected.update(Path(other[k]).resolve() for k in ('cloud','mirror') if other.get(k))
    displaced=[dest for source,dest in moves if any(source==p for p,_,_ in pairs)]
    for candidate in [marker]+[old for _,old,_ in pairs]+displaced:
        path=candidate.resolve()
        if any(path.is_relative_to(p) or p.is_relative_to(path) for p in protected):
            raise ValueError(tr('Separá las carpetas.'))
    targets={}
    for dest,old,kind in pairs:
        for path in (dest,old):
            pin_path=physical_path(path)
            if pin_path[-1] is not None and not (path.is_dir() if kind=='folder' else path.is_file()):
                raise ValueError(invalid)
            targets[path]=ReviewedSwap.state(path,kind)
        if items is None and targets[dest][1][-1] is None and targets[old][1][-1] is None:
            raise ValueError(invalid)
    if items is None and targets[save][1][-1] is None:moves.append((old,save))
    if link:
        if len(slots)!=len(pairs):raise ValueError(invalid)
        missing=[]
        for i,(dest,old,kind) in enumerate(pairs):
            existed=items is None or data['present'][i]
            saved=targets[old][1][-1] is not None
            active=targets[dest][1][-1] is not None
            if saved and _seal(targets[old])!=slots[i]:raise ValueError(invalid)
            if existed and not active:
                if not saved:raise ValueError(invalid)
                missing.append((old,dest))
            if existed and not saved and _seal(targets[dest])!=slots[i]:
                transaction.preserve=True
        # A location already recovered or never moved may have advanced.
        # Do not rewind the other active locations in that case.
        if transaction.preserve or getattr(transaction,'keep_active',False):
            transaction.preserve=True
            moves=missing
    if physical_path(marker)!=pin or hash_file(marker)!=checksum:raise ValueError(invalid)
    for src,dest in moves:
        if dest in displaced:
            if dest not in targets and os.path.lexists(dest):raise ValueError(invalid)
            targets[dest]=(targets[src][0],targets[src][1][:-1]+(None,),None)
    return marker,items,pin,checksum,targets,tuple(moves),suffix

def recover_pending(g,expected,guard,others=(),*,transaction=None):
    # Only the reviewed moves may run. A partial transaction leaves the journal
    # and any displaced copies intact for a fresh, explicit review.
    guard()
    marker,items,pin,checksum,targets,moves,suffix=expected
    changed=tr('La partida cambió durante la copia. Reintentá.')
    if recovery_plan(g,others,suffix=suffix,transaction=transaction)!=expected:raise ValueError(changed)
    def check_context():
        guard()
        if transaction and transaction.evidence:
            if transaction.db.marker_evidence(_marker_key(marker),context=(transaction.name,transaction.expected))!=transaction.evidence:
                raise ValueError(changed)
        if (recovery_records(g)!={marker:items} or physical_path(marker)!=pin
                or marker.stat().st_nlink!=1 or marker.stat().st_size>65536 or hash_file(marker)!=checksum):
            raise ValueError(changed)
    swap=ReviewedSwap.for_recovery(check_context,targets)
    for source,dest in moves:
        swap.move(source,dest)
        fsync_directory(dest.parent)
    swap.check()
    marker.unlink()
    if transaction and transaction.evidence:transaction.retire(marker)
    require_clear(g)

def paths(g):
    validate_roots(g)
    require_clear(g)
    s,b=Path(g['save']),Path(g['cloud'])
    if not b.is_dir() or any(not (p if k=='folder' else p.parent).is_dir() for p,k in roots(g)):
        raise ValueError(tr('Elegí carpetas específicas disponibles.'))
    return s,b

def history(g):
    # A save directory can be missing between two renames. Only the cache
    # needs to be available to inspect the local archive inventory.
    validate_roots(g)
    folder=Path(g['cloud'])
    if not folder.is_absolute():raise ValueError(tr('Historial inválido.'))
    for path in (*reversed(folder.parents),folder):check(path)
    if not folder.is_dir():raise ValueError(tr('Historial inválido.'))
    return listed_archives(folder)

def listed_archives(folder):
    copies=list(folder.glob('PG-*.zip'))
    for p in copies: check(p)
    return sorted(copies,reverse=True)

def clear_guard(g,external):
    def checked():
        if external:external()
        require_clear(g)
    return checked

def backup(g, merge=None, guard=None):
    s,b=paths(g)
    guard=clear_guard(g,guard)
    guard()
    parent=g.get('id')
    if manual_data(g):
        check_manual_tree(g)
        # Every local-only snapshot is self-contained. A new backup after a
        # restore continues chronological history without orphaning later saves.
        heads,_=graph(g)
        if len(heads)>1:raise ValueError(tr('Hay versiones en conflicto. Revisá el historial y elegí cuál seguir.'))
        if heads:parent=heads[0]
    sources=dict(source_files(roots(g)))
    files={name:hash_file(p) for name,p in sources.items()}
    if not files: raise ValueError(tr('No hay partidas para respaldar.'))
    if merge is None and files==g.get('base') and any(p.name==g.get('id') and info(p).get('layout',['/'])==layout(g) for p in history(g)):
        guard()
        return False
    return write_snapshot(g,b,sources,files,parent,merge,guard)

def write_snapshot(g,b,sources,files,parent,merge,guard):
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
    target=b/('PG-'+stamp+'-'+uuid.uuid4().hex[:10]+'.zip')
    tmp=target.with_suffix('.partial')
    try:
        with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED) as z:
            index=dict(files=files,parent=parent,created=datetime.datetime.now(datetime.timezone.utc).isoformat())
            index.update(device=g.get('device') or 'PC',layout=layout(g))
            if g.get('game_key'): index['game_key']=g['game_key']
            if merge is not None: index['parents']=merge
            data=json.dumps(index).encode()
            _index_size(len(data))
            _validate_index(index)
            z.writestr('index.json',data)
            for name,source in sources.items():
                if guard: guard()
                z.write(source,'data/'+name)
        with zipfile.ZipFile(tmp) as z:
            for name,expected in files.items():
                with z.open('data/'+name) as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:
                        raise ValueError(tr('Falló la verificación.'))
            if guard: guard()
            if local_files(g)!=files:
                raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))
        with tmp.open('rb+') as stream: os.fsync(stream.fileno())
        if guard:guard()
        tmp.rename(target)
        require_clear(g)
        g.update(base=files,id=target.name)
        g.pop('manual_restore',None)
        if 'account' in g or g.get('mirror'): g['pending_upload']=True
        return True
    finally: tmp.unlink(missing_ok=True)

def backup_on_close(g,guard):
    backup(g,guard=guard)
    require_clear(g)
    external=g.get('external')
    if external and g['id']!=external.get('last') and g['id'] not in external['pending']:
        external['pending'].append(g['id'])

# At ~160 bytes per path and SHA-256 this allows about 100,000 entries.
# Bound the decoded manifest, never the size or compression ratio of save data.
MAX_INDEX_BYTES = 16 * 1024 * 1024
_RESERVED = re.compile(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]')

def _index_size(size):
    if size > MAX_INDEX_BYTES:
        raise ValueError(tr('El índice del respaldo supera el límite de seguridad.'))

def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(tr('Historial inválido.'))
    return obj

def _index_text(value):
    return isinstance(value,str) and not re.search(r'[\ud800-\udfff]',value)

def _validate_index(index):
    from nube import VERSION
    invalid = tr('El índice del respaldo está dañado o no es válido.')
    if not isinstance(index,dict) or not isinstance(index.get('files'),dict):
        raise ValueError(invalid)
    parent = index.get('parent')
    parents = index.get('parents',[])
    locations = index.get('layout',['/'])
    if (not isinstance(parents,list) or ('parents' not in index and 'parent' not in index)
            or any(not isinstance(n,str) or not VERSION.fullmatch(n) for n in parents)
            or (parent is not None and (not isinstance(parent,str) or not VERSION.fullmatch(parent)))
            or not isinstance(locations,list) or not locations
            or any(not _index_text(item) or not item for item in locations)
            or any(not _index_text(index[k]) for k in ('created','device','game_key') if k in index)):
        raise ValueError(invalid)
    # Historical local IDs are opaque strings. Portable transfers check the full ID separately.
    if 'game_key' in index and not index['game_key']:
        raise ValueError(invalid)
    if not index['files']:
        raise ValueError(tr('Respaldo vacío'))
    # Each directory maps a case-insensitive component to its original
    # spelling and children. A file has no children. Never rebuild prefixes.
    tree = {}
    for name,checksum in index['files'].items():
        if not isinstance(checksum,str) or not re.fullmatch('[a-f0-9]{64}',checksum):
            raise ValueError(invalid)
        if re.search(r'[\x00-\x1f<>:"\\|?*\ud800-\udfff]',name):
            raise ValueError(tr('Ruta no válida'))
        directory = tree
        parts = name.split('/')
        for i,part in enumerate(parts):
            if (not part or part.endswith((' ','.'))
                    or _RESERVED.fullmatch(part.partition('.')[0].rstrip(' ').upper())):
                raise ValueError(tr('Ruta no válida'))
            key = part.lower()
            last = i == len(parts)-1
            if key in directory:
                spelling,children = directory[key]
                if last or children is None or spelling != part:
                    raise ValueError(tr('Ruta no válida'))
            else:
                children = None if last else {}
                directory[key] = (part,children)
            directory = children

def _history_stamp(timestamp):
    try:
        return datetime.datetime.fromtimestamp(timestamp).strftime('%d/%m/%Y   %H:%M:%S')
    except (ValueError,OverflowError,OSError):
        # Rounding the last microseconds of year 9999 can produce year 10000.
        return '—'

def _check_pg_members(archive):
    # PG uses stored or deflated entries. Other codecs can expand an entire
    # block even when ZipExtFile.read requests a bounded amount of data.
    for member in archive.infolist():
        allowed=0x0808  # UTF-8 names and data descriptors (also valid with ZIP64).
        if member.compress_type==zipfile.ZIP_DEFLATED:
            allowed|=0x0006  # Deflate compression options.
        elif member.compress_type!=zipfile.ZIP_STORED:
            raise ValueError(tr('Historial inválido.'))
        if member.flag_bits & ~allowed:
            raise ValueError(tr('Historial inválido.'))

def _read_index(archive):
    _check_pg_members(archive)
    import zlib
    invalid = tr('El índice del respaldo está dañado o no es válido.')
    entries = [e for e in archive.infolist() if e.filename == 'index.json']
    if len(entries) != 1 or entries[0].orig_filename != 'index.json':
        raise ValueError(invalid)
    entry = entries[0]
    _index_size(entry.file_size)
    try:
        with archive.open(entry) as stream:
            raw = stream.read(MAX_INDEX_BYTES + 1)
        if len(raw) != entry.file_size:
            raise ValueError(invalid)
        index = json.loads(raw.decode('utf-8'),object_pairs_hook=_unique_fields)
    except (ValueError,EOFError,zipfile.BadZipFile,zlib.error,RuntimeError) as exc:
        raise ValueError(invalid) from exc
    _validate_index(index)
    expected = {'index.json', *('data/'+n for n in index['files'])}
    if len(archive.infolist()) != len(expected) or set(archive.namelist()) != expected:
        raise ValueError(tr('Falló la verificación.'))
    return index

def info(p,source_pin=None):
    if source_pin:source_pin.verify(p)
    with zipfile.ZipFile(p) as z:
        if source_pin:source_pin.verify(p,z)
        return _read_index(z)

def graph(g):
    return archive_graph(history(g))

def archive_graph(copies,metadata=info):
    # Los ZIP antiguos registran un solo padre.
    nodes={}
    for p in copies:
        data=metadata(p)
        parents=data.get('parents') if 'parents' in data else ([data['parent']] if data['parent'] else [])
        nodes[p.name]=set(parents)
    used=set().union(*nodes.values())
    if used-nodes.keys():
        raise ValueError(tr('Historial incompleto. Sincronizá las copias faltantes.'))
    heads=sorted(nodes.keys()-used)
    pending={n:0 for n in nodes}
    for parents in nodes.values():
        for name in parents: pending[name]+=1
    queue=heads.copy()
    while queue:
        for name in nodes[queue.pop()]:
            pending[name]-=1
            if not pending[name]: queue.append(name)
    if any(pending.values()): raise ValueError(tr('Historial circular. Revisá las copias.'))
    return heads,nodes

def _same_archive(previous,current):
    return all(getattr(previous,k)==getattr(current,k)
               for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns'))

class StaleHistory(ValueError):pass

def _history_profile(g):
    fields=('key','game_id','game_key','drive_root','category','save','cloud','locations','exe','account',
                'root','drive_folder','mirror','id','mode','trial','manual_restore')
    return json.dumps([g.get(k) for k in fields],sort_keys=True,default=str)

class HistoryPin(NamedTuple):
    # Safe to pass to background tasks. Never capture a Tk callback.
    path:Path
    stat:os.stat_result
    cancelled:threading.Event
    db:object
    owner:object
    signature:str

    def verify(self,path=None,archive=None,*,profile=None):
        import sqlite3
        try:
            check(self.path)
            valid=((path is None or path==self.path)
                   and (profile is None or _history_profile(profile)==self.signature)
                   and _same_archive(self.stat,self.path.stat())
                   and (archive is None or _same_archive(self.stat,os.fstat(archive.fp.fileno())))
                   and not self.cancelled.is_set() and self.db.last_account()==self.owner)
        except (OSError,ValueError,sqlite3.Error):
            valid=False
        if not valid:raise StaleHistory(tr('Llegaron nuevas versiones. Volvé a elegir.'))

def local_inventory(g):
    # Read each bounded manifest once. Never retain payloads or per-file maps.
    entries={}
    damaged=False
    for path in history(g):
        try:
            with zipfile.ZipFile(path) as archive:
                stat=os.fstat(archive.fp.fileno())
                index=verified_index(g,archive)
            if not _same_archive(stat,path.stat()):raise ValueError
            entries[path]=({k:index[k] for k in ('device','created','parent','parents') if k in index},stat)
        except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,EOFError):
            damaged=True
    try:heads=archive_graph(entries,lambda p:entries[p][0])[0]
    except ValueError:damaged=True
    return (None if damaged else heads),entries

def _branch_inventory(db,request,profile):
    # Read-only: an exact R2 branch is a display hint, never an action permit.
    from recovery_protocol import operations as op
    name=request.name
    view=op.inspect(db,name)
    with op.admit(db,view,'history') as check, op.archive._reader(db) as conn:
        games,owner=db._restore_context(conn,name)
        g=games[name]
        op.require(op.b._same_profile(name,request.expected(),games,owner))
        op.require(not view.excluded and not g.get('manual_restore'))
        heads,entries=local_inventory(profile)
        if heads and len(heads)>1 and g['id'] in heads:
            parent,_,branch=op.b._history(g,conn=conn,owner=owner)
            check()
            if branch and parent==g['id']:return heads,entries,view
        return heads,entries


def _inventory_worker(profile,out,branch=None):
    # No widget references, callbacks or exception frames cross this boundary.
    try:result=_branch_inventory(*branch,profile) if branch else local_inventory(profile)
    except Exception:result=(None,{})
    out.put(result)

def candidate(g):
    if g.get('trial'): raise ValueError(tr('Prueba activa.'))
    if g.get('manual_restore'): return
    return next_archive(g,*graph(g))

def next_archive(g,heads,nodes,*,preview_only=False):
    if not heads: return
    if len(heads)!=1: raise ValueError(tr('Hay versiones en conflicto. Revisá el historial y elegí cuál seguir.'))
    folder=Path(g['cloud']) if preview_only else paths(g)[1]
    if heads[0]==g.get('id'): return
    local=local_files(g)
    if local and (local!=g.get('base') or g.get('id') not in nodes):
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    if not local and g.get('base'):
        raise ValueError(tr('La carpeta quedó vacía. Restaurá manualmente.'))
    p=folder/heads[0]
    check_layout(g,info(p))
    return p

def check_layout(g,index):
    if g.get('game_key') and index.get('game_key',g['game_key'])!=g['game_key']:
        raise ValueError(tr('La copia pertenece a otro juego. Revisá el destino.'))
    if index.get('layout',['/'])!=layout(g):
        raise ValueError(tr('Los identificadores de las ubicaciones no coinciden con el respaldo.'))

def apply_ready(g,expected,guard,*,source_pin=None,transaction=None):
    guard()
    p=candidate(g)
    if not p or p.name!=expected: raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
    return restore(g,p,require_closed=guard,clean=True,source_pin=source_pin,transaction=transaction)

def preview(g,p,source_pin=None):
    index=info(p,source_pin)
    check_layout(g,index)
    return preview_changes(g,index,local_files(g))

def preview_changes(g,index,before):
    files=index['files']
    locations='\n'.join(str(p) for p,_ in roots(g))
    return locations+'\n'+tr('Dispositivo {device} · {add} nuevos · {change} cambios · {remove} retirados').format(
        device=index.get('device','—'),add=len(files.keys()-before.keys()),
        change=sum(files[k]!=before[k] for k in files.keys()&before.keys()),
        remove=len(before.keys()-files.keys()))

def resolve(g,p,require_closed=None,*,source_pin=None,transaction=None):
    if g.get('trial'): raise ValueError(tr('Terminá la prueba primero.'))
    heads,_=graph(g)
    if len(heads)<2 or p.name not in heads or p.parent!=paths(g)[1]:
        raise ValueError(tr('Seleccioná una de las versiones en conflicto.'))
    # Choosing a branch restores it. Joining branches is a separate decision.
    return restore(g,p,manual=True,require_closed=require_closed,source_pin=source_pin,transaction=transaction)

def validate_profile(name,g,games):
    paths(g)
    check_overlap(name,g,games)

def check_overlap(name,g,games):
    for title,other in games.items():
        if title.strip().casefold()==name.strip().casefold():
            raise ValueError(tr('Ya existe un juego con ese nombre.'))
        for x in validate_roots(g):
            for y in [p.resolve() for p,_ in roots(other)]+[Path(other[k]).resolve() for k in ('cloud','mirror') if other.get(k)]:
                if x==y or x in y.parents or y in x.parents:
                    raise ValueError(tr('Esa carpeta se cruza con otra de {title}. Elegí carpetas independientes.').format(title=title))

def persist(cfg,games):
    tmp=cfg.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(games,f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(cfg)

def verified_index(g,archive):
    index=_read_index(archive)
    check_layout(g,index)
    files=index['files']
    if manual_data(g):
        if index.get('game_key')!=g['game_key'] or index.get('layout')!=layout(g):
            raise ValueError(tr('Historial inválido.'))
        if roots(g)[0][1]=='file' and set(files)!={'0/slot'}:
            raise ValueError(tr('Historial inválido.'))
        for key in files:
            for part in key.split('/'):check_private_name(part)
    if layout(g)!=['/']:
        kinds={str(i):kind for i,(_,kind) in enumerate(roots(g))}
        for name in files:
            number,sep,rel=name.partition('/')
            if not sep or number not in kinds or (kinds[number]=='file' and rel!='slot'):
                raise ValueError(tr('Ruta no válida'))
    return index

def validate_external_folder(folder,profiles):
    # GUID paths and ordinary drive paths may refer to the same directory.
    ancestors=[p.stat() for p in (folder,*folder.parents)]
    for profile in profiles:
        protected=[p for p,_ in roots(profile)]+[Path(profile[k]) for k in ('cloud','mirror') if profile.get(k)]
        for path in protected:
            try: info=path.stat()
            except FileNotFoundError:continue
            if any(os.path.samestat(info,ancestor) for ancestor in ancestors):
                raise ValueError(tr('Separá las carpetas.'))

class PrivateArchive(ValueError):
    pass

def private_part(part):
    return (re.search(r'[^@\s]+@[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}',part)
            and not re.fullmatch(r'[^@]+@\d+\.sav',part,re.I)
            or re.fullmatch(r'(?i)(credentials|client_secret|token|refresh_token|access_token|passwords?|id_rsa)([._-].*)?|\.env.*|.*\.(pem|pfx|key|p12|kdbx)',part))

def export_alias(value):
    import unicodedata
    if isinstance(value,str):
        value=unicodedata.normalize('NFC',value.strip(' '))
    if not isinstance(value,str) or not any(c.isalnum() for c in value) or not re.fullmatch(r'[\w -]{1,24}',value) or _RESERVED.fullmatch(value.upper()):
        raise ValueError(tr('Usuario actual → Editar nombre. Usá de 1 a 24 letras o números, con espacios o guiones. Evitá nombres reservados, correos y rutas.'))
    return value

def _ask_profile_name(root, suggestion):
    import tkinter as tk
    from tkinter import ttk,messagebox
    pane=tk.Toplevel(root)
    pane.title(tr('Usuario actual'))
    pane.transient(root)
    box=ttk.Frame(pane,padding=16)
    box.pack(fill='both',expand=True)
    ttk.Label(box,wraplength=390,justify='left',text=tr('Nombre para esta cuenta en esta PC y en futuras exportaciones USB. Podés editarlo u omitirlo. No se envía a Google.')).pack(anchor='w')
    entry=ttk.Entry(box,width=32)
    entry.pack(fill='x',pady=12)
    entry.insert(0,suggestion)
    entry.selection_range(0,'end')
    result=None
    def accept():
        nonlocal result
        try:result=export_alias(entry.get())
        except ValueError as exc:
            messagebox.showwarning('SavePhoenix',str(exc),parent=pane)
            return
        pane.destroy()
    ttk.Button(box,text=tr('Omitir'),command=pane.destroy).pack(side='left')
    ttk.Button(box,text=tr('Guardar nombre'),command=accept).pack(side='right')
    pane.bind('<Escape>',lambda event:pane.destroy())
    pane.grab_set()
    entry.focus_set()
    root.wait_window(pane)
    return result

def verify_cloud_zip(stream,key,guard):
    with zipfile.ZipFile(stream) as archive:
        index=_read_index(archive)
        spec=index.get('layout',['/'])
        if index.get('game_key')!=key or (spec!=['/'] and
                (len(set(spec))!=len(spec) or any(not re.fullmatch('v2:(file|folder):[a-f0-9]{64}',s) for s in spec))):
            raise ValueError()
        for path,expected in index['files'].items():
            if spec!=['/']:
                number,sep,rel=path.partition('/')
                if (not sep or not re.fullmatch('0|[1-9][0-9]*',number) or int(number)>=len(spec)
                        or spec[int(number)].startswith('v2:file:') and rel!='slot'):
                    raise ValueError()
            for part in path.split('/'):
                if private_part(part):raise PrivateArchive()
            checksum=hashlib.sha256()
            with archive.open('data/'+path) as data:
                while chunk:=data.read(1024*1024):
                    guard()
                    checksum.update(chunk)
            if checksum.hexdigest()!=expected:raise ValueError()
        return spec

def export_library(session,owner,root_id,items,folder,profiles,guard,completed,progress=lambda event:None,alias=None,counts=None):
    """Only read Drive. Publish each verified original independently of the final index."""
    import drive_folders as drive,intercambio,zlib,catalogo_local
    from contextlib import closing
    from ubicaciones import validate_feedback_path,validate_manual_path,_exclude_profile_paths
    guard()
    alias=export_alias(tr('Jugador') if alias is None else alias)
    if counts is None:counts={}
    counts.update(invalid=0,private=0)
    validate_manual_path(folder,removable=True)
    selected=folder.stat()
    validate_feedback_path(folder/'index.json',profiles,removable=True)
    shared=folder/'SavePhoenix'
    existing=None
    if os.path.lexists(shared):
        existing=shared.lstat()
        check(shared)
        if getattr(shared.lstat(),'st_file_attributes',0)&1024:raise PermissionError()
        _exclude_profile_paths(shared/'index.json',profiles)
    if os.name=='nt':
        folder=intercambio.external_folder(intercambio.bind_external(folder))
    if not os.path.samestat(selected,folder.stat()):raise PermissionError()
    pinned={p:p.lstat() for p in (*reversed(folder.parents),folder)}
    def validate():
        for path,stat in pinned.items():
            check(path)
            now=path.lstat()
            if getattr(now,'st_file_attributes',0)&1024 or not os.path.samestat(stat,now):raise PermissionError()
    def mkdir(path):
        guard()
        validate()
        path.mkdir()
        pinned[path]=path.lstat()
        validate()
    def publish(target,write,*,partial=False):
        validate()
        temp=target.with_name('.'+uuid.uuid4().hex+'.partial')
        with temp.open('x+b') as stream:
            original=os.fstat(stream.fileno())
            def own():
                validate()
                stat=temp.lstat()
                if stat.st_nlink!=1 or not os.path.samestat(original,stat):raise PermissionError()
            try:
                write(stream)
                stream.flush()
                os.fsync(stream.fileno())
                if not partial:guard()
                stream.close()
                own()
                if os.name=='nt':
                    os.rename(temp,target)  # Windows refuses an existing destination.
                else:
                    os.link(temp,target,follow_symlinks=False)
            finally:
                stream.close()
                if os.path.lexists(temp):
                    validate()
                    if os.path.samestat(original,temp.lstat()):temp.unlink()
    def inventory():
        issues=[]
        found=drive.discover(session,owner,root_id,guard,issues=issues)
        if not found or sorted(items,key=lambda i:i['game_id'])!=sorted(found,key=lambda i:i['game_id']):
            raise PermissionError()
        return sorted(issues)
    initial=inventory()
    counts['invalid']=len(initial)
    shared=folder/'SavePhoenix'
    if existing is not None:
        pinned[shared]=existing
        validate()
    else:
        mkdir(shared)
    base=shared/(alias+'-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:10])
    mkdir(base)
    progress((base.name,0))
    def manifest(complete):
        data=json.dumps(dict(schema=1,complete=complete,archives=completed),indent=2).encode()
        publish(base/'index.json',lambda out:out.write(data),partial=not complete)
    try:
        failed=bool(initial)
        inventories=[]
        for i,item in enumerate(items,1):
            progress((base.name,i))
            guard()
            key=item['game_id']
            skipped=[]
            try:versions=drive.library_versions(session,item,guard,skipped=skipped)
            except ValueError:
                failed=True
                continue
            inventories.append((item,versions,sorted(skipped)))
            counts["invalid"]+=len(skipped)
            if skipped:failed=True
            if not versions:
                failed=True
                continue
            title=item['name']
            label=re.sub(r'[^\w -]','_',title[:42]) if '@' not in title else 'Game'
            dest=base/(label+'-'+key[:16])
            mkdir(dest)
            mkdir(dest/'versions')
            hints=[dict(root=r['root'],relative=r['relative']) for r in catalogo_local.CATALOG
                   if r['appid']==item.get('steam_id')]
            for name,(remote,expected) in versions.items():
                guard()
                entry=dict(game=dest.name,game_key=key,version=name,path=(dest/'versions'/name).relative_to(base).as_posix())
                def download(out):
                    with closing(session[0].get(drive.FILES+'/'+remote,params={'alt':'media'},
                                               timeout=(20,30),stream=True)) as response:
                        response.raise_for_status()
                        for block in response.iter_content(chunk_size=1024*1024):
                            guard()
                            out.write(block)
                    out.seek(0)
                    md5=hashlib.md5()
                    sha=hashlib.sha256()
                    while block:=out.read(1024*1024):
                        guard()
                        md5.update(block)
                        sha.update(block)
                    if md5.hexdigest()!=expected:raise ValueError()
                    slots=verify_cloud_zip(out,key,guard)
                    entry.update(sha256=sha.hexdigest(),slots=slots,
                                 hint=hints[0] if len(hints)==1 and slots==['/'] else None)
                try:
                    datetime.datetime.strptime(name[3:18],'%Y%m%d-%H%M%S')
                    publish(dest/'versions'/name,download)
                except PrivateArchive:
                    counts['private']+=1
                    failed=True
                    continue
                except (ValueError,zipfile.BadZipFile,EOFError,zlib.error):
                    counts['invalid']+=1
                    failed=True
                    continue
                completed.append(entry)
            del pinned[dest/'versions'],pinned[dest]
        for item,versions,prior in inventories:
            skipped=[]
            if versions!=drive.library_versions(session,item,guard,skipped=skipped) or prior!=sorted(skipped):failed=True
        if inventory()!=initial:failed=True
        guard()
    except Exception:
        if completed:
            try:manifest(False)
            except (OSError,ValueError):pass
        raise
    manifest(not failed)
    return not failed

def portable_zip(g, source, destination, guard, *, importing=False, profiles=(), source_pin=None):
    """Rebuild one self-contained snapshot, then publish with the existing verified copy."""
    import intercambio, nube
    guard()
    if manual_data(g):validate_roots(g)
    check(source)
    check(destination)
    if not nube.VERSION.fullmatch(source.name) or not source.is_file() or not destination.is_dir():
        raise ValueError(tr('Historial inválido.'))
    cache=Path(g['cloud']).resolve()
    target=destination.resolve()
    if importing:
        if (target!=cache or intercambio.connected(g) or g.get('auto') or g.get('observe')
                or g.get('mode','manual')!='manual' or g.get('id') or any(target.iterdir())):
            raise ValueError(tr('Usá un perfil local en modo manual con el historial vacío.'))
        validate_roots(g)
        from ubicaciones import journal,location_rows
        original=[(Path(r['path']),r['kind']) for r in location_rows(g)]
        if any(os.path.lexists(p) for p in (restore_marker(Path(g['save'])),journal(roots(g)),journal(original))):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    else:
        if source.resolve().parent!=cache:
            raise ValueError(tr('Historial inválido.'))
        for profile in (g,*profiles):
            protected=[p for p,_ in roots(profile)]+[Path(profile[k]) for k in ('cloud','mirror') if profile.get(k)]
            if any(target.is_relative_to(p.resolve()) for p in protected):
                raise ValueError(tr('Separá las carpetas.'))
    with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(source) as archive:
        if source_pin:source_pin.verify(source,archive,profile=g)
        if len(archive.infolist())<2 or 'index.json' not in archive.namelist():
            raise ValueError(tr('Historial inválido.'))
        index=verified_index(g,archive)
        key=index.get('game_key','')
        if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{64}',key) or key!=g.get('game_key'):
            raise ValueError(tr('La copia pertenece a otro juego. Revisá el destino.'))
        files=index['files']
        stamp=source.name[3:18]
        created=datetime.datetime.strptime(stamp,'%Y%m%d-%H%M%S').replace(tzinfo=datetime.timezone.utc)
        manifest=dict(files=files,game_key=key,layout=layout(g),parent=None,created=created.isoformat())
        data=json.dumps(manifest,sort_keys=True).encode()
        _index_size(len(data))
        name='PG-'+stamp+'-'+digest(data)[:10]+'.zip'
        staged=Path(scratch)/name
        with zipfile.ZipFile(staged,'x') as out:
            out.writestr(zipfile.ZipInfo('index.json'),data)
            for path in sorted(files):
                if any(private_part(part) for part in path.split('/')):
                    raise ValueError(tr('La copia contiene nombres potencialmente privados. Revisá la selección.'))
                guard()
                member=zipfile.ZipInfo('data/'+path)
                member.compress_type=zipfile.ZIP_DEFLATED
                h=hashlib.sha256()
                with archive.open(member.filename) as src,out.open(member,'w',force_zip64=True) as dst:
                    for i,chunk in enumerate(iter(lambda:src.read(1024*1024),b'')):
                        if i and i%8==0:guard()
                        h.update(chunk)
                        dst.write(chunk)
                if h.hexdigest()!=files[path]:
                    raise ValueError(tr('Falló la verificación.'))
        guard()
        if not os.path.lexists(target/name) and shutil.disk_usage(target).free<staged.stat().st_size:
            raise ValueError(tr('No hay espacio suficiente para la copia.'))
        intercambio.copy_missing(Path(scratch),destination,guard)
        return destination/name

def file_identity(path):
    if not os.path.lexists(path):return None
    st=path.stat()
    return st.st_dev,st.st_ino


def import_store(g):
    key=digest(json.dumps([g.get('game_key'),g.get('account'),g['save'],layout(g)]).encode())
    return Path.home()/'.savephoenix-imports'/key


def import_kind(g):
    if manual_data(g) or len(roots(g))!=1:
        raise ValueError(tr('Solo se admite un juego con una ubicación de partida.'))
    if g.get('trial'):raise ValueError(tr('Terminá la prueba primero.'))
    return roots(g)[0][1]


def checked_import_store(g):
    store=import_store(g)
    dest=Path(g['save'])
    if not (dest if import_kind(g)=='folder' else dest.parent).is_dir():
        raise ValueError(tr('Falta la carpeta de partidas. Abrí el juego, guardá una vez, cerralo y revisá la ubicación configurada.'))
    for p in (store.parent,store):
        if os.path.lexists(p):
            check(p)
            if getattr(p.lstat(),'st_file_attributes',0)&1024 or not p.is_dir():
                raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
    return store


def import_choices(g):
    store=checked_import_store(g)
    if not store.exists():return []
    choices=[]
    for p in store.iterdir():
        if not re.fullmatch(r'(USB|PRE)-\d{8}-\d{6}--?[a-f0-9]{64}\.spimport',p.name):continue
        check(p)
        st=p.lstat()
        if getattr(st,'st_file_attributes',0)&1024 or not p.is_file():continue
        kind=tr('Partida importada') if p.name.startswith('USB-') else tr('Copia anterior a restauración')
        stamp=datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
        choices.append((st.st_mtime_ns,p,f'{stamp}   ·   {kind}   ·   {st.st_size/1024:.1f} KiB'))
    return sorted(choices,reverse=True)


def check_save_name(name):
    from ubicaciones import check_private_name
    for part in name.split('/'):check_private_name(part)
    if Path(name).suffix.lower() in {'.exe','.dll','.msi','.com','.bat','.cmd','.ps1','.vbs',
            '.js','.jar','.lnk','.url','.scr','.sys','.hta','.reg','.sh','.py','.rar','.7z'}:
        raise ValueError(tr('Elegí datos de partida sin programas ni archivos comprimidos. Para ZIP de SavePhoenix usá Importar ZIP de SavePhoenix.'))


def check_save_payload(name,stream):
    check_save_name(name)
    header=stream.read(4)
    if header.startswith((b'MZ',b'\x7fELF',b'#!')):
        raise ValueError(tr('Elegí datos de partida sin programas ni archivos comprimidos. Para ZIP de SavePhoenix usá Importar ZIP de SavePhoenix.'))
    if not (name.lower().endswith('.zip') or header in (b'PK\x03\x04',b'PK\x05\x06')):return False
    # Inspect directory metadata only. Never unpack the game's ZIP.
    try:
        with zipfile.ZipFile(stream) as native:
            if (Path(name).name.upper().startswith('PG-')
                    or 'index.json' in native.namelist()):
                raise ValueError(tr('Para respaldos de SavePhoenix usá Importar ZIP de SavePhoenix.'))
            for member in native.infolist():
                key=member.filename.rstrip('/')
                if (not key or any(x in ('','.','..') or x.endswith((' ','.')) for x in key.split('/'))
                        or ':' in key or '\\' in key or member.flag_bits&1
                        or member.external_attr&1024 or (member.external_attr>>16)&0o170000 not in (0,0o100000,0o040000)):
                    raise ValueError(tr('Ruta no válida'))
                check_save_name(key)
                if key.lower().endswith('.zip'):raise ValueError(tr('Ruta no válida'))
    except zipfile.BadZipFile:
        raise ValueError(tr('El ZIP no es una partida reconocible. Elegí la ubicación específica del juego.')) from None
    return True


def isolated_save(g,path,store):
    from ubicaciones import location_label,location_rows
    row=dict(path=str(path),kind=import_kind(g))
    if row['kind']=='file':row['label']=location_label(location_rows(g)[0])
    return dict(save=str(path),locations=[row],cloud=str(store),game_key=g.get('game_key'))


def import_preview(g,source,applying,others,guard):
    from ubicaciones import validate_manual_path,journal
    guard()
    kind=import_kind(g)
    dest=Path(g['save'])
    store=checked_import_store(g)
    validate_manual_path(dest)
    if kind=='file':check_save_name(dest.name)
    if any(os.path.lexists(p) for p in (restore_marker(dest),journal(roots(g)))):
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    protected=validate_roots(g)
    for other in others.values():
        protected.extend(validate_roots(other))
    if not applying:
        validate_manual_path(source,removable=True)
        if not (source.is_dir() if kind=='folder' else source.is_file()):
            raise ValueError(tr('Revisá las ubicaciones y su orden.'))
        protected.append(source.resolve())
    protected.append(store.parent.resolve())
    for i,p in enumerate(protected):
        if any(p.is_relative_to(q) or q.is_relative_to(p) for q in protected[:i]):
            raise ValueError(tr('Separá las carpetas.'))
    native_zip=False
    def inspect(profile):
        nonlocal native_zip
        check_manual_tree(profile)
        for _,path in source_files(roots(profile)):
            with path.open('rb') as stream:native_zip |= check_save_payload(path.name,stream)
        return local_files(profile)
    before=inspect(g)
    checksum=None
    if applying:
        if source.parent!=store or source.suffix!='.spimport':
            raise ValueError(tr('Historial inválido.'))
        check(source)
        if getattr(source.lstat(),'st_file_attributes',0)&1024 or not source.is_file():
            raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
        checksum=hash_file(source)
        if source.stem.split('-')[-1]!=checksum:raise ValueError(tr('Falló la verificación.'))
        with zipfile.ZipFile(source) as archive:
            index=verified_index(g,archive)
            files=index['files']
            if (index.get('game_key')!=g.get('game_key') or index.get('layout')!=layout(g)
                    or kind=='file' and set(files)!={'0/slot'}):
                raise ValueError(tr('Historial inválido.'))
            for key,h in files.items():
                with archive.open('data/'+key) as stream:
                    native_zip |= check_save_payload(dest.name if kind=='file' else key,stream)
                    stream.seek(0)
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=h:
                        raise ValueError(tr('Falló la verificación.'))
    else:
        files=inspect(isolated_save(g,source,store))
        if not files:raise ValueError(tr('No hay partidas para respaldar.'))
    guard()
    return before,files,checksum,file_identity(source),file_identity(dest),file_identity(dest.parent),native_zip


def import_existing(g,source,applying,others,guard,snapshot,transaction=None):
    store=import_store(g)
    before,files,checksum,_,dest_id,parent_id,_=snapshot
    def recheck():
        if import_preview(g,source,applying,others,guard)!=snapshot:
            raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))
    recheck()
    def preserve(path,expected,prefix):
        store.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=store) as tmp:
            # Reuse the verified writer without paths() or recovery on the USB.
            isolated=isolated_save(g,path,tmp)
            items=[(path,import_kind(g))]
            sources=dict(source_files(items))
            if set(sources)!=set(expected):raise ValueError(tr('Falló la verificación.'))
            write_snapshot(isolated,Path(tmp),sources,expected,None,None,guard)
            archive=Path(tmp)/isolated['id']
            recheck()
            target=store/(prefix+archive.stem[2:18]+'-'+hash_file(archive)+'.spimport')
            if os.path.lexists(target):raise FileExistsError()
            archive.rename(target)
            fsync_directory(store)
            return target
    if not applying:return preserve(source,files,'USB')
    previous=preserve(Path(g['save']),before,'PRE') if before else None
    def safe():
        guard()
        from ubicaciones import validate_manual_path
        dest=Path(g['save'])
        validate_manual_path(dest)
        check(source)
        check_manual_tree(g)
        if (file_identity(dest)!=dest_id or file_identity(dest.parent)!=parent_id
                or local_files(g)!=before or hash_file(source)!=checksum
                or previous and hash_file(previous)!=previous.stem.split('-')[-1]):
            raise ValueError(tr('Falló la verificación.'))
        guard()
    # Never assign an isolated archive ID or base to the game's history.
    if transaction:
        def import_guard():
            guard()
            if hash_file(source)!=checksum or (previous and hash_file(previous)!=previous.stem.split('-')[-1]):
                raise ValueError(tr('Falló la verificación.'))
        restore(dict(g,cloud=str(store)),source,require_closed=import_guard,precommit=safe,transaction=transaction)
    else:restore(dict(g,cloud=str(store)),source,require_closed=safe)
    return previous


def restore(g,p,manual=False,require_closed=None,clean=False,*,precommit=None,source_pin=None,transaction=None):
    if require_closed: require_closed()
    if source_pin:source_pin.verify(p,profile=g)
    require_clear(g)
    record=RestoreRecord(g,source_pin,transaction)
    if transaction:
        if roots(g)!=roots(transaction.before):raise PermissionError()
        folder=Path(transaction.before['cloud'])
        if transaction.kind=='trial':folder=folder/'Pruebas'
        elif transaction.kind=='import':folder=import_store(transaction.before)
        if p.parent!=folder:raise PermissionError()
        transaction.source=(physical_path(p),hash_file(p))
        earlier=precommit
        def precommit():
            if earlier:earlier()
            transaction.verify()
        require_closed=require_closed or (lambda:None)
    if precommit:
        # Never recover a newly appeared journal during a reviewed operation.
        s=Path(g['save'])
        validate_roots(g)
    else:
        s,_=paths(g)
    check(p)
    before=local_files(g)
    if clean and before!=g.get('base',{}):
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    if source_pin:source_pin.verify(p,profile=g)
    with zipfile.ZipFile(p) as archive:
        if source_pin:source_pin.verify(p,archive,profile=g)
        files=verified_index(g,archive)['files']
        if transaction:
            st=os.fstat(archive.fp.fileno())
            if (st.st_dev,st.st_ino)!=transaction.source[0][-1]:raise PermissionError()
            transaction.target(p,files,manual,before)
        if layout(g)!=['/']:
            old=restore_set(roots(g),archive,files,before,require_closed,record=record,precommit=precommit)
            if transaction and not transaction.defer:transaction.remove()
            g.update(base=files,id=p.name)
            if manual:g['manual_restore']=True
            else:g.pop('manual_restore',None)
            return old
    stage=Path(tempfile.mkdtemp(prefix='.savephoenix-stage-',dir=s.parent))
    pin=physical_path(stage) if precommit else None
    old=s.with_name(s.name+'.previa-'+uuid.uuid4().hex[:8])
    try:
        if source_pin:source_pin.verify(p,profile=g)
        with zipfile.ZipFile(p) as z:
            if source_pin:source_pin.verify(p,z,profile=g)
            _check_pg_members(z)  # The file may have changed since verification.
            for n,h in files.items():
                if pin and physical_path(stage)!=pin:raise ValueError(tr('Falló la verificación.'))
                dest=stage/n
                if stage not in dest.resolve().parents: raise ValueError(n)
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open('data/'+n) as src,dest.open('xb') as out:
                    shutil.copyfileobj(src,out)
                    out.flush()
                    os.fsync(out.fileno())
        swap=None
        if precommit:
            if physical_path(stage)!=pin:raise ValueError(tr('Falló la verificación.'))
            swap=ReviewedSwap(require_closed,roots(g),[(stage,'folder')],[old])
        if scan(stage)!=files or scan(s)!=before: raise ValueError(tr('Falló la verificación.'))
        if swap:
            precommit()
            swap.check()
        elif require_closed:require_closed()
        record.clear()
        marker=write_restore_marker(s,old,record)
        record.check()
        if swap:swap.check_record=record.check
        try:
            move=swap.move if swap else Path.rename
            move(s,old)
            fsync_directory(s.parent)
            if not swap:record.check()
            move(stage,s)
            fsync_directory(s.parent)
            if swap:swap.check()
            else:record.check()
        except Exception:
            # Once published, leave an unverified destination and journal untouched.
            if transaction or (swap and stage in swap.changed):raise
            if swap:swap.check(rollback=True)
            recover_interrupted_restore(s,record.check)
            raise
        record.finish(swap)
        if transaction and not transaction.defer:transaction.remove()
        g.update(base=files,id=p.name)
        if manual:
            g['manual_restore']=True
        else:
            g.pop('manual_restore',None)
        return old
    finally:
        if pin:cleanup_stage(stage,pin)
        elif stage.exists(): shutil.rmtree(stage)

def begin_trial(g):
    if g.get('trial'): raise ValueError(tr('Ya hay una prueba activa.'))
    folder=paths(g)[1]/'Pruebas'
    folder.mkdir(exist_ok=True)
    check(folder)
    copy={k:g[k] for k in ('save','locations','device') if k in g}
    copy['cloud']=str(folder)
    backup(copy)
    g['trial']=copy['id']

def rollback(g,require_closed=None,*,transaction=None):
    folder=paths(g)[1]/'Pruebas'
    check(folder)
    p=next((p for p in folder.glob('PG-*.zip') if p.name==g['trial']),None)
    if not p: raise ValueError(tr('Falta la copia de prueba.'))
    old=restore(g.copy(),p,require_closed=require_closed,transaction=transaction)
    del g['trial']
    return old

def verify_game_closed(g):
    """A configured executable must be verifiable, including in worker callbacks."""
    import vigilancia
    exe=g.get('exe')
    if not exe or not Path(exe).is_file() or vigilancia.snapshot([exe]).get(exe) is not False:
        raise ValueError(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))


def prepare_to_play(g,connection,sync,confirm_offline,require_closed=None,*,admit=None):
    """Return local/online mode, or None if the user declines offline play."""
    s,_=paths(g)
    if not g.get('auto') or g.get('trial') or g.get('manual_restore'):
        return 'normal'
    available=True
    if 'account' in g and connection is None:
        available=False
    elif not g.get('exe') or require_closed is None:
        raise ValueError(tr('Pendiente de configurar'))
    elif 'account' in g:
        from requests.exceptions import ConnectionError,Timeout
        try: sync()
        except (ConnectionError,Timeout): available=False
    else:
        sync()
    if available:
        p=candidate(g)
        if p:restore(g,p,require_closed=require_closed,clean=True,transaction=admit() if admit else None)
        return 'normal'
    if not local_files(g):
        raise ValueError(tr('No hay una partida local y Google Drive no está disponible.'))
    return 'offline' if confirm_offline() else None

class IncompleteLink(ValueError):
    """A verified metadata repair is available, never a restore candidate."""


def library_pending(g):
    require_clear(g)
    if g.get('trial'):raise ValueError(tr('Terminá la prueba primero.'))
    if g.get('pending_backup'):raise ValueError(tr('Primero respaldá el progreso pendiente.'))
    if g.get('folder_pending'):raise ValueError(tr('Carpeta de Drive pendiente. Se conserva el historial local.'))
    if g.get('pending_upload'):raise ValueError(tr('Subida pendiente. Revisá las copias locales antes de sincronizar.'))


def library_link(games,item,session,guard):
    import drive_folders,nube
    guard()
    key=item['game_id']
    account=item['account']
    if not drive_folders.GAME.fullmatch(key) or not account or not item.get('drive_folder') or not item.get('drive_root'):
        raise ValueError(tr('Historial inválido.'))
    if not session or session[1]['permissionId']!=account:
        raise ValueError(tr('Cuenta distinta. Conectá la cuenta original.'))
    related=[(name,g) for name,g in games.items()
             if key in (g.get('game_key'),g.get('key'),g.get('game_id'))
             or g.get('drive_folder')==item['drive_folder']]
    if not related:return None
    matches=[(name,g) for name,g in related if g.get('account')==account]
    if not matches:raise ValueError(tr('Cuenta distinta. Conectá la cuenta original.'))
    if len(matches)!=1:
        raise ValueError(tr('Hay varios perfiles posibles. Revisá sus identificadores antes de continuar.'))
    name,g=matches[0]
    if g.get('drive_root')!=item['drive_root']:
        raise ValueError(tr('Destino distinto. Revisá la carpeta original en Configuración.'))
    if (manual_data(g) or g.get('game_key')!=key or g.get('key')!=key
            or g.get('game_id',key)!=key):
        raise ValueError(tr('El ID del juego no coincide. Revisá el perfil original.'))
    if g.get('drive_folder',item['drive_folder'])!=item['drive_folder']:
        raise ValueError(tr('Otra carpeta de juego. Verificá el destino original sin mover las copias.'))
    missing={field:item[field] for field in ('drive_folder','game_id') if field not in g}
    if missing:
        library_pending(g)
        # Read-only discovery rejects duplicate scopes and verifies all remote ZIP metadata.
        # Discovery must not synchronize the profile.
        remote=drive_folders.library_versions(session,item,guard)
        if not remote:raise ValueError(tr('Historial inválido.'))
        if 'id' in g:
            version=g['id']
            if version not in remote:raise ValueError(tr('La versión local falta en Drive. Revisá el historial antes de subir copias.'))
            archive=Path(g['cloud'])/version
            check(archive.parent)
            check(archive)
            index=info(archive)
            if not isinstance(index,dict) or index.get('game_key')!=key or nube._checksum(archive)!=remote[version]:
                raise ValueError(tr('Falló la verificación.'))
        guard()
    return name,g,missing


def library_inventory(games,item,session,guard):
    import drive_folders,nube
    from ubicaciones import journal,location_rows
    match=library_link(games,item,session,guard)
    if not match:return None
    name,g,missing=match
    if missing:raise IncompleteLink(name)
    key=item['game_id']
    if g.get('mode')=='off':raise ValueError(tr('Perfil desactivado. Editalo para continuar.'))
    library_pending(g)
    exe=g.get('exe')
    if not exe or not Path(exe).is_file():
        raise ValueError(tr('En Configurar juego, elegí el .exe para verificar el cierre.'))
    verify_game_closed(g)
    if (not g.get('save') or not g.get('cloud') or not location_rows(g)
            or not Path(g['cloud']).is_dir()
            or any(not (p if kind=='folder' else p.parent).is_dir() for p,kind in roots(g))):
        raise ValueError(tr('En Configurar juego, revisá las rutas de partidas e historial.'))
    original=[(Path(r['path']),r['kind']) for r in location_rows(g)]
    if any(os.path.lexists(p) for p in (restore_marker(Path(g['save'])),journal(roots(g)),journal(original))):
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    validate_roots(g)
    check_overlap(name,g,{n:v for n,v in games.items() if n!=name})
    try:remote=drive_folders.library_versions(session,item,guard)
    except OSError as exc:
        if nube.login_failure(exc)=='authorization':raise
        raise ConnectionError() from exc
    copies=listed_archives(Path(g['cloud']))
    local={p.name for p in copies}
    if set(remote)-local:
        raise ValueError(tr('Faltan descargas. Sincronizar y actualizar historial también puede subir ZIP locales.'))
    if local-set(remote) or (g.get('id') and g['id'] not in local):
        raise ValueError(tr('La versión local falta en Drive. Revisá el historial antes de subir copias.'))
    for p in copies:
        guard()
        index=info(p)
        if not isinstance(index,dict) or index.get('game_key')!=key or nube._checksum(p)!=remote[p.name]:
            raise ValueError(tr('Falló la verificación.'))
    if not remote:raise ValueError(tr('Historial inválido.'))
    heads,nodes=archive_graph(copies)
    if len(heads)!=1:
        raise ValueError(tr('Hay versiones en conflicto. Revisá el historial y elegí cuál seguir.'))
    return name,g,remote,heads,nodes


def verified_library_version(g,p,guard):
    with zipfile.ZipFile(p) as archive:
        index=verified_index(g,archive)
        if index.get('game_key')!=g['game_key'] or index.get('layout')!=layout(g):
            raise ValueError(tr('Revisá las ubicaciones y su orden.'))
        for path,expected in index['files'].items():
            guard()
            with archive.open('data/'+path) as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:
                    raise ValueError(tr('Falló la verificación.'))
    return index


def library_candidate(games,item,session,guard,*,manual=None):
    inventory=library_inventory(games,item,session,guard)
    if not inventory:return None
    name,g,remote,heads,nodes=inventory
    if manual is not None and g.get('id') in remote:
        # Explicit recovery and clean forward progress share the same verified inventory.
        path=Path(g['cloud'])/heads[0]
        index=verified_library_version(g,path,guard)
        local=local_files(g)
        new=(not g.get('manual_restore') and heads[0]!=g['id']
             and local==g.get('base',{}) and index['files']!=local)
        result=(name,path.name,hash_file(path)) if new else tr('Ya está en el historial')
        manual[name]=(heads+sorted(set(remote)-set(heads),reverse=True),remote)
        return result
    if g.get('manual_restore'):
        raise ValueError(tr('Restauración manual activa: al jugar se conserva tu elección.'))
    p=next_archive(g,heads,nodes,preview_only=True)
    if not p and local_files(g)!=g.get('base',{}):
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    current=tr('Sin versión nueva elegible. La copia ya está en el historial.')
    if not p:raise ValueError(current)
    index=verified_library_version(g,p,guard)
    if index['files']==g.get('base'):raise ValueError(current)
    if manual is not None:
        if g.get('id') or g.get('base') or local_files(g):
            raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
        manual[name]=(heads,remote)
    return name,p.name,hash_file(p)


class LibraryReview(NamedTuple):
    inventory: dict
    checksum: str
    targets: dict
    before: dict
    summary: str


def review_library_version(games,item,session,guard,name,version):
    inventory=library_inventory(games,item,session,guard)
    if not inventory or inventory[0]!=name:
        raise ValueError(tr('Historial inválido.'))
    _,g,remote,heads,_=inventory
    receiving=not g.get('id')
    if version not in remote or (receiving and (heads!=[version] or g.get('base') or g.get('manual_restore'))) or (
            not receiving and g['id'] not in remote):
        raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
    path=Path(g['cloud'])/version
    targets={p:physical_path(p) for p in [path,Path(g['exe']),*(p for p,_ in roots(g))]}
    targets.update((p,physical_path(p)) for _,p in source_files(roots(g)))
    index=verified_library_version(g,path,guard)
    before=local_files(g)
    if receiving and before:
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    return LibraryReview(remote,hash_file(path),targets,before,preview_changes(g,index,before))


def restore_library_version(games,item,session,guard,name,version,review,transaction=None):
    # Operate on a detached profile. Only publish its new base after a successful swap.
    g=games[name].copy()
    path=Path(g['cloud'])/version
    before=review.before
    def recheck():
        guard()
        if review_library_version(games,item,session,guard,name,version)!=review:
            raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))
    recheck()
    prior=prior_zip=None
    if before:
        # A separate verified ZIP, outside the top-level PG graph and sync glob.
        prior=Path(tempfile.mkdtemp(prefix='Previa-',dir=path.parent))
        sources=dict(source_files(roots(g)))
        if set(sources)!=set(before):raise ValueError(tr('Falló la verificación.'))
        prior_dir=physical_path(prior)
        copy=g.copy()
        write_snapshot(copy,prior,sources,before,None,None,guard)
        if physical_path(prior)!=prior_dir:raise ValueError(tr('Falló la verificación.'))
        prior_zip=prior/copy['id']
        prior_pin=physical_path(prior_zip)
        prior_hash=hash_file(prior_zip)
        recheck()
    def commit_guard():
        guard()
        for fixed in (path,Path(g['exe'])):
            if physical_path(fixed)!=review.targets[fixed]:
                raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))
        if hash_file(path)!=review.checksum or (prior_zip and (
                physical_path(prior_zip)!=prior_pin or hash_file(prior_zip)!=prior_hash)):
            raise ValueError(tr('Falló la verificación.'))
        verify_game_closed(g)
    def precommit():
        # Last remote read. After journal publication only local guards run.
        recheck()
        commit_guard()
        if prior_zip and verified_library_version(g,prior_zip,guard)['files']!=before:
            raise ValueError(tr('Falló la verificación.'))
        from ubicaciones import journal,location_rows
        original=[(Path(r['path']),r['kind']) for r in location_rows(g)]
        for marker in (restore_marker(Path(g['save'])),journal(roots(g)),journal(original)):
            if physical_path(marker)[-1] is not None:
                raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    g['base']=before
    old=restore(g,path,manual=not transaction or transaction.kind=='history',
                require_closed=commit_guard,clean=True,precommit=precommit,transaction=transaction)
    return g,prior or old


def monitor_supported():
    return sys.platform=='win32'

def main():
    from tkinter import messagebox as msg
    from perfil_db import default_path
    from diagnostico import RunMarker

    cfg=Path.home()/'.partidas-pg.json'
    with cfg.with_suffix('.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            msg.showwarning('SavePhoenix',tr('Ya hay una ventana de SavePhoenix abierta.'))
            return
        marker=RunMarker(default_path().parent)
        normal=False
        try:
            _window(cfg,marker)
            normal=True
        finally:
            marker.close(normal)


def _finish_local_version(db,name,gate,image,guard,approved):
    """One consent covers only these exact archive pairs and this operation."""
    from time import monotonic
    from recovery_protocol import archive, closure, retirement, classifier as c
    from recovery_protocol.classifier import require
    opened='archive-open' in gate.reasons
    plan=(archive.plan if opened else retirement.plan)(db,name)
    guard()
    if approved is None:return plan,image
    reviewed,exe=approved
    require(image==exe and 0<=monotonic()-reviewed.issued<=120)
    if not opened:
        require((plan.operation,plan.objects,plan.evidence)==
                (reviewed.operation,reviewed.objects,reviewed.evidence))
        require(retirement.begin(db,name,reviewed,guard=guard,
                                 confirm=lambda view:view==reviewed)==reviewed.operation)
        plan=archive.plan(db,name)
        require(plan.objects==tuple((src,dst,'origin' if present else 'absent')
                                    for src,dst,present in reviewed.objects))
    else:require(plan==reviewed)
    require(plan.operation==reviewed.operation)
    games,owner,_,_=c.read(db,name)
    with archive._reader(db) as conn:
        receipt=conn.execute('SELECT evidence,seal FROM retirement_v2 WHERE operation=?',(plan.operation,)).fetchone()
    require(receipt and c.digest([owner,games,receipt])==plan.context)
    require(opened or receipt[0]==reviewed.evidence)
    archived=archive.archive(db,name,plan,guard=guard,confirm=lambda view:view==plan)
    require(archived.operation==plan.operation and archived.context==plan.context)
    require(0<=monotonic()-reviewed.issued<=120)
    result=closure.close(db,name,archived,guard=guard,confirm=lambda view:view==archived)
    require(result==reviewed.operation)
    return result,receipt[0]


def _apply_local_version(db,request,pin,inventory,gate,approved):
    """One worker pass per review or application. Consent happens between passes."""
    from recovery_protocol import prepared, continuation, operations as op, session
    from recovery_protocol.classifier import require, encode
    from recovery_protocol.dispatch import _image
    name,identity,owner,generation,raw,original_pin=request
    profile=json.loads(raw)
    image=_image(profile['exe'])
    key=op.c.digest(op.b.PREFIX+op.c.digest([db.device,name]))[:32]
    with op.coordination.exclusive(db,key) as lock, op.b._interlock(db) as shared:
        target=None
        def guard():
            lock()
            shared()
            pin.verify(profile=profile)
            require(set(history(profile))==set(inventory) and
                    all(_same_archive(st,p.stat()) for p,st in inventory.items()))
            if 'committed' in gate.reasons:require(session._pin(profile)==original_pin)
            verify_game_closed(profile)
            require(_image(profile['exe'])==image and
                    (db.device,op.c.physical_path(Path(db.path).absolute()))==identity)
            with op.archive._reader(db) as reader:
                games,current=session._read(db,reader)
                _,binding=db._restore_context(reader,name)
                intent,excluded,_=op._intent(db,reader,games,binding)
            require(not intent and not excluded and encode(current)==owner)
            if encode(games[name])!=raw:
                require(target is not None and encode(games[name])==encode(target))
                require(op.c.read(db,name)[2][0][2:4]==(plan.operation,'committed'))
            return True

        guard()
        require(op.inspect(db,name)==gate and session._pin(profile)==original_pin)
        if 'committed' in gate.reasons:
            require(pin.path.name==profile['id'])
            return _finish_local_version(db,name,gate,image,guard,approved)
        plan=prepared.plan(db,name)
        require(plan.version==pin.path.name)
        guard()
        pins=tuple(op.r._stamp(p) for slot in plan.slots for p in slot[:3])
        if approved is None:return plan,image,pins
        require((plan,image,pins)==approved)
        approved=approved[0]
        _,files=op.c.source(profile,plan.version)
        target=dict(profile,id=plan.version,base=files,manual_restore=True)
        result=continuation.resume(db,name,approved,guard=guard,confirm=lambda view:view==approved)
        require(result==plan.operation)
        snapshot=op.c.read(db,name)
        require(snapshot[2][0][2:4]==(result,'committed') and encode(snapshot[0][name])==encode(target))
        return target,snapshot[2],session._pin(target)


def _prepare_local_version(db,request,pin,inventory,gate,approved):
    """Run review and preparation separately. Never hold a lease across consent."""
    from recovery_protocol import staging, operations as op, session
    from recovery_protocol.classifier import require, encode
    from recovery_protocol.dispatch import _image
    name=request.name
    profile=request.expected()[0][name]
    image=_image(profile['exe'])
    key=op.c.digest(op.b.PREFIX+op.c.digest([db.device,name]))[:32]
    # Same order as operations.admit. Its read lease cannot span our own
    # STAGING -> PREPARED transition because that changes the pending index.
    with op.coordination.exclusive(db,key) as lock, op.b._interlock(db) as shared:
        def guard():
            lock()
            shared()
            pin.verify(profile=profile)
            require(set(history(profile))==set(inventory) and
                    all(_same_archive(st,p.stat()) for p,st in inventory.items()))
            verify_game_closed(profile)
            require(_image(profile['exe'])==image)
            require((db.device,op.c.physical_path(Path(db.path).absolute()))==request.ticket.identity)
            with op.archive._reader(db) as reader:
                games,owner=session._read(db,reader)
            require(encode(owner)==encode(request.ticket.owner) and encode(games[name])==request.row_json)
            return True

        def check():
            guard()
            require(op.inspect(db,name)==gate and not gate.excluded and gate.allows('restore'))

        check()
        if approved is None:
            review=staging.review(db,name,pin.path.name)
            require(type(review) is staging.Review and review.name==name
                    and review.version==pin.path.name and review.items==tuple(roots(profile)))
            check()
            return review
        require(approved.name==name and approved.version==pin.path.name)
        result=staging.stage(db,approved,guard=guard,confirm=lambda view:view==approved)
        guard()
        require(result.operation==approved.operation and result.version==approved.version
                and result.notice=='temporary' and op.inspect(db,name).reasons=={'prepared'})
        return result


def _usb_drives(api=None):
    from recovery_protocol.portable import usb_volume
    import ctypes
    if api is None:
        if os.name!='nt':raise OSError()
        api=ctypes.WinDLL("kernel32")
    mask=api.GetLogicalDrives()
    if not mask:raise OSError()
    drives=[]
    failed=False
    for n in range(26):
        if not mask & (1<<n):continue
        path=chr(65+n)+':\\'
        root=Path(path)
        try:
            if not usb_volume(path,api):continue
            pin=physical_path(root)
            if not pin[-1] or not root.is_dir():raise OSError()
            label=ctypes.create_unicode_buffer(261)
            title=label.value if api.GetVolumeInformationW(path,label,len(label),None,None,None,None,0) else ''
            try:free=shutil.disk_usage(root).free
            except OSError:free=None
            if physical_path(root)!=pin:raise OSError()
            drives.append((root,pin,title,free))
        except (OSError,ValueError):failed=True
    return drives,failed


def _history_folder(root):
    import tkinter as tk
    from tkinter import ttk,filedialog as fd,messagebox as msg
    from recovery_protocol import portable
    try:drives,failed=_usb_drives()
    except OSError:drives,failed=[],True
    win=tk.Toplevel(root)
    win.title(tr('Copiar historial'))
    win.transient(root)
    panel=ttk.Frame(win,padding=16)
    panel.pack(fill='both',expand=True)
    selected=[]
    def choose(item,direct=False):
        selected.append((item,direct))
        win.destroy()
    if failed or not drives:
        key='No se pudieron detectar todas las unidades USB.' if failed else 'No se detectaron unidades USB extraíbles.'
        ttk.Label(panel,text=tr(key)).pack(anchor='w',pady=5)
    if drives:
        labels=[]
        for drive,_,title,free in drives:
            space='' if free is None else ' · '+tr('{n} GiB libres').format(n=f'{free/2**30:.2f}')
            labels.append(f'{drive} {title}'+space)
        box=ttk.Combobox(panel,state='readonly',values=labels,width=48)
        box.current(0)
        box.pack(fill='x',pady=5)
        ttk.Button(panel,text=tr('Usar esta unidad'),command=lambda:choose(drives[box.current()],True)).pack(fill='x',pady=4)
        ttk.Button(panel,text=tr('Elegir carpeta en la unidad'),command=lambda:choose(drives[box.current()])).pack(fill='x')
    ttk.Button(panel,text=tr('Explorar otra carpeta'),command=lambda:choose(None)).pack(fill='x',pady=6)
    ttk.Button(panel,text=tr('Cancelar'),command=win.destroy).pack(anchor='e')
    win.bind('<Escape>',lambda e:win.destroy())
    win.grab_set()
    root.wait_window(win)
    if not selected:return None
    usb,direct=selected[0]
    def check_drive():
        if usb and physical_path(usb[0])!=usb[1]:raise ValueError()
    check_drive()
    path=usb[0] if direct else fd.askdirectory(parent=root,title=tr('Elegí una subcarpeta o creá una nueva'),
                         **({'initialdir':str(usb[0])} if usb else {}))
    if not path:return None
    folder=Path(path)
    if usb and folder!=usb[0] and usb[0] not in folder.parents:raise ValueError()
    pin=portable.destination(folder)
    check_drive()
    if msg.askyesno(tr('Copiar historial'),tr('¿Copiar el historial a esta carpeta?')+'\n'+str(folder/'SavePhoenix'),
                    parent=root,default='no') is not True:return None
    check_drive()
    if portable.destination(folder)!=pin:raise ValueError()
    return folder,pin


def _window(cfg,marker,*,connection=None):
    import sqlite3
    import tkinter as tk
    from tkinter import ttk,filedialog as fd,messagebox as msg,simpledialog
    import arcade, diagnostico, drive_folders, intercambio, nube, report_ui, vigilancia
    from perfil_db import ProfileDB
    root=tk.Tk()
    import metricas
    app_version=metricas.VERSION
    metrics=metricas.Session()

    def measured(operation, action):
        # Only explicit UI actions. Workers complete on the UI thread.
        def invoke():
            try:record=metrics.start(operation)
            except Exception:record=metricas.noop
            def done(result):
                try:record(result)
                except Exception:pass
            try:
                result=action(done)
            except Exception:
                done('error')
                raise
            if result!='pending':done(result or 'error')
            return result
        return invoke

    root.title('SavePhoenix  •  '+app_version)
    db=ProfileDB(legacy_path=cfg,metadata_only=True)
    import first_use
    ask,guide=first_use.pending(db)
    if ask:
        arcade.theme(root)
        if not first_use.terms(root,db):
            db.close()
            root.destroy()
            return
    db.open_profiles()
    from copy import deepcopy
    from recovery_protocol.session import Session
    from concurrent.futures import ThreadPoolExecutor
    from recovery_protocol.dispatch import Dispatcher
    from recovery_protocol.classifier import encode as canonical_row
    from recovery_protocol import registry, retirement, archive as recovery_archive
    # Provision the V2 journal once at profile initialization, never on preview.
    from recovery_protocol import pending as recovery_index
    initial_index=recovery_index.inspect(db)
    if initial_index.schema=='absent':registry.install_schema(db)
    staged_names={n for n,reasons in initial_index.reasons.items() if reasons & {'staging','prepared'}}
    # A display hint only. No path from the record is ever opened.
    applicable={}
    for n in staged_names:
        try:
            evidence=registry.c.read(db,n)[2]
            if len(evidence)==1 and evidence[0][3]=='prepared':
                applicable[n]=json.loads(evidence[0][4])['version']
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):pass
    committed_names={n for n,reasons in initial_index.reasons.items() if 'committed' in reasons}
    if not initial_index.review:
        with recovery_archive._reader(db) as conn:installed=registry.receipt_schema(conn)
        if not installed:retirement.install_schema(db)
    staged_names.update(committed_names)
    stage_pin=None
    dispatcher=Dispatcher()
    local_request=None
    edit_session=Session(db)
    edit_session.conflicts.update(staged_names)
    games=deepcopy(edit_session.before)
    for n in committed_names:
        if n in games:applicable[n]=games[n].get('id')
    # A legacy fallback derived from a display name is not proof of a Drive link.
    inferred_keys={n for n,g in games.items() if g.get('drive_root') and 'game_key' not in g}
    # Experimental fence: migrate each legacy writer to targeted CAS before
    # admitting its effects. Never persist the display projection as a batch.
    legacy_writes_enabled=False
    def legacy_paused():
        status.config(text={
            'es':'Acción pausada para proteger los perfiles. Usá el respaldo local manual.',
            'en':'Action paused to protect profiles. Use manual local backup.',
            'pt':'Ação pausada para proteger os perfis. Use o backup local manual.',
            'fr':'Action suspendue pour protéger les profils. Utilisez la sauvegarde locale manuelle.',
            'de':'Aktion zum Profilschutz pausiert. Bitte lokal manuell sichern.',
            'zh-CN':'为保护配置，此操作已暂停。请手动进行本地备份。',
            'ja':'プロファイル保護のため停止中です。手動でローカルにバックアップしてください。',
        }[idiomas.current])
    def save_settings():
        raise PermissionError('legacy profile persistence disabled')
    alias=next((g['device'] for g in games.values() if g.get('device')),'PC-'+uuid.uuid4().hex[:5].upper())
    for n,g in games.items():
        # Keep keyed rows exact. A missing display alias is valid after migration.
        if "game_key" not in g:g.setdefault("device",alias)
        g.setdefault('game_key',digest(n.strip().casefold().encode()))
    edit_session.model=deepcopy(games)  # Include display defaults, keep durable before unchanged.
    ui=arcade.shell(root)
    frame=ui.log
    fixed=[]
    def label(t,size=11,bar=None):
        w=ttk.Label(bar or frame,text=tr(t),font=('Segoe UI',-14 if size==11 else -size,'bold' if size!=11 else 'normal'),wraplength=530)
        if t: fixed.append((w,t))
        w.pack(anchor='w',pady=3)
        return w
    language=ttk.Combobox(ui.top,state='readonly',values=list(idiomas.names.values()),width=17,font=arcade.FONT)
    language.current(list(idiomas.names).index(idiomas.current))
    language.pack(side='right')
    label('Mis partidas',19,ui.side).config(foreground=arcade.TEXT)
    pick=arcade.GameLibrary(ui.side,games)
    pick.pending_restore=recovery_pending
    title=label('',24,ui.banner)
    title.config(text='SavePhoenix')
    title.config(foreground=arcade.AQUA)

    ready={}
    notices={}
    library_swap=False
    deferred_refresh=False
    auto=tk.BooleanVar()
    on_exit=tk.BooleanVar(value=True)
    observe=tk.BooleanVar()
    rows=[]
    row_labels=[]
    active=False
    supported=monitor_supported()
    watcher=None
    monitor_states={}
    quiet_since={}
    observed_proofs={}  # Only this session, between two explicit dispatches.
    retry_backup={}
    monitor_failed=False
    failed_backups=set()
    retry_upload={}
    retry_external={}
    monitor_timer=None
    upload_job=None
    zip_job=False
    upload_outcomes=queue.SimpleQueue()
    last_monitor_note=None
    if supported:
        watcher=vigilancia.Watcher(quiet_seconds=7)
    def game():
        if pick.get() not in games: raise ValueError(tr('Agregá un juego primero.'))
        require_clear(games[pick.get()])
        return games[pick.get()]
    def observed():
        return [g['exe'] for g in games.values() if g.get('exe')]
    def guard_processes(executables):
        if not supported or not executables:return
        states=vigilancia.snapshot(executables)
        if any(states.get(exe) is not False for exe in executables):
            raise ValueError(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
    def guard_idle():
        if active:
            raise ValueError(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
        guard_processes(observed())
    def enabled(g):
        if g.get('mode')=='off':
            raise ValueError(tr('Perfil desactivado. Editalo para continuar.'))
        guard_idle()
    shown_game=None
    shown_lock=None
    def history_lock(g,states=None):
        exes=observed()
        if states is None:
            try:states=vigilancia.snapshot(exes) if supported and exes else {}
            except Exception:states={}
        unsafe=active or (supported and any(states.get(exe) is not False for exe in exes))
        return recovery_pending(g),unsafe,upload_job is not None or zip_job
    # Tk owns the generation and a single pending request. A slow reader
    # finishes its own snapshot; superseded requests never start a thread.
    inventory_timer=None
    inventory_request=None
    inventory_result=None
    inventory_context=None
    inventory_files={}
    retained=None
    closed=False
    def inventory_key():
        name=pick.get()
        g=games.get(name,{})
        owner=connection[1]['permissionId'] if connection else None
        return (name,id(g),id(connection),owner,db.last_account(),
                _history_profile(g))
    def start_inventory():
        nonlocal inventory_result,inventory_timer
        request=inventory_request
        out=queue.SimpleQueue()
        inventory_result=(request,out)
        try:
            threading.Thread(target=_inventory_worker,args=(request[1],out,request[2]),
                             daemon=True,name='SavePhoenix-History').start()
        except RuntimeError:out.put((None,{}))
        inventory_timer=root.after(15,poll_inventory)
    def poll_inventory():
        nonlocal inventory_result,inventory_timer
        inventory_timer=None
        if closed:return
        request,out=inventory_result
        if out.empty() or zip_job or edit_session.waiting or pick.cget('state')=='disabled':
            inventory_timer=root.after(40,poll_inventory)
            return
        inventory_result=None
        if inventory_request is None:return
        if request is not inventory_request:
            start_inventory()
        else:
            try:
                if request[0]!=inventory_key():refresh()
                else:
                    result=out.get_nowait()
                    if len(result)==3:
                        from recovery_protocol import operations
                        heads,entries,view=result
                        try:
                            ticket=request[2][1]
                            if (ticket!=edit_session.backup_request(pick.get()) or ticket.row_json!=canonical_row(game())
                                    or operations.inspect(db,pick.get())!=view or set(history(game()))!=set(entries)
                                    or any(not _same_archive(st,p.stat()) for p,(_,st) in entries.items())):
                                result=(None,{})
                        except (ValueError,KeyError,OSError,sqlite3.Error):result=(None,{})
                    refresh(prepared=result)
            except sqlite3.Error:
                inventory_files.clear()
                versions.loading=False
                restore_btn.config(state='disabled')
                export_zip.config(state='disabled')
                summary.config(text=tr('Historial incompleto o dañado · revisá las copias'))
                retry_read.pack(side='left',fill='x',expand=True,pady=3,padx=2)
    row_epoch=threading.Event()
    selected_path=None
    branch_names=set()
    def invalidate_row():
        nonlocal row_epoch
        row_epoch.set()
        row_epoch=threading.Event()
    def checked_row(g,path,context):
        previous=inventory_files.get(path)
        if (inventory_request is not None or g is not games.get(pick.get()) or
                context is not inventory_context or context!=inventory_key() or previous is None):
            raise StaleHistory(tr('Llegaron nuevas versiones. Volvé a elegir.'))
        require_clear(g)
        pin=HistoryPin(path,previous,row_epoch,db,context[4],context[5])
        pin.verify()
        return pin
    def stop_inventory(event):
        nonlocal closed,inventory_request
        if event.widget is not root:return
        closed=True
        invalidate_row()
        inventory_request=None
        for timer in (inventory_timer,monitor_timer):
            if timer is not None:root.after_cancel(timer)
    root.bind('<Destroy>',stop_inventory,add='+')
    def refresh(*args,prepared=None,lock=None):
        nonlocal deferred_refresh,shown_game,shown_lock,inventory_request,inventory_context,retained
        if closed:return
        if pick.get():
            if not ui.book.winfo_manager() and not present_game():return
            g=games[pick.get()]
            selection=versions.curselection() if shown_game is g else ()
            if shown_game is not g or rows:
                retained=rows[selection[0]] if selection and selection[0]<len(rows) else None
            selected=retained
            invalidate_row()
            branch_names.clear()
            retry_read.pack_forget()
            inventory_files.clear()
            inventory_context=None
            inventory_request=None
            shown_lock=lock or history_lock(g)
            pending,unsafe,transfer=shown_lock
            blocked=unsafe or transfer
            manual=manual_data(g)
            if (pending or unsafe or (manual and ui.book.select()==str(ui.settings)) or
                    (shown_game is not g and not transfer)):ui.book.select(ui.log)
            ui.book.tab(ui.transfers,state='disabled' if pending or unsafe else 'normal')
            shown_game=g
            if intercambio.connected(g) and not manual:
                if not sync_btn.winfo_manager():sync_btn.pack(side='left',fill='x',expand=True,pady=3,padx=2)
            else:sync_btn.pack_forget()
            if manual:raw_bar.pack_forget()
            elif not raw_bar.winfo_manager():raw_bar.pack(fill='x')
            ui.book.tab(ui.settings,state='disabled' if manual or pending or blocked else 'normal')
            for w in game_only:
                disabled=manual or pending or blocked or isinstance(w,ttk.Checkbutton)
                w.config(state='disabled' if disabled else 'normal')
            for w in local_actions:
                if blocked or pending or str(w.cget('state'))=='disabled':
                    w.config(state='disabled' if pending or blocked else 'normal')
            from recovery_protocol import operations
            interrupted=operations.inspect(db,pick.get()).operation if not pending and not manual else None
            backup_btn.config(text=tr('Revisar respaldo' if interrupted else 'Respaldar ahora'))
            if pick.get() in staged_names:backup_btn.config(state='disabled')
            resume_btn.config(state='disabled' if blocked else 'normal')
            resolve_btn.pack_forget()
            if pending:
                resume_btn.pack(side='left',fill='x',expand=True,pady=3,padx=2)
            else:resume_btn.pack_forget()
            heading=(category_label(g['category'])+' · ' if manual else '')+pick.get()
            title.config(text=heading,wraplength=630,font=('Segoe UI',-16 if len(heading)>32 else -24,'bold'))
            close_drive.config(text=tr('Drive al cerrar')+' · '+tr('Desactivar…' if 'drive_on_close' in g else 'Activar…'))
            auto.set(g.get('auto',False))
            trial_button.config(text=tr('Terminar prueba · volver o conservar') if g.get('trial') else tr('Crear respaldo e iniciar modo de prueba'))
            on_exit.set(g.get('on_exit',True))
            observe.set(g.get('observe',False))
            show_monitor()
            launch.config(text=tr('Jugar en modo de prueba') if g.get('trial') else (tr('Jugar y respaldar al salir') if on_exit.get() else tr('Jugar sin respaldo al salir')))
            versions.delete(0,'end')
            rows.clear()
            row_labels.clear()
            resolve_btn.config(state='disabled')
            apply_btn.pack_forget()
            ready.pop(pick.get(),None)
            deferred_refresh=blocked
            versions.loading=prepared is None
            if versions.loading:
                from copy import deepcopy
                restore_btn.config(state='disabled')
                export_zip.config(state='disabled')
                transfer_selection()
                summary.config(text=tr('Restauración interrumpida · recuperación pendiente') if pending
                               else tr('Leyendo historial local…'))
                branch=None
                if ('local_branch' in g and not manual and not pending and not blocked
                        and not g.get('pending_backup') and not g.get('pending_upload')
                        and pick.get() not in staged_names):
                    try:
                        ticket=edit_session.backup_request(pick.get())
                        if ticket.row_json==canonical_row(g):branch=(db,ticket)
                    except (ValueError,KeyError,OSError,sqlite3.Error):pass
                inventory_request=(inventory_key(),deepcopy({k:v for k,v in g.items() if k!='base'}),branch)
                if inventory_result is None:start_inventory()
                return
            inventory_context=inventory_key()
            verified_branch=isinstance(prepared,tuple) and len(prepared)==3
            heads,entries=(None,{}) if isinstance(prepared,Exception) else prepared[:2]
            inventory_files.update((p,stat) for p,(_,stat) in entries.items())
            retained=None
            copies=list(entries)
            def metadata(p):return entries[p][0]
            def file_stat(p):return entries[p][1]
            if pending:
                summary.config(text=tr('Restauración interrumpida · recuperación pendiente'))
            elif verified_branch:
                summary.config(text=tr('Base activa · otras copias conservadas'))
            elif heads is None:
                diagnostico.record('error_lectura')
                retry_read.pack(side='left',fill='x',expand=True,pady=3,padx=2)
                summary.config(text=tr('Historial incompleto o dañado · revisá las copias'))
            else:
                if len(heads)>1:diagnostico.record('conflicto')
                summary.config(text=tr('Conflicto · elegí una rama') if len(heads)>1 else tr('Historial local · se verifica al restaurar'))
                if not entries:summary.config(text=tr('Todavía no hay copias locales.'))
                if (not deferred_refresh and not manual and len(heads)==1 and heads[0]!=g.get('id')
                        and not g.get('manual_restore') and not g.get('trial') and g.get('mode')!='off'):
                    ready[pick.get()]=heads[0]
                    apply_btn.pack(side='left',fill='x',expand=True,pady=3,padx=2)
                    summary.config(text=tr('Versión nueva · se verificará al aplicar'))
            heads=heads or []
            def date(p):
                try: return datetime.datetime.fromisoformat(metadata(p)['created']).timestamp()
                except Exception:
                    try: return datetime.datetime.strptime(p.name[3:18],'%Y%m%d-%H%M%S').replace(tzinfo=datetime.timezone.utc).timestamp()
                    except ValueError: return file_stat(p).st_mtime
            rows.extend(sorted(copies,key=date,reverse=True))
            for number,p in enumerate(rows):
                stamp=_history_stamp(date(p))
                tag=tr('   • Rama') if len(heads)>1 and p.name in heads else ''
                if p.name==g.get('id'): tag+=tr('   • Base local')
                if verified_branch:
                    tag='   • '+tr('Base activa' if p.name==g['id'] else 'Conservada')
                try: device=str(metadata(p).get('device','—'))[:20]
                except Exception: device='?'
                row_labels.append(f'#{len(rows)-number:02d}   {stamp}')
                line=f'  {row_labels[-1]}    {device[:14]}    {file_stat(p).st_size/1024:.1f} KB'
                versions.insert('end',tag+'  '+line if verified_branch else line+tag)
            if pick.get() in applicable:
                selected=next((p for p in rows if p.name==applicable[pick.get()]),None)
            if selected in rows:
                index=rows.index(selected)
                versions.selection_set(index)
                versions.activate(index)
                versions.see(index)
            if not verified_branch and not pending and not manual and len(heads)>1 and not g.get('trial'):
                branch_names.update(heads)
                resolve_btn.pack(side='left',fill='x',expand=True,pady=3,padx=2)
            transfer_selection()
    class AuthorizationRequired(ValueError):
        pass
    restoration_epoch=0
    current_restore=None
    def admit(kind='history'):
        nonlocal restoration_epoch,current_restore
        restoration_epoch+=1
        current_restore=None
        current_restore=RestoreCommit(db,pick.get(),game(),kind)
        return current_restore
    def run(fn, *, standalone=False):
        if edit_session.waiting:
            warning={
                'es':'Detecciones pendientes de guardar. Reintentá en un momento.',
                'en':'Detections are waiting to be saved. Try again shortly.',
                'pt':'Detecções aguardando salvamento. Tente novamente em instantes.',
                'fr':'Détections en attente d’enregistrement. Réessayez dans un instant.',
                'de':'Spielerkennungen sind noch nicht gespeichert. Bitte gleich erneut versuchen.',
                'zh-CN':'游戏检测记录尚未保存。请稍后重试。',
                'ja':'ゲーム検出記録の保存待ちです。しばらくしてから再試行してください。',
            }[idiomas.current]
            status.config(text=warning)
            return
        if zip_job:return
        if not standalone:
            legacy_paused()
            return
        if fn is local_action and pick.get() in edit_session.conflicts:
            status.config(text=tr('Lote detenido. Cerrá SavePhoenix y volvé a abrirlo para revisar los perfiles.'))
            return
        try:
            fn()
        except StaleHistory as exc:
            status.config(text=str(exc))
            if not zip_job and not edit_session.waiting:refresh()
        except AuthorizationRequired as e:
            diagnostico.record('sin_conexion')
            status.config(text=str(e))
            msg.showerror('SavePhoenix',str(e))
        except Exception as e:
            diagnostico.record('error_inesperado')
            status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
            msg.showerror('SavePhoenix',str(e) if type(e) is ValueError else tr('Operación interrumpida. Revisá el historial antes de jugar.')+' ('+type(e).__name__+')')
    label('Usuario actual',16,ui.profile.panel).config(foreground=arcade.TEXT)
    display_name=label('',bar=ui.profile.panel)
    display_name.config(wraplength=320,foreground=arcade.AQUA)
    account=label('',bar=ui.profile.panel)
    account_state='pending' if db.last_account() else 'local'
    account.config(wraplength=320)
    login_job=False
    def choose_avatar(name):
        try:
            db.save_avatar(db.last_account(),name)
        except sqlite3.Error:
            msg.showerror('SavePhoenix',tr('No se pudo guardar el avatar.'))
            return
        ui.profile.render(name)
    ui.profile.choose=choose_avatar
    def read_name(owner):
        try:
            return db.profile_name(owner)
        except sqlite3.Error:
            raise ValueError(tr('No se pudo acceder al nombre del perfil. Volvé a intentar.')) from None
    def saved_name(owner):
        name=read_name(owner)
        return export_alias(name if name is not None else tr('Jugador'))
    def save_name(owner,value):
        try:
            db.profile_name(owner,export_alias(value))
        except ValueError as exc:
            msg.showwarning('SavePhoenix',str(exc),parent=root)
            return False
        except sqlite3.Error:
            msg.showerror('SavePhoenix',tr('No se pudo acceder al nombre del perfil. Volvé a intentar.'),parent=root)
            return False
        return True
    editing_name=False
    def edit_name():
        nonlocal login_job,editing_name
        if login_job or upload_job is not None:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        login_job=editing_name=True
        try:
            owner=db.last_account()
            current=read_name(owner)
            try:old=export_alias(current) if current is not None else tr('Jugador')
            except ValueError:old=''
            value=simpledialog.askstring(tr('Editar nombre'),tr('Nombre del perfil para esta PC y la carpeta USB. Por ejemplo, Luna.'),initialvalue=old,parent=root)
            if value is not None and owner==db.last_account() and save_name(owner,value):
                show_account()
                status.config(text=tr('Nombre guardado.')+' '+saved_name(owner))
        finally:
            login_job=editing_name=False
    def show_account():
        if pick.get() in games and inventory_context and inventory_context!=inventory_key():
            invalidate_row()
            if not zip_job:refresh()
        ui.profile.render(db.avatar(db.last_account()))
        try:display_name.config(text=saved_name(db.last_account()))
        except ValueError as exc:display_name.config(text=str(exc))
        link_drive.pack_forget()
        if not connection:link_drive.pack(before=sign_out,fill='x',pady=3)
        sign_out.config(state='normal' if connection else 'disabled')
        if connection:
            user=connection[1]
            folder=db.root_for(user['permissionId'])
            account.config(text=(user.get('emailAddress') or tr('Google Drive conectado.'))+
                           ('\n'+folder['name'] if folder else ''))
        elif account_state=='reconnecting':
            account.config(text=tr('Reconectando con Google…'))
        elif account_state=='authorize':
            account.config(text=tr('Volvé a autorizar Google Drive.'))
        elif account_state=='missing':
            account.config(text=tr('No se encontró la sesión guardada. Elegí «Conectar con Google».'))
        elif account_state=='pending':
            account.config(text=tr('Google Drive pendiente de reconexión.'))
        else:
            account.config(text=tr('Modo local'))
    def render_disconnected():
        # This fallback must also work after a partially rendered panel.
        link_drive.pack_forget()
        link_drive.pack(before=sign_out,fill='x',pady=3)
        link_drive.config(state='normal')
        sign_out.config(state='disabled')
        notice=(tr('Volvé a autorizar Google Drive.') if account_state=='authorize'
                else tr('Google Drive pendiente de reconexión.'))
        account.config(text=notice)
        return notice
    def disconnect(state):
        nonlocal connection,account_state
        old,connection=connection,None
        account_state=state
        if old:
            try:old[0].close()
            except Exception:diagnostico.record('sin_conexion')
        try:
            show_account()
            if state=='authorize':show_monitor()
        except Exception:
            render_disconnected()
    def require_authorization():
        disconnect('authorize')
        notice=tr('Autorización vencida o revocada. Volvé a vincular Google Drive. Las copias locales siguen funcionando.')
        status.config(text=notice)
        return notice
    def privacy(parent):
        metricas.dialog(parent,metrics,games.values(),offer.pack_forget)
    touring=False
    def tutorial(initial=False):
        nonlocal touring
        touring=True
        try:
            writer=None
            if initial:
                owner=db.last_account()
                try:
                    if db.profile_name(owner) is None:writer=lambda value:save_name(owner,value)
                except sqlite3.Error:pass
            closed=first_use.tour(root,db,ui,add_btn if games else quick_add,backup_btn,restore_btn,library_btn,writer)
        finally:
            touring=False
        if not closed:(backup_btn if games else quick_add).focus_set()
        return closed
    def settings():
        if login_job or upload_job is not None:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        ui.profile.panel.place_forget()
        owner=connection[1]['permissionId'] if connection else None
        current=db.root_for(owner) if owner else None
        pane=tk.Toplevel(root)
        pane.title(tr('Configuración'))
        pane.transient(root)
        panel=ttk.Frame(pane,padding=16)
        panel.pack(fill='both',expand=True)
        ttk.Label(panel,text='Google Drive',font=arcade.HEAVY,foreground=arcade.AQUA).pack(anchor='w')
        description=(tr('Destino actual: {name}').format(name=current['name']) if current else
                     tr('Sin carpeta elegida.') if owner else tr('Para elegir una carpeta, conectá Google desde Usuario actual.'))
        ttk.Label(panel,text=description,wraplength=420).pack(anchor='w',pady=10)
        change=[]
        def select(action):
            change.append(action)
            pane.destroy()
        ttk.Button(panel,text=tr('Cambiar carpeta'),command=lambda:select('root'),
                   state='normal' if owner else 'disabled').pack(fill='x')
        ttk.Button(panel,text=tr('Importar cliente OAuth de Google'),
                   command=lambda:select('client')).pack(fill='x',pady=(6,0))
        if supported and current:
            session=connection
            def toggle_steam():
                nonlocal steam_next
                try:
                    if (connection is not session or db.last_account()!=owner or db.root_for(owner)!=current
                            or not db.allows_drive(owner,current['id'])):raise PermissionError()
                    db.steam_setting(owner,current['id'],enabled=not db.steam_setting(owner,current['id']))
                    steam_next=0
                    steam_cache.clear()
                    show_toggle()
                except (OSError,sqlite3.Error,ValueError):
                    toggle.config(state='disabled')
                    msg.showwarning('Steam',tr('No se pudo verificar la biblioteca. Revisá la conexión y la carpeta de Drive.'),parent=pane)
            def show_toggle():
                toggle.config(text=tr('Desactivar avisos de Steam') if db.steam_setting(owner,current['id']) else tr('Activar avisos de Steam'))
            steam_row=ttk.Frame(panel)
            steam_row.pack(fill='x',pady=(6,0))
            ttk.Button(steam_row,text='Steam · AppID',command=lambda:select('steam')).pack(side='right')
            toggle=ttk.Button(steam_row,command=toggle_steam)
            toggle.pack(side='left',fill='x',expand=True)
            show_toggle()
            ttk.Label(panel,wraplength=490,text=tr('Te avisa al instalar un juego de Steam con respaldo asociado en esta carpeta. Podés respaldar sin Steam. No restaura partidas automáticamente.')).pack(anchor='w',pady=3)
        import inicio_windows as startup
        title=tr('Inicio con Windows')
        states={'off':tr('Desactivado'),'registered':tr('Registrado'),'moved':tr('Ruta obsoleta'),
                'blocked':tr('Bloqueado por Windows'),'unknown':tr('No verificado'),
                'foreign':tr('Entrada desconocida'),'unavailable':tr('No disponible'),'error':tr('Error de registro')}
        questions={'off':tr('¿Activar el inicio minimizado al iniciar sesión con este usuario?'),
                   'registered':tr('¿Desactivar el inicio automático para este usuario?'),
                   'moved':tr('¿Reparar el inicio minimizado usando esta copia de SavePhoenix?')}
        help_text=tr('Revisá Configuración de Windows → Aplicaciones → Inicio. Cerrá SavePhoenix y reiniciá Windows para comprobar el resultado.')
        states['allowed']=tr('Permitido por Windows')
        def summary(state):
            label=states[state.status]
            if state.status in questions and (state.approval or state.status!='off'):
                label+=' · '+states[state.permission]
            return label
        blocked_help=tr('Windows bloquea el inicio. Registrar la app no quita el bloqueo. Habilitala en Configuración de Windows → Aplicaciones → Inicio.')
        actions={'off':tr('Activar…'),'registered':tr('Desactivar…'),'moved':tr('Revisar ruta…')}
        displayed=None
        def refresh_start():
            nonlocal displayed
            state=startup.inspect()
            displayed=state
            action=actions.get(state.status)
            start.config(text=title+' · '+summary(state)+('  →  '+action if action else ''))
            return state
        def configure_start():
            before=displayed
            state=refresh_start()
            if state!=before:
                return msg.showinfo(title,summary(state)+'\n\n'+tr('El estado cambió. Revisalo y volvé a pulsar el botón.'),parent=pane)
            if state.status=='unavailable':
                return msg.showinfo(title,tr('Se requiere Windows y un lanzador válido en una ruta corta y permanente.'),parent=pane)
            if state.status in questions:
                notice=tr('Esto solo cambia el registro de inicio de SavePhoenix. Windows conserva su decisión.')
                if state.permission=='blocked' and state.status!='registered':
                    notice+='\n'+blocked_help
                prompt=summary(state)+'\n'+notice+'\n\n'+questions[state.status]+'\n'+state.command
                remove=False
                if state.status=='moved':
                    options=tr('Sí para reparar, No para quitar la entrada anterior o Cancelar para conservarla.')
                    answer=msg.askyesnocancel(title,prompt+'\n\n'+options,parent=pane,default='cancel')
                    if type(answer) is not bool:return
                    remove=not answer
                    if remove and msg.askyesno(title,questions['registered']+'\n'+state.previous[0],parent=pane,default='no') is not True:
                        return
                elif msg.askyesno(title,prompt,parent=pane,default='no') is not True:
                    return
                try:
                    startup.apply(state,remove_stale=remove)
                except OSError:
                    refresh_start()
                    return msg.showwarning(title,tr('No se pudo verificar el cambio. Revisá los permisos y volvé a abrir Configuración.'),parent=pane)
                state=refresh_start()
            if state.status=='registered' and state.permission=='blocked':
                return msg.showwarning(title,summary(state)+'\n\n'+blocked_help,parent=pane)
            msg.showinfo(title,summary(state)+'\n\n'+help_text,parent=pane)
        start=ttk.Button(panel,command=configure_start)
        start.pack(fill='x',pady=(6,0))
        refresh_start()
        ttk.Button(panel,text=tr('Condiciones y privacidad beta'),command=lambda:select('terms')).pack(fill='x',pady=(6,0))
        ttk.Button(panel,text=tr('Tutorial'),command=lambda:select('tour')).pack(fill='x',pady=(6,0))
        ttk.Button(panel,text=tr('Métricas locales'),command=lambda:privacy(pane)).pack(fill='x',pady=(8,0))
        ttk.Button(panel,text=tr('Cerrar'),command=pane.destroy).pack(fill='x',pady=(6,0))
        pane.bind('<Escape>',lambda event:pane.destroy())
        pane.grab_set()
        root.wait_window(pane)
        if change==['terms']:
            first_use.review(root)
        elif change==['tour']:
            guard_idle()
            if login_job or upload_job is not None or zip_job:
                raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            if tutorial():close()
        elif change==['steam'] and connection is session and db.root_for(owner)==current:
            library(associations=True)
        elif change==['client']:
            configure_client()
        elif change and connection and connection[1]['permissionId']==owner:
            choose_cloud_root()

    def configure_private_root():
        nonlocal zip_job,stage_pin
        from recovery_protocol import drive_root,operations,session
        from recovery_protocol.classifier import require
        from types import SimpleNamespace
        if not connection:
            status.config(text=tr('Se necesita una sesión de Google activa.'))
            return
        if pick.get() not in games:
            status.config(text=tr('Agregá un juego primero.'))
            return
        if active or zip_job or login_job or upload_job is not None or closing_window or root.grab_current():
            status.config(text=tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            return
        name=pick.get()
        link=connection
        uid=link[1]['permissionId']
        failure=tr('No se pudo confirmar la carpeta. Volvé a revisarla en Usuario actual.')
        try:
            guard_idle()
            request=edit_session.backup_request(name)
            require(request.ticket.owner[0]==(uid,))
            view=operations.inspect(db,name)
            require(view.allows('transfer') and 'account' not in games[name])
        except Exception:
            status.config(text=failure)
            return
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        cancelled=threading.Event()
        zip_job=True
        stage_pin=SimpleNamespace(cancelled=cancelled)
        for w,_ in states:w.config(state='disabled')
        status.config(text=tr('Verificando carpeta de Drive…'))
        def valid():
            return not cancelled.is_set() and connection is link and link[1].get('permissionId')==uid
        def current(result,inserted=False):
            guard_idle()
            require(type(result) is drive_root.Review and result.account==uid and pick.get()==name
                    and not edit_session.waiting and edit_session._backup_ticket(name)==request.ticket
                    and canonical_row(games[name])==request.row_json)
            require(type(result.configured) is bool and type(result.name) is str
                    and drive_folders._name(result.name)==result.name and result.name.isprintable()
                    and '/' not in result.name and '\\' not in result.name)
            if result.folder is None:
                require(not result.configured and result.name=='SavePhoenix')
            else:
                drive_folders._id(result.folder)
            expected=request.ticket.owner
            if inserted:
                expected=(expected[0],tuple(sorted((*expected[1],(uid,result.folder,result.name)))))
            require(operations.inspect(db,name)==result.view and (inserted or result.view==view))
            with recovery_archive._reader(db) as reader:
                rows,owner=session._read(db,reader)
            bound=[row for row in owner[1] if row[0]==uid]
            require(bound==([(uid,result.folder,result.name)] if result.configured else []))
            require(canonical_row(rows[name])==request.row_json and canonical_row(owner)==canonical_row(expected)
                    and edit_session._identity()==request.ticket.identity and valid())
            return owner
        def finish(result,approved=None):
            nonlocal zip_job,stage_pin
            try:
                owner=current(result,approved is not None)
                if approved is not None:
                    require(result.configured and result.folder and result.name==approved.name
                            and approved.folder in (None,result.folder))
                    edit_session.owner=owner
                    observed_proofs.clear()
                elif not result.configured:
                    question=tr('¿Usar esta carpeta privada de Drive?') if result.folder else tr('¿Crear una carpeta privada en Drive?')
                    text='\n'.join((link[1].get('emailAddress') or uid,name,question,result.name,result.folder or ''))
                    if msg.askyesno(tr('Configurar carpeta de Drive'),text,parent=root,default='no') is True:
                        current(result)
                        background(lambda:drive_root.bind(db,result,link,consent=lambda choice:choice is result,
                                   guard=valid),lambda value:finish(value,result))
                        return
                    status.config(text=tr('Sin carpeta elegida.'))
                if result.configured:
                    account.config(text=(link[1].get('emailAddress') or tr('Google Drive conectado.'))+'\n'+result.name)
                    status.config(text=tr('Carpeta de Drive lista.')+' '+result.name)
            except Exception:
                status.config(text=failure)
            stage_pin=None
            zip_job=False
            for w,state in states:w.config(state=state)
        try:background(lambda:drive_root.review(db,view,link,guard=valid),finish)
        except Exception:finish(None)

    def choose_cloud_root(*,for_game=False,listing=False):
        nonlocal zip_job
        if not legacy_writes_enabled:return legacy_paused()
        guard_idle()
        if upload_job or login_job or zip_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        if not connection:
            raise ValueError(tr('Conectá la cuenta de Google original.'))
        session=connection
        owner=session[1]['permissionId']
        current=db.root_for(owner)
        exes=tuple(observed())
        parent=root.grab_current() or root
        pane=tk.Toplevel(parent)
        pane.title(tr('Carpeta de Google Drive'))
        pane.transient(parent)
        panel=ttk.Frame(pane,padding=14)
        panel.pack(fill='both',expand=True)
        if not current:
            ttk.Label(panel,text=tr('Bienvenido a Google Drive'),font=arcade.HEAVY,foreground=arcade.AQUA).pack(anchor='w')
        note=ttk.Label(panel,text=tr('Destino actual: {name}').format(name=current['name']) if current else
                       tr('Recomendado: usar una carpeta propia de SavePhoenix. Solo se muestran carpetas accesibles para la app.'),wraplength=480)
        note.pack(anchor='w')
        choice=ttk.Combobox(panel,state='readonly',width=65)
        by_label={}
        selected=[]
        busy=False
        writing=False
        cancelled=threading.Event()
        def guard():
            if cancelled.is_set():raise InterruptedError()
            if (session is not connection or session[1]['permissionId']!=owner or db.last_account()!=owner
                    or db.root_for(owner)!=current or active):
                raise PermissionError()
            guard_processes(exes)
        def close():
            if writing and busy:return
            cancelled.set()
            pane.destroy()
        def start(task,listing=False,writing_task=False):
            nonlocal busy,writing
            if busy:return
            busy=True
            writing=writing_task
            cancel.config(state='disabled' if writing else 'normal')
            confirm.pack_forget()
            choice.pack_forget()
            use.pack_forget()
            note.config(text=tr('Verificando respaldos…'))
            def done(value):
                nonlocal busy
                busy=False
                if isinstance(value,Exception) and session is connection and nube.login_failure(value)=='authorization':
                    require_authorization()
                    if not cancelled.is_set():close()
                    return
                if cancelled.is_set():return
                cancel.config(state='normal')
                if isinstance(value,drive_folders.ChooseRoot):
                    other()
                    return
                try:
                    if isinstance(value,Exception):raise value
                    guard()
                    if value is None:
                        note.config(text=tr('No hay una carpeta propia. ¿Crear SavePhoenix en Google Drive?'))
                        confirm.pack(fill='x',pady=5)
                        confirm.focus_set()
                        return
                    if listing:
                        folders,automatic,legacy=value
                        if not folders:
                            note.config(text=tr('No hay carpetas disponibles para esta app.'))
                            return
                        by_label.clear()
                        by_label.update({f"{f['name']}  ·  {f['id']}":f for f in folders})
                        choice.config(values=list(by_label))
                        choice.set('')
                        choice.pack(fill='x',pady=8)
                        use.pack(fill='x')
                        note.config(text=tr('Hay destinos anteriores o ambiguos. Elegí la carpeta por su identificador.')
                                    if legacy or len(automatic)>1 else tr('Elegí una carpeta disponible para SavePhoenix o creá una nueva.'))
                        return
                    if not db.allows_drive(owner,value['id']):
                        raise ValueError(tr('Esta carpeta está vinculada a otra cuenta. Elegí otra carpeta.'))
                    db.save_root(owner,value['id'],value['name'])
                    selected.append(value)
                    close()
                except Exception as exc:
                    note.config(text=str(exc) if type(exc) is ValueError else tr('No se pudo guardar la carpeta de Drive.'))
            background(task,done)
        def other():
            start(lambda:drive_folders.root_choices(session,guard),listing=True)
        def use_default():
            if busy:return
            if for_game:
                # Record the user's intent even offline. Preparation checks for an existing root first.
                note.config(text=tr('¿Usar la carpeta propia de SavePhoenix y crearla solo si falta?'))
                confirm.pack(fill='x',pady=5)
                confirm.focus_set()
                return
            start(lambda:drive_folders.default_root(session,owner,guard,create=False))
        def confirm_creation():
            if busy:return
            if for_game:
                selected.append('default')
                close()
            else:start(lambda:drive_folders.default_root(session,owner,guard),writing_task=True)
        def select_root():
            item=by_label.get(choice.get())
            if item:start(lambda:drive_folders.verify_root(session,item['id'],guard))
        def create_root():
            if busy:return
            name=simpledialog.askstring(tr('Carpeta de Google Drive'),tr('Nombre de la carpeta nueva'),parent=pane)
            if not name:return
            if name.strip().casefold()=='savephoenix':
                if not current:use_default()
                else:other()
                return
            start(lambda:drive_folders.create_root(session,name,guard=guard),writing_task=True)
        if not current:
            recommended=ttk.Button(panel,text=tr('Crear o usar SavePhoenix'),command=use_default,style='Action.TButton')
            recommended.pack(fill='x',pady=5)
            pane.after_idle(recommended.focus_set)
        confirm=ttk.Button(panel,text=tr('Confirmar creación'),command=confirm_creation,style='Action.TButton')
        ttk.Button(panel,text=tr('Elegir una carpeta existente'),command=other).pack(fill='x',pady=3)
        ttk.Button(panel,text=tr('Crear una carpeta'),command=create_root).pack(fill='x',pady=3)
        use=ttk.Button(panel,text=tr('Usar esta carpeta'),command=select_root)
        cancel=ttk.Button(panel,text=tr('Cancelar'),command=close)
        cancel.pack(side='bottom',fill='x',pady=5)
        pane.protocol('WM_DELETE_WINDOW',close)
        pane.bind('<Escape>',lambda event:close())
        zip_job=True
        try:
            pane.grab_set()
            if listing:other()
            root.wait_window(pane)
        finally:
            zip_job=False
            if parent is not root and parent.winfo_exists():parent.grab_set()
        if not selected and not current and session is connection:
            status.config(text=tr('Google Drive conectado. Elegí el destino en Configuración → Google Drive → Cambiar carpeta.'))
        if selected and selected[0]!='default':
            show_account()
            status.config(text=tr('Carpeta de Drive guardada. Elegila al configurar cada juego.'))
            if not for_game:
                retry_folder.clear()
                if any(g.get('pending_default') and g.get('account')==owner for g in games.values()):
                    root.after(1,prepare_pending)
                else:library(invite=True)
        return selected[0] if selected else None

    retry_folder={}
    def prepare_pending():
        nonlocal login_job
        if not legacy_writes_enabled:return
        if (not connection or zip_job or login_job or upload_job or active
                or root.grab_current() is not None or watcher and watcher.waiting
                or not any(g.get('folder_pending') for g in games.values())):return
        session=connection
        owner=session[1]['permissionId']
        selected=db.root_for(owner)
        now=time.monotonic()
        for name,g in games.items():
            if (g.get('folder_pending') and not recovery_pending(g) and not manual_data(g) and g.get('account')==owner
                    and not g.get('trial') and g.get('mode')!='off' and now>=retry_folder.get(name,0)
                    and (g.get('pending_default') or selected and selected['id']==g.get('drive_root'))):
                break
        else:return
        profile=g.copy()
        if selected and profile.get('pending_default'):
            profile.update(drive_root=selected['id'],drive_root_name=selected['name'])
        exes=tuple(observed())
        def guard():
            if (session is not connection or session[1]['permissionId']!=owner or active or recovery_pending(g)
                    or games.get(name) is not g or db.last_account()!=owner or db.root_for(owner)!=selected
                    or not db.allows_drive(owner,profile.get('drive_root'))):
                raise PermissionError()
            guard_processes(exes)
            require_clear(g)
        def done(result):
            nonlocal login_job
            login_job=False
            try:
                if isinstance(result,Exception):raise result
                guard()
                folder,child=result
                if not db.allows_drive(owner,folder['id']):raise PermissionError()
                if not selected:db.save_root(owner,folder['id'],folder['name'])
                updated=dict(g,drive_root=folder['id'],drive_root_name=folder['name'],
                             drive_folder=child['id'],drive_linked=False)
                updated.pop('folder_pending',None)
                updated.pop('pending_default',None)
                save_settings()
                games[name]=updated
                retry_folder.pop(name,None)
                show_account()
                status.config(text=name+' · '+tr('Carpeta de Drive lista.'))
            except Exception as exc:
                if session is connection and nube.login_failure(exc)=='authorization':
                    require_authorization()
                    return
                if isinstance(exc,drive_folders.ChooseRoot) and name not in retry_folder and not active:
                    root.after(1,lambda:run(lambda:choose_cloud_root(listing=True),standalone=True))
                retry_folder[name]=time.monotonic()+60
                status.config(text=name+' · '+(str(exc) if isinstance(exc,drive_folders.ChooseRoot)
                              else tr('Carpeta de Drive pendiente. Se conserva el historial local.')))
            show_monitor()
        login_job=True
        background(lambda:drive_folders.prepare_game(session,profile,guard,allowed=db.allows_drive),done)
    def login():
        nonlocal login_job,zip_job,stage_pin
        from recovery_protocol import drive_root
        from recovery_protocol.classifier import require
        from types import SimpleNamespace
        if connection or active or login_job or upload_job is not None or closing_window or editing_name:return
        guard_idle()
        identity,owner=edit_session.identity,edit_session.owner
        generation=dict(edit_session.generation)
        profile=canonical_row(games)
        selected=pick.get()
        expected=owner[0][0] if owner[0] else None
        stopped=threading.Event()
        stage_pin=SimpleNamespace(cancelled=stopped)
        zip_job=login_job=True
        link_drive.config(state='disabled')
        status.config(text=tr('Completá la autorización de Google Drive en el navegador.'))
        # Only this request can issue the accepted receipt. Keep the client
        # outside the queue, paired with the original immutable result.
        from collections import namedtuple
        Verified=namedtuple('Verified','uid email')
        issued=None
        def authorize():
            nonlocal issued
            link=nube.connect(True,expected,allow_legacy=False,persist=False)
            if link is None:return None
            try:
                require(type(link) is tuple and len(link)==2 and type(link[1]) is dict)
                uid=drive_folders._id(link[1]['permissionId'])
                require(type(uid) is str and expected in (None,uid))
                email=link[1].get('emailAddress','')
                require(type(email) is str and (not email or email.isprintable()))
                drive_root._account(link,uid)
                require(link[1]['permissionId']==uid)
                issued=(link[0],Verified(uid,email))
                return issued[1]
            except Exception:
                try:link[0].close()
                except Exception:pass
                raise
        def finish(result):
            nonlocal connection,account_state,login_job,zip_job,stage_pin
            if stage_pin is None or stage_pin.cancelled is not stopped:return
            try:
                if result is None or isinstance(result,Exception) and nube.login_failure(result)=='cancelled':
                    status.config(text=tr('Conexión con Google cancelada. Las copias locales siguen funcionando.'))
                    return
                require(type(result) is Verified and issued is not None and result is issued[1])
                require(connection is None and not stopped.is_set()
                        and not closing_window and pick.get()==selected and canonical_row(games)==profile)
                guard_idle()
                require(edit_session.identity==identity and edit_session.owner==owner
                        and edit_session.generation==generation)
                edit_session.change_owner(result.uid,login=True)
                observed_proofs.clear()
                connection=issued[0],dict(permissionId=result.uid,emailAddress=result.email)
                account_state='connected'
                try:
                    show_account()
                except Exception:
                    # The binding is confirmed. Disconnect only the live client
                    # and restore a retryable panel without another DB read.
                    connection=None
                    account_state='pending'
                    status.config(text=render_disconnected())
                    return
                status.config(text=tr('Google Drive conectado.'))
            except Exception:
                status.config(text=tr('Drive no disponible. Las copias locales siguen funcionando.'))
            finally:
                if issued is not None and connection is None:
                    try:issued[0].close()
                    except Exception:pass
                stage_pin=None
                login_job=zip_job=False
                link_drive.config(state='normal')
        try:background(authorize,finish)
        except Exception as exc:finish(exc)
    def logout():
        nonlocal connection,account_state,login_job,zip_job
        if not connection or login_job or upload_job is not None:return
        login_job=zip_job=True
        try:
            if msg.askyesno('SavePhoenix',tr('¿Cerrar sesión en esta PC? Se conservan los juegos y las copias.'),
                            parent=root,default='no') is not True:return
            # Disconnect this in-memory session only. Keep the owner and root bound.
            disconnect('pending')
            status.config(text=tr('Sesión cerrada en esta PC. Las copias locales siguen funcionando.'))
        finally:
            login_job=zip_job=False
    def create_account():
        import webbrowser
        if not webbrowser.open('https://accounts.google.com/signup',new=2):
            raise ValueError(tr('No se pudo abrir el navegador.'))
        status.config(text=tr('Cuando termines, elegí «Conectar con Google».'))
    def configure_client():
        nonlocal connection,account_state,login_job
        if zip_job or upload_job is not None or login_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        guard_idle()
        # Both native dialogs can process startup and monitor callbacks.
        login_job=True
        try:
            selection=fd.askopenfilename(title=tr('Importar cliente OAuth de Google'),filetypes=[('JSON','*.json')])
            if not selection:return
            if nube.user_credentials_path().is_file() and not msg.askyesno(
                    'SavePhoenix',tr('¿Reemplazar el cliente OAuth guardado en este equipo?')):
                return
            guard_idle()
            client=nube.import_client(selection)
            if connection and getattr(connection[0], '_savephoenix_service', None)==nube.client_service(client):
                return
            if connection:
                connection[0].close()
                connection=None
            account_state='authorize'
            show_account()
            status.config(text=tr('Cliente OAuth importado. Ahora podés vincular Google Drive.'))
        finally:
            login_job=False
    def choose_executable(g):
        selected=fd.askopenfilename(title=tr('Ejecutable directo del juego'),filetypes=[(tr('Juego'),'*.exe')])
        if not selected:return False
        p=Path(selected)
        if not p.is_file() or p.suffix.casefold()!='.exe':
            raise ValueError(tr('Elegí el archivo .exe del juego, no el lanzador de la tienda.'))
        validate_roots(dict(g,exe=str(p.resolve())))
        g['exe']=str(p.resolve())
        return True
    def configure_exe():
        guard_idle()
        g=game()
        if choose_executable(g):
            status.config(text=tr('Ejecutable guardado. Activá la detección si querés abrir el juego desde fuera.'))
    def guard_closed(g):
        enabled(g)
        if not supported or not g.get('exe'): return
        exe=g['exe']
        try: seen=vigilancia.snapshot([exe]).get(exe)
        except OSError: seen=None
        if seen is not False:
            raise ValueError(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
    def guard_restore(g):
        enabled(g)
        if g.get('exe'):verify_game_closed(g)
    def confirm_restore(g,title,prompt):
        if not g.get('exe'):
            prompt+='\n'+tr('No hay ejecutable configurado. ¿Confirmás que el juego está cerrado?')
        return msg.askyesno(title,prompt,parent=root,default='no')
    def trial():
        if upload_job:raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        g=game()
        guard_closed(g)
        if not g.get('trial'):
            if msg.askokcancel(tr('Modo de prueba'),tr('Cerrá el juego y pausá otras nubes como Steam Cloud. SavePhoenix pausará su sincronización. ¿Respaldar la partida local actual?')):
                guard_closed(g)
                begin_trial(g)
                status.config(text=tr('Prueba activa. Jugá y luego elegí Terminar prueba.'))
            else:return 'cancel'
            return
        guard_restore(g)
        answer=msg.askyesnocancel(tr('Terminar prueba'),tr('Con el juego cerrado, ¿volver al respaldo anterior?\nSí · Restaurar la carpeta completa y guardar aparte el progreso de prueba.\nNo · Conservar los cambios y crear un respaldo local.\nCancelar · Seguir en prueba.'))
        if answer is None:return 'cancel'
        guard_restore(g)
        if answer is True:
            status.config(text=tr('Restaurada. Progreso de prueba en ')+str(rollback(g,require_closed=lambda:guard_restore(g),transaction=admit('trial'))))
        elif answer is False:
            backup(g,guard=guard_idle)
            del g['trial']
            status.config(text=tr('Cambios conservados. Sincronizá para subirlos a Drive.'))
    def sync():
        nonlocal connection
        g=game()
        enabled(g)
        if g.get('trial'): raise ValueError(tr('Sincronización pausada durante la prueba.'))
        if upload_job is not None or login_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        paths(g)
        previous=connection
        if g.get('account') and account_state=='authorize':
            raise AuthorizationRequired(tr('Volvé a autorizar Google Drive.'))
        try:
            checked=clear_guard(g,guard_idle)
            result=intercambio.exchange(g,connection,checked,db=db)
            checked()
            connection=result
        except Exception as exc:
            if g.get('account') and nube.login_failure(exc)=='authorization':
                raise AuthorizationRequired(require_authorization()) from None
            raise
        if connection and not previous:
            db.remember_account(connection[1]['permissionId'])
            show_account()
        require_clear(g)
        g.pop('pending_upload',None)
        if intercambio.connected(g):g['synced_id']=g.get('id')
        status.config(text=tr('Carpeta de Drive lista.') if g.get('drive_folder') and not g.get('id') else
                      tr('Copias sincronizadas con Google Drive.') if 'account' in g else
                      tr('Carpeta actualizada. Confirmá la subida en tu proveedor.') if g.get('mirror') else tr('Historial local actualizado.'))
        return 'ok'
    def background(task,done):
        result=queue.SimpleQueue()
        def worker():
            try:value=task()
            except Exception as exc:value=exc.with_traceback(None)
            result.put(value)
        def poll():
            try:value=result.get_nowait()
            except queue.Empty:
                root.after(100,poll)
                return
            done(value)
        threading.Thread(target=worker,daemon=True,name='SavePhoenix-Worker').start()
        root.after(100,poll)
    steam_cache={}
    postponed=set()
    steam_next=0
    def check_steam(now):
        nonlocal steam_next,login_job
        if (not connection or now<steam_next or login_job or upload_job is not None
                or zip_job or active or root.grab_current() is not None):return
        import steam_local
        session=connection
        owner=session[1]['permissionId']
        folder=db.root_for(owner)
        steam_next=now+60
        if not folder or not db.steam_setting(owner,folder['id']):return
        target=folder['id']
        scope=(owner,target)
        exes=tuple(observed())
        checked=None
        def guard(force=False):
            nonlocal checked
            if session is not connection or active or zip_job or upload_job is not None:
                raise InterruptedError()
            # Avoid a process enumeration per manifest or Drive page.
            if force or checked is None or time.monotonic()-checked>=1:
                if not steam_local.idle():raise InterruptedError()
                guard_processes(exes)
                checked=time.monotonic()
        def valid():
            return (session is connection and session[1]['permissionId']==owner
                    and db.last_account()==owner and db.root_for(owner)==folder
                    and db.allows_drive(owner,target) and db.steam_setting(owner,target))
        def worker():
            guard()
            if not valid():return
            expires,items=steam_cache.get(scope,(0,[]))
            if now>=expires:
                items=drive_folders.discover(session,owner,target,guard,steam_only=True)
                expires=now+600
            candidates=[item for item in steam_local.unique(items).values()
                        if (*scope,item['game_id'],item['steam_id']) not in postponed
                        and not db.steam_setting(owner,target,item)]
            if candidates:
                guard()
                for item in steam_local.installed(candidates,guard):
                    fresh=drive_folders.discover(session,owner,target,guard,steam_only=True)
                    guard()
                    if (steam_local.unique(fresh).get(item['steam_id'])==item and valid()
                            and next(steam_local.installed([item],guard),None)==item):
                        return expires,fresh,item
                    return expires,fresh,None
            return expires,items,None
        def finish(result):
            nonlocal login_job,steam_next
            try:
                if isinstance(result,Exception):
                    if session is connection and nube.login_failure(result)=='authorization':
                        require_authorization()
                    return
                if not result or not valid():return
                expires,items,item=result
                steam_cache[scope]=(expires,items)
                if not item or root.grab_current() is not None:return
                guard(force=True)
                question=tr('Hay un respaldo de este juego. ¿Querés revisarlo?')
                options=tr('Elegí «Sí» para abrir la biblioteca, «No» para descartar o «Cancelar» para aplazar hasta reiniciar.')
                answer=msg.askyesnocancel('SavePhoenix',item['name']+' · Steam '+item['steam_id']+'\n'+question+'\n'+options,parent=root)
                if not valid():return
                if answer is None:
                    postponed.add((*scope,item['game_id'],item['steam_id']))
                else:
                    db.steam_setting(owner,target,item,enabled=True)
                steam_next=0
                if answer:
                    guard(force=True)
                    login_job=False
                    run(lambda:library(focus=item),standalone=True)
            except (ValueError,OSError):pass
            finally:login_job=False
        login_job=True
        background(worker,finish)
    def library(invite=False,*,focus=None,associations=False):
        nonlocal zip_job,login_job
        if not legacy_writes_enabled:return legacy_paused()
        if zip_job or active or login_job or upload_job is not None:
            if invite:return
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        if not connection:
            raise ValueError(tr('Usuario actual')+' → '+tr('Conectar con Google'))
        session=connection
        owner=session[1]['permissionId']
        folder=db.root_for(owner)
        if invite and (not folder or db.library_seen(owner)):return
        if not folder:raise ValueError(tr('Elegí primero la carpeta de Google Drive.'))
        def identity():
            if (connection is not session or session[1]['permissionId']!=owner or db.last_account()!=owner
                    or not db.allows_drive(owner,folder['id']) or db.root_for(owner)!=folder):
                raise PermissionError()
        def release():
            nonlocal zip_job
            zip_job=False
        unavailable=tr('No se pudo verificar la biblioteca. Revisá la conexión y la carpeta de Drive.')
        def scan():
            identity()
            return drive_folders.discover(session,owner,folder['id'],identity)
        if invite:
            def suggest(found):
                nonlocal login_job
                login_job=False
                if isinstance(found,Exception) and session is connection and nube.login_failure(found)=='authorization':
                    require_authorization()
                    return
                if isinstance(found,Exception) or not found or active or root.grab_current():return
                try:identity()
                except PermissionError:return
                db.library_seen(owner,mark=True)
                if msg.askyesno('SavePhoenix',tr('Hay respaldos en Drive. ¿Abrir la biblioteca?')):
                    run(library,standalone=True)
            login_job=True
            background(scan,suggest)
            return
        pane=tk.Toplevel(root)
        pane.title('Steam · AppID' if associations else tr('Biblioteca de Drive'))
        pane.transient(root)
        panel=ttk.Frame(pane,padding=14)
        panel.pack(fill='both',expand=True)
        top=ttk.Frame(panel)
        top.pack(fill='x')
        retry=ttk.Button(top,text=tr('Reintentar'),command=lambda:reload_library())
        heading_title=ttk.Label(top,text='Steam · AppID' if associations else tr('Restaurar en esta PC'),font=arcade.HEAVY,foreground=arcade.AQUA)
        heading_title.pack(anchor='w')
        ttk.Label(top,text=tr('Steam opcional') if associations else tr('Estas son tus partidas guardadas en Google Drive. Elegí las que querés recuperar en esta PC.'),wraplength=595).pack(anchor='w')
        note=ttk.Label(panel,wraplength=860,foreground=arcade.GOLD)
        note.pack(anchor='w',pady=5)
        header=ttk.Frame(panel)
        header.pack(side='bottom',fill='x',pady=(6,0))
        ttk.Separator(panel).pack(side='bottom',fill='x')
        bar=ttk.Frame(panel)
        bar.pack(side='bottom',fill='x',pady=6)
        canvas=tk.Canvas(panel,width=890,height=244,bg=arcade.PANEL,highlightthickness=0)
        scroll=ttk.Scrollbar(panel,command=canvas.yview)
        scroll.pack(side='right',fill='y')
        canvas.pack(fill='both',expand=True)
        canvas.config(yscrollcommand=scroll.set)
        rows=ttk.Frame(canvas)
        window=canvas.create_window(0,0,window=rows,anchor='nw')
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        rows.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        pane.minsize(875,350)
        def library_job(task,done):
            def finish(value):
                expired=(isinstance(value,Exception) and session is connection
                         and nube.login_failure(value)=='authorization')
                if expired:
                    require_authorization()
                    value=PermissionError()  # Stop any remaining batch restorations.
                done(value)
                if expired and pane.winfo_exists():
                    note.config(text=tr('Cerrá la biblioteca y volvé a conectar Google Drive.'))
            background(task,finish)
        restored={}
        ready_rows=[]
        controls_batch=[]
        busy=True
        exporting=False
        cancel_export=threading.Event()
        def leave():
            if busy:
                if exporting:
                    cancel_export.set()
                else:
                    note.config(text=tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
                return
            ready_rows.clear()
            controls_batch.clear()
            pane.destroy()
            release()
        pane.protocol('WM_DELETE_WINDOW',leave)
        pane.bind('<Escape>',lambda event:leave())
        def lock():
            nonlocal busy
            busy=True
            retry.pack_forget()
            for w in controls_batch:w.config(state='disabled')
        def reset_list():
            ready_rows.clear()
            controls_batch.clear()
            for parent in (rows,bar):
                for child in parent.winfo_children():child.destroy()
            canvas.yview_moveto(0)
            export.config(state='disabled')
            items.clear()
            titles.clear()
        def idle(text):
            nonlocal busy
            busy=False
            note.config(text=text)

        def retry_only(text):
            reset_list()
            idle(text)
            if connection is session:retry.pack(side='right',before=heading_title)
        def reload_library(prefix=''):
            lock()
            reset_list()
            note.config(text=tr('Verificando respaldos…'))
            library_job(scan if associations else preview_all,lambda found:render(found,prefix))
        def game_title(item):
            name=item['name']
            if titles[name.casefold()]>1 and associations:
                return name+' · '+item['game_id'][:12]
            return name
        def associate(item):
            old=item.get('steam_id')
            if old:
                appid=None
                question=tr('¿Quitar la asociación de Steam de este respaldo?')
            else:
                appid=simpledialog.askstring('Steam',tr('Ingresá el AppID numérico de Steam para este respaldo.'),parent=pane)
                if not appid:return
                appid=appid.strip()
                question=tr('¿Guardar este AppID en la carpeta del respaldo en Drive para tus equipos?')
            if not msg.askyesno('Steam',game_title(item)+' · '+(old or appid)+'\n'+question,parent=pane):return
            lock()
            def finish(result):
                nonlocal busy,steam_next
                busy=False
                steam_next=0
                steam_cache.clear()
                if result is None:return reload_library()
                retry_only(tr('No se pudo confirmar la asociación. Revisá el AppID, los duplicados y la conexión.'))
            library_job(lambda:drive_folders.set_steam_id(session,item,appid,identity),finish)
        def link(item):
            lock()
            def finish(value):
                nonlocal busy
                busy=False
                if isinstance(value,Exception) or item not in value:
                    retry_only(unavailable)
                    return
                leave()
                run(lambda:edit(remote=item),standalone=True)
            library_job(scan,finish)
        def repair(item,name):
            from copy import deepcopy
            snapshot=deepcopy(games)
            question=tr('¿Completar solo los identificadores faltantes del perfil local? No se descargan ni restauran partidas.')
            if not msg.askyesno(tr('Reparar vínculo'),name+' → '+game_title(item)+'\n'+question,parent=pane):return
            lock()
            def verify():
                identity()
                guard_idle()
                return library_link(snapshot,item,session,identity)
            def finish(result):
                nonlocal busy
                busy=False
                try:
                    identity()
                    if isinstance(result,Exception):raise result
                    if not result or result[0]!=name or not result[2] or games!=snapshot or name in inferred_keys:
                        raise ValueError(unavailable)
                    guard_idle()
                    require_clear(games[name])
                    # Opening the window no longer persists inferred UI defaults.
                    raw=db.load_games()[name]
                    if {'device':alias} | raw != snapshot[name]:raise ValueError(unavailable)
                    db.complete_drive_link(name,raw,result[2])
                    games[name].update(result[2])
                    reload_library(tr('Identidad vinculada.')+' ')
                except Exception as exc:
                    retry_only(str(exc) if type(exc) is ValueError else unavailable)
            note.config(text=tr('Verificando respaldos…'))
            library_job(verify,finish)
        def version_date(version):
            stamp=version[3:18]
            return f'{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]} UTC'
        def selected():
            if busy:return
            count=sum(var.get() for var,*_ in ready_rows)
            primary.config(state='normal' if count else 'disabled')
            note.config(text=tr('Selección: {n} · Revisá cada destino antes de confirmar.').format(n=count))
        def select_all():
            for var,_,_,_,_,picker,new in ready_rows:
                var.set(new and picker.current()==0)
            selected()
        def restore_selected(done):
            if busy:return 'cancel'
            from copy import deepcopy
            chosen=[]
            for var,item,name,versions,inventory,picker,new in ready_rows:
                if not var.get():continue
                index=picker.current()
                if not 0<=index<len(versions):
                    note.config(text=tr('Llegaron nuevas versiones. Volvé a elegir.'))
                    return 'cancel'
                chosen.append((item,name,versions[index],inventory,new and index==0))
            if not chosen:return 'cancel'
            lock()
            note.config(text=tr('Verificando respaldos…'))
            snapshot=deepcopy(games)
            completed=[]
            durable=None
            def guard():
                nonlocal durable
                identity()
                stored=db.load_games()
                if durable is None:
                    # Keep the actual persisted fields separate from UI defaults.
                    durable=deepcopy(stored)
                elif stored!=durable:
                    raise ValueError(tr('Revisá el perfil y las copias pendientes.'))
                for key,profile in stored.items():
                    profile.setdefault('device',alias)
                    profile.setdefault('game_key',digest(key.strip().casefold().encode()))
                if games!=snapshot or stored!=snapshot:
                    raise ValueError(tr('Revisá el perfil y las copias pendientes.'))
            def progress():
                return tr('Aplicados: {n}').format(n=len(completed))+' · '
            def stop(exc):
                done('error')
                text=reason(exc) if type(exc) is ValueError or isinstance(exc,zipfile.BadZipFile) else (
                    unavailable if isinstance(exc,(ConnectionError,PermissionError)) else
                    tr('Falló la restauración. Revisá el historial.'))
                retry_only(progress()+examining+' · '+text)
            examining=chosen[0][1]
            def reviews():
                nonlocal examining
                result=[]
                for item,name,version,inventory,new in chosen:
                    examining=name
                    review=review_library_version(snapshot,item,session,guard,name,version)
                    if review.inventory!=inventory:
                        raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
                    if new and review.before!=snapshot[name].get('base',{}):
                        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
                    result.append(review)
                return result
            def advance(result):
                nonlocal examining,library_swap
                if isinstance(result,Exception):return stop(result)
                i=len(completed)
                if i==len(chosen):
                    done('ok')
                    reload_library(progress())
                    return
                item,name,version,_,new=chosen[i]
                examining=name
                review=result[i]
                question=tr('Cerrá el juego. ¿Reemplazar los datos en estas ubicaciones? Se verificará una copia del progreso actual antes de reemplazarlo. La restauración será manual.')
                detail=f'{i+1}/{len(chosen)} · {name} · '+version_date(version)+'\n'+review.summary
                if not msg.askyesno(tr('Restaurar esta versión'),detail+'\n'+question,default='no',parent=pane):
                    done('cancel')
                    reload_library(progress())
                    return
                def finish(value):
                    nonlocal deferred_refresh,library_swap,busy
                    if isinstance(value,Exception):
                        library_swap=False
                        return stop(value)
                    profile,prior=value
                    try:
                        guard()
                        durable[name]=tx.commit((owner,folder,durable,not new))
                        tx.remove()
                    except Exception:
                        # Never resume a stale model. An unchanged context can return
                        # to the library with only the affected game pending.
                        done('error')
                        reset_list()
                        ready.clear()
                        text=name+' · '+(tr('Operación interrumpida. Revisá el historial antes de jugar.')
                                             if tx.saved else tr('Aplicado, pero no se pudo guardar el perfil.'))
                        if prior:text+='\n'+tr('Carpeta anterior en ')+str(prior)
                        try:
                            identity()
                            unchanged=(db.load_games()==durable and games==snapshot and recovery_pending(games[name]))
                        except Exception:unchanged=False
                        if unchanged:
                            tx.reflect(games[name])
                            library_swap=busy=False
                            deferred_refresh=True
                            note.config(text=text+'\n'+tr('Revisar recuperación'))
                            ttk.Button(bar,text=tr('Cerrar'),command=leave).pack(side='right')
                            return
                        text+='\n'+tr('Lote detenido. Cerrá SavePhoenix y volvé a abrirlo para revisar los perfiles.')
                        note.config(text=text)
                        pane.protocol('WM_DELETE_WINDOW',root.destroy)
                        pane.bind('<Escape>',lambda event:root.destroy())
                        ttk.Button(bar,text=tr('Cerrar'),command=root.destroy).pack(side='right')
                        return
                    library_swap=False
                    deferred_refresh=True
                    ready.pop(name,None)
                    games[name].update(base=profile['base'],id=version)
                    if new:games[name].pop('manual_restore',None)
                    else:games[name]['manual_restore']=True
                    snapshot[name]=deepcopy(games[name])
                    restored[name]=version_date(version)
                    completed.append(name)
                    advance(result)
                note.config(text=tr('Restaurando…')+' '+name)
                library_swap=True
                try:tx=RestoreCommit(db,name,snapshot[name],'new' if new else 'history',True)
                except Exception as exc:
                    library_swap=False
                    return stop(exc)
                library_job(lambda:restore_library_version(snapshot,item,session,guard,name,version,review,tx),finish)
            library_job(reviews,advance)
            return 'pending'
        def reason(exc):
            return str(exc) if type(exc) is ValueError else tr('Falló la verificación.')
        items=[]
        from collections import Counter
        titles=Counter()
        export=ttk.Button(header,text=tr('Exportar biblioteca a USB'),command=lambda:bulk(items,export))
        if not associations:export.pack(side='right')
        ttk.Label(header,text=folder['name'],width=30).pack(side='left')
        def bulk(items,button):
            nonlocal exporting
            from copy import deepcopy
            if busy:return
            try:alias=saved_name(owner)
            except ValueError as exc:
                msg.showwarning('SavePhoenix',str(exc),parent=pane)
                return
            prompt=tr('Creá o elegí una subcarpeta en el USB o disco, no la raíz.')
            path=fd.askdirectory(parent=pane,mustexist=True,title=prompt)
            if path and (Path(path).parent==Path(path) or Path(path).drive.startswith('\\')):
                msg.showwarning('SavePhoenix',prompt,parent=pane)
                return
            counts={}
            if not path or not msg.askyesno('SavePhoenix',tr('Cerrá los juegos. ¿Copiar todas las versiones de los {n} juegos ya guardadas en Drive? Incluye juegos sin configurar, no el progreso en vivo. ZIP sin cifrar.').format(n=len(items))+'\n'+str(Path(path)/'SavePhoenix'/alias)+'-…',default='no',parent=pane):return
            profiles=deepcopy(list(games.values()))
            executables=tuple(observed())
            completed=[]
            last=0
            def guard():
                nonlocal last
                if active or cancel_export.is_set():raise InterruptedError()
                if session is not connection or session[1]['permissionId']!=owner:raise PermissionError()
                if time.monotonic()-last>1:
                    identity()
                    try:guard_processes(executables)
                    except ValueError as exc:raise InterruptedError() from exc
                    last=time.monotonic()
            events=queue.SimpleQueue()
            location=''
            current=0
            def refresh():
                nonlocal location,current
                while not events.empty():
                    location,current=events.get_nowait()
                if not busy:return
                if cancel_export.is_set():
                    button.config(state='disabled')
                    note.config(text=tr('Cancelando… Esperá antes de retirar la unidad.'))
                elif current:
                    note.config(text=tr('Juego {i}/{n} · ZIP verificados: {count}').format(
                        i=current,n=len(items),count=len(completed)))
                root.after(150,refresh)
            def worker():
                return export_library(session,owner,folder['id'],items,Path(path),profiles,guard,completed,events.put,alias,counts)
            def finish(result):
                nonlocal busy
                import errno
                busy=False
                refresh()
                leave()
                ok=result is True and session is connection
                if ok:
                    text=tr('Exportación completa · {n} ZIP verificados')
                elif cancel_export.is_set():
                    text=tr('Exportación cancelada · {n} ZIP verificados')
                else:
                    text=tr('Exportación incompleta · {n} ZIP verificados. Revisá la unidad, el espacio y Drive.')
                    if session is not connection:detail=tr('Volvé a autorizar Google Drive.')
                    elif isinstance(result,InterruptedError):detail=tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.')
                    elif getattr(result,'errno',None)==errno.ENOSPC:detail=tr('No hay espacio suficiente para la copia.')
                    elif result is False:detail=tr('Revisá las versiones omitidas en Drive antes de reintentar.')
                    elif nube.login_failure(result)=='network' or getattr(result,'response',None) is not None:detail=unavailable
                    else:detail=tr('Conectá la unidad y elegí una carpeta con permiso de escritura fuera de las partidas y los respaldos.')
                    text+='\n'+detail
                text=text.format(n=len(completed))
                if any(counts.values()):
                    text+='\n'+tr('Omisiones por privacidad: {private} · Datos inválidos o duplicados: {invalid}').format(**counts)
                if location:text+='\n'+str(Path(path)/'SavePhoenix'/location)
                (msg.showinfo if ok else msg.showwarning)('SavePhoenix',text,parent=root)
            lock()
            exporting=True
            cancel_export.clear()
            note.config(text=tr('Exportando…'))
            button.config(text=tr('Cancelar'),state='normal',command=cancel_export.set)
            refresh()
            library_job(worker,finish)
        def preview_all():
            from copy import deepcopy
            snapshot=deepcopy(games)
            output=[]
            for item in sorted(scan(),key=lambda entry:entry!=focus):
                manual={}
                try:value=library_candidate(snapshot,item,session,identity,manual=manual)
                except IncompleteLink as exc:
                    value=(tr('El ID del juego no coincide. Revisá el perfil original.')
                           if str(exc) in inferred_keys else exc.with_traceback(None))
                except (ValueError,zipfile.BadZipFile,KeyError,OSError,TypeError,RuntimeError) as exc:
                    if isinstance(exc,PermissionError) or nube.login_failure(exc)=='authorization':raise
                    if isinstance(exc,ConnectionError):raise
                    value=reason(exc)
                output.append((item,value,manual))
            return output
        primary=None
        def render(found,prefix):
            nonlocal primary
            if isinstance(found,Exception) or not found:
                retry_only(prefix+(unavailable if found else tr('No hay respaldos verificables en esta carpeta.')))
                return
            try:
                identity()
            except (OSError,sqlite3.Error,ValueError):
                retry_only(prefix+unavailable)
                return
            if associations:
                titles.update(item['name'].casefold() for item in found)
                for item in found:
                    btn=ttk.Button(rows,text=game_title(item)+' · '+item.get('steam_id','AppID'),
                                   command=lambda x=item:associate(x))
                    btn.pack(fill='x',pady=3)
                    controls_batch.append(btn)
                idle('')
                return
            items.extend(item for item,_,_ in found)
            titles.update(item['name'].casefold() for item in items)
            export.config(state='normal')
            controls_batch.append(export)
            idle(prefix+tr('Selección: {n} · Revisá cada destino antes de confirmar.').format(n=0))
            for item,value,manual in found:
                row=ttk.Frame(rows,padding=(10,12))
                row.pack(fill='x')
                ttk.Separator(rows).pack(fill='x')
                var=tk.BooleanVar(pane,False)
                box=ttk.Checkbutton(row,variable=var,command=selected)
                box.pack(side='left',padx=(0,10),ipady=12,ipadx=6)
                def reveal(event,row=row):
                    if row.winfo_y()<canvas.canvasy(0) or row.winfo_y()+row.winfo_height()>canvas.canvasy(canvas.winfo_height()):
                        canvas.yview_moveto(row.winfo_y()/max(1,rows.winfo_height()))
                box.bind('<FocusIn>',reveal)
                heading=ttk.Frame(row)
                heading.pack(side='left',padx=(0,8),fill='x',expand=True)
                title=game_title(item)
                name=next(iter(manual),None)
                if name and name!=item['name']:title=name
                elif not name and titles[title.casefold()]>1:
                    title+=f' ({items.index(item)+1})'
                ttk.Label(heading,text=title,wraplength=460,font=arcade.HEAVY,foreground=arcade.TEXT).pack(anchor='w')
                label=ttk.Label(heading,wraplength=460)
                label.pack(anchor='w')
                if name and name not in inferred_keys:
                    versions,inventory=manual[name]
                    new=isinstance(value,tuple)
                    state=tr('Listo para restaurar') if new else tr('Ya está en el historial')
                    if name in restored:state=tr('Aplicado')+' · '+restored[name]
                    label.config(text=state,foreground=arcade.AQUA)
                    dest=', '.join(p.name for p,_ in roots(games[name]))
                    ttk.Label(heading,text=tr('Destino actual: {name}').format(name=dest),wraplength=440).pack(anchor='w')
                    picker=ttk.Combobox(row,state='readonly',width=29,values=[
                        f'{i+1} · '+version_date(v) for i,v in enumerate(versions)])
                    picker.current(0)
                    picker.bind('<FocusIn>',reveal)
                    picker.pack(side='right',ipady=4)
                    def unselect(event,var=var):
                        var.set(False)
                        selected()
                    picker.bind('<<ComboboxSelected>>',unselect)
                    picker.bind('<MouseWheel>',lambda event:'break')
                    ready_rows.append((var,item,name,versions,inventory,picker,new))
                    controls_batch.extend((box,picker))
                    continue
                box.config(state='disabled')
                if isinstance(value,IncompleteLink):
                    label.config(text=tr('Faltan identificadores locales del vínculo.'))
                    btn=ttk.Button(row,text=tr('Reparar vínculo'),command=lambda x=item,n=str(value):repair(x,n))
                elif value is None:
                    label.config(text=tr('Pendiente de configurar'))
                    btn=ttk.Button(row,text=tr('Vincular juego'),command=lambda x=item:link(x))
                else:
                    label.config(text=tr('El ID del juego no coincide. Revisá el perfil original.') if name else value)
                    if not retry.winfo_manager():retry.pack(side='right',before=heading_title)
                    continue
                btn.pack(side='right')
                btn.bind('<FocusIn>',reveal)
                controls_batch.append(btn)
            primary=ttk.Button(bar,text=tr('Restaurar seleccionados'),command=measured('restore',restore_selected),
                               state='disabled',style='Action.TButton')
            primary.pack(side='right',ipady=3)
            controls_batch.append(primary)
            all_new=ttk.Button(bar,text=tr('Seleccionar todos los listos'),command=select_all,
                               state='normal' if any(r[-1] for r in ready_rows) else 'disabled')
            all_new.pack(side='left')
            controls_batch.append(all_new)
        pane.grab_set()
        zip_job=True
        reload_library()
    def edit(original='',remote=None):
        return measured('configure' if original else 'add',lambda done:edit_game(original,remote))()
    def edit_game(original,remote):
        # Remote linking needs its own account-bound admission before editing.
        if remote is not None:
            raise ValueError(tr('Vincular juego')+' · '+tr('Drive no disponible. Las copias locales siguen funcionando.'))
        outcome='cancel'
        guard_idle()
        old=deepcopy(games.get(original,{}))
        if old:require_clear(old)
        if old.get('trial'): raise ValueError(tr('Terminá la prueba primero.'))
        if upload_job or login_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        if remote and any(g.get('account')==remote['account'] and g.get('game_key')==remote['game_id']
                          for g in games.values()):
            raise ValueError(tr('Este juego ya está vinculado en esta PC.'))
        def accept(name,g):
            nonlocal outcome
            outcome='error'
            guard_idle()
            if old:require_clear(old)
            g['game_key']=remote['game_id'] if remote else old.get('game_key') or g.get('key') or digest(name.strip().casefold().encode())
            g['game_name']=name
            g['game_id']=g['game_key']
            if 'account' in g:
                if connection and connection[1]['permissionId']!=g['account']:
                    raise ValueError(tr('Conectá la cuenta de Google original.'))
                folder=db.root_for(g['account'])
                if remote:
                    if (not connection or not folder or folder['id']!=remote['drive_root']
                            or g['account']!=remote['account'] or g['key']!=remote['game_id']):
                        raise ValueError(tr('La copia pertenece a otro juego. Revisá el destino.'))
                    # The normal history reader recovers interrupted restores. Linking must not.
                    from ubicaciones import journal,location_rows
                    original_rows=[(Path(r['path']),r['kind']) for r in location_rows(g)]
                    if any(os.path.lexists(p) for p in (restore_marker(Path(g['save'])),
                                                       journal(roots(g)),journal(original_rows))):
                        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
                    g['drive_folder']=remote['drive_folder']
                    g['drive_root']=folder['id']
                    g['drive_root_name']=folder['name']
                if not (folder or old.get('drive_root') or g.get('pending_default')):
                    choice=choose_cloud_root(for_game=True)
                    if not choice:raise ValueError(tr('Elegí primero la carpeta de Google Drive.'))
                    if choice=='default':g['pending_default']=True
                    else:folder=choice
                if not remote and folder and folder['id']!=old.get('drive_root'):
                    if old.get('pending_upload') and old.get('drive_root'):
                        raise ValueError(tr('Completá las copias pendientes antes de cambiar el destino o el modo.'))
                    if old and not msg.askyesno('SavePhoenix',
                        tr('¿Usar esta carpeta de Drive para este juego? Las copias anteriores no se borran.')):
                        raise ValueError(tr('Se conservó la configuración anterior.'))
                    g['drive_root']=folder['id']
                    g['drive_root_name']=folder['name']
                    g.pop('drive_folder',None)
                    g.pop('synced_id',None)
                    if g.get('id'):g['pending_upload']=True
                if not remote and not g.get('drive_folder'):
                    g['folder_pending']=True
            else:
                for field in ('folder_pending','pending_default','drive_linked'):g.pop(field,None)
                g.pop('drive_root',None)
                g.pop('drive_root_name',None)
                g.pop('drive_folder',None)
            if upload_job or login_job:
                raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            if old.get('external',{}).get('pending') and (g['cloud']!=old['cloud'] or layout(g)!=layout(old)):
                raise ValueError(tr('Primero completá o desactivá la copia externa.'))
            if old.get('pending_backup') and (g['save']!=old['save'] or roots(g)!=roots(old) or g['cloud']!=old['cloud']):
                raise ValueError(tr('Primero respaldá el progreso pendiente.'))
            if not g.get('observe'):g.pop('pending_backup',None)
            validate_profile(name,g,{k:v for k,v in games.items() if k!=original})
            if original and name!=original:raise ValueError(tr('Se conservó la configuración anterior.'))
            try:edit_session.commit(name,g,kind='edit' if original else 'add')
            except (ValueError,OSError,sqlite3.Error):
                raise ValueError(tr('Lote detenido. Cerrá SavePhoenix y volvé a abrirlo para revisar los perfiles.')) from None
            games[name]=g
            outcome='ok'
            pick.choose(name)
            if not add_btn.winfo_manager():
                add_btn.pack(fill='x',pady=3,before=game_only[0])
            present_game()
            retry_upload.pop(name,None)
            notices.pop(name,None)
            status.config(text=tr('Configuración guardada.') if original or remote else
                          tr('Juego agregado. ¿Tenés copias anteriores? Abrí Copias en Drive o Revisar historial USB.') +
                          (' '+tr('Restaurar puede reemplazar tu progreso. Requiere una copia previa y tu confirmación.')
                           if len(games)==1 else ''))
            if g.get('folder_pending'):
                retry_folder.pop(name,None)
                root.after(1,prepare_pending)
            if remote:refresh()
        initial=old or {'device':alias}
        if remote:
            initial.update(account=remote['account'],game_key=remote['game_id'],
                           game_name=remote['name'],drive_folder=remote['drive_folder'])
        exes=tuple(observed())
        def search_guard():
            if active:raise ValueError()
            guard_processes(exes)
        arcade.editor(root,original,initial,connection,accept,background,search_guard)
        return outcome
    def category_label(kind):
        return tr('Aplicación') if kind=='application' else tr('Archivos/documentos')
    def warning():
        return tr('Cerrá la aplicación antes de continuar. El ZIP no está cifrado. Revisá los datos, el filtro puede omitir información privada.')
    def existing_save(done,applying=False):
        g=game()
        guard_closed(g)
        kind=import_kind(g)
        if applying:return manual_job(pick.get(),g,'apply_import',done=done)
        choose=fd.askdirectory if kind=='folder' else fd.askopenfilename
        source=choose(parent=root,title=tr('Partida existente en USB o disco local'))
        if not source:return 'cancel'
        return manual_job(pick.get(),g,'stage_import',Path(source),done)

    def manual_job(name,profile,action,archive=None,done=metricas.noop,source_pin=None):
        nonlocal zip_job
        from copy import deepcopy
        if zip_job or login_job or upload_job is not None or active:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        # The worker replaces the base index, never mutates its contents.
        g=profile.copy()
        others={n:{k:deepcopy(v[k]) for k in ('save','locations','cloud','mirror') if k in v}
                for n,v in games.items() if n!=name}
        exes=tuple(observed())
        path,cache=Path(g['save']),Path(g['cloud'])
        previous=status.cget('text')
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        def release(result='cancel'):
            done(result)
            nonlocal zip_job
            zip_job=False
            for w,state in states:w.config(state=state)
        def fail(exc):
            if tx:tx.reflect(games[name])
            release('error')
            if recovery_pending(games[name]):refresh()
            text=str(exc) if type(exc) is ValueError else tr('Operación interrumpida. Revisá el historial antes de jugar.')
            status.config(text=name+' · '+text)
            msg.showerror('SavePhoenix',name+' · '+text,parent=root)
        def guard():
            guard_processes(exes)
            if source_pin:source_pin.verify(archive,profile=g)
            # restore_set owns a journal during its own transaction.
            if action in ('save','stage_import'):require_clear(g)
            if action=='apply_import' and g.get('exe'):verify_game_closed(g)
        tx=admit('import' if action=='apply_import' else 'history') if action in ('restore','apply_import') else None
        def destinations():
            validate_roots(g)
            result=[]
            for p in (path.parent,path,cache):
                if os.path.lexists(p):
                    check(p)
                    stat=p.stat()
                    result.append((p.resolve(),stat.st_dev,stat.st_ino))
                else:result.append(None)
            return result
        def completed(value=None):
            # A display error must not discard a successfully committed restore.
            try:
                return value,local_inventory(g)
            except Exception as exc:return value,exc.with_traceback(None)
        def prepare():
            guard()
            validate_profile(name,g,others)
            if action=='save':
                backup(g,guard=guard)
            elif action=='restore':
                heads,nodes=graph(g)
                if len(heads)>1:raise ValueError(tr('Hay versiones en conflicto. Revisá el historial y elegí cuál seguir.'))
                if archive.parent!=cache or archive.name not in nodes:raise ValueError(tr('Historial inválido.'))
                snapshot=(destinations(),local_files(g),hash_file(archive),nodes)
                return snapshot,preview(g,archive,source_pin)
            return completed()
        def apply(snapshot):
            validate_profile(name,g,others)
            if graph(g)[1]!=snapshot[3]:raise ValueError(tr('Historial inválido.'))
            def recheck():
                guard()
                check(archive)
                if (destinations()!=snapshot[0] or local_files(g)!=snapshot[1]
                        or hash_file(archive)!=snapshot[2]):
                    raise ValueError(tr('Falló la verificación.'))
            return completed(restore(g,archive,manual=True,require_closed=guard,precommit=recheck,source_pin=source_pin,transaction=tx))
        def finish(value):
            if isinstance(value,Exception):return fail(value)
            value,prepared=value
            try:
                require_clear(g)
                games[name]=g
                if not tx:save_settings()
                text=(tr('Carpeta anterior en ')+str(value) if action=='restore'
                      else tr('Copia local verificada o sin cambios. '))
            except Exception as exc:return fail(exc)
            release('ok')
            status.config(text=name+' · '+text)
            try:refresh(prepared=prepared)
            except Exception as exc:status.config(text=str(exc))
        def confirm(value):
            if isinstance(value,Exception):return fail(value)
            try:
                snapshot,summary=value
                prompt=warning()+'\n'+summary+'\n'+tr('Se sustituirán las ubicaciones configuradas desde {folder} con {copy}. Se conservará el estado anterior.').format(folder=path,copy=archive.name)
                if not msg.askyesno(tr('Restaurar'),prompt,parent=root):
                    release()
                    status.config(text=previous)
                    return
                status.config(text=tr('Restaurando…')+' · '+name)
                background(lambda:apply(snapshot),finish)
            except Exception as exc:fail(exc)
        description=None
        def select_import(choices):
            if isinstance(choices,Exception):return fail(choices)
            if not choices:return fail(ValueError(tr('Primero importá una partida desde USB o disco local.')))
            try:
                panel=tk.Toplevel(root)
                panel.configure(bg=arcade.BG)
                status.config(text=name+' · '+tr('Restaurar importada'))
                panel.title(tr('Restaurar importada'))
                panel.transient(root)
                ttk.Label(panel,text=name+' · '+tr('Historial · hora local')).pack(pady=8)
                body=ttk.Frame(panel)
                body.pack(fill='both',expand=True,padx=12)
                listing=tk.Listbox(body,width=70,height=min(8,len(choices)),exportselection=False,
                                   bg=arcade.PANEL,fg=arcade.TEXT,selectbackground='#584fa8')
                scroll=ttk.Scrollbar(body,command=listing.yview)
                listing.config(yscrollcommand=scroll.set)
                scroll.pack(side='right',fill='y')
                listing.pack(fill='both',expand=True)
                for _,_,label in choices:listing.insert('end',label)
                def cancel(event=None):
                    panel.destroy()
                    release()
                    status.config(text=previous)
                def review():
                    nonlocal archive,description
                    if not listing.curselection():return
                    _,archive,description=choices[listing.curselection()[0]]
                    panel.destroy()
                    try:background(lambda:import_preview(g,archive,True,others,guard),confirm_import)
                    except Exception as exc:fail(exc)
                buttons=ttk.Frame(panel)
                buttons.pack(pady=10)
                ttk.Button(buttons,text=tr('Cancelar'),command=cancel).pack(side='left')
                next_btn=ttk.Button(buttons,text=tr('Revisar copia'),state='disabled',command=review)
                next_btn.pack(side='left')
                listing.bind('<<ListboxSelect>>',lambda e:next_btn.config(state='normal' if listing.curselection() else 'disabled'))
                panel.protocol('WM_DELETE_WINDOW',cancel)
                panel.bind('<Escape>',cancel)
                panel.grab_set()
                listing.focus_set()
            except Exception as exc:fail(exc)
        def confirm_import(value):
            if isinstance(value,Exception):return fail(value)
            try:
                before,files=value[:2]
                summary=tr('{count} archivos · {add} nuevos · {change} cambios · {remove} retirados').format(
                    count=len(files),add=len(files.keys()-before.keys()),remove=len(before.keys()-files.keys()),
                    change=sum(files[k]!=before[k] for k in files.keys()&before.keys()))
                prompt=tr('Origen: {source}\nDestino al restaurar: {dest}\nCopias locales: {store}').format(
                    source=description or archive,dest=path,store=tr('Restaurar importada'))
                question=(tr('¿Reemplazar la partida completa? Se guardará una copia previa si hay progreso.')
                          if applying else tr('¿Guardar solo una copia local sin cifrar? No se restaura ni se sincroniza.'))
                if value[-1]:
                    question=tr('Hay datos ZIP. Continuá solo si confirmás que son partidas nativas del juego. Se conservarán sin extraer.')+'\n'+question
                if not msg.askyesno('SavePhoenix',name+'\n'+prompt+'\n'+summary+'\n'+tr('Confirmá que el juego está cerrado.')+'\n'+question,parent=root):
                    release()
                    status.config(text=previous)
                    return
                status.config(text=tr('Restaurando…') if applying else tr('Importando…'))
                background(lambda:import_existing(g,archive,applying,others,guard,value,tx),finish_import)
            except Exception as exc:fail(exc)
        def finish_import(value):
            if isinstance(value,Exception):return fail(value)
            try:
                require_clear(g)
                if applying:
                    games[name]['manual_restore']=True
                    ready.pop(name,None)
                    apply_btn.pack_forget()
                    text=tr('Partida restaurada. Usá Respaldar ahora para agregarla al historial.')
                else:
                    text=tr('Copia local verificada. Para aplicarla usá Restaurar importada.')
                release('ok')
                status.config(text=name+' · '+text)
                msg.showinfo(name,text,parent=root)
            except Exception as exc:fail(exc)
        zip_job=True
        try:
            for w,_ in states:w.config(state='disabled')
            if action in ('stage_import','apply_import'):
                applying=action=='apply_import'
                status.config(text=tr('Verificando respaldos…')+' · '+name)
                if applying:background(lambda:import_choices(g),select_import)
                else:background(lambda:import_preview(g,archive,False,others,guard),confirm_import)
                return 'pending'
            if action!='restore':
                prompt=tr('Local   {save}\nCopias   {cloud}').format(**g)+'\n'+warning()
                if not msg.askyesno(category_label(g['category']),prompt,parent=root):
                    release()
                    return 'cancel'
            status.config(text=(tr('Respaldando…') if action=='save' else tr('Verificando respaldos…'))+' · '+name)
            background(prepare,confirm if action=='restore' else finish)
            return 'pending'
        except Exception:
            release('error')
            raise
    def apply():
        context=inventory_context
        g=game()
        guard_restore(g)
        expected=ready.get(pick.get())
        if not expected:raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
        pin=checked_row(g,Path(g['cloud'])/expected,context)
        if not g.get('exe') and not msg.askyesno('SavePhoenix',tr('No hay ejecutable configurado. ¿Confirmás que el juego está cerrado?')):return 'cancel'
        checked_row(g,pin.path,context)
        pin.verify()
        old=apply_ready(g,expected,lambda:guard_restore(g),source_pin=pin,transaction=admit())
        status.config(text=tr('Carpeta anterior en ')+str(old))
        return 'ok'
    def report():
        guard_idle()
        g=games.get(pick.get(),{})
        if g:
            if g.get('pending_backup'):diagnostico.record('respaldo_pendiente')
            if g.get('pending_upload'):diagnostico.record('subida_pendiente')
            if g.get('account') and not connection:
                diagnostico.record('sin_conexion' if nube.credentials_path().is_file() else 'credenciales_no_disponibles')
            if g.get('exe') and not Path(g['exe']).is_file():diagnostico.record('ejecutable_no_detectado')
            try:
                if 'base' in g and local_files(g)!=g['base']:diagnostico.record('cambios_locales')
            except (OSError,ValueError):
                diagnostico.record('error_lectura')
        report_ui.open_report(root,app_version,metrics,profiles=games.values())
    def local_backup_action(done):
        from recovery_protocol import operations
        name=pick.get()
        view=operations.inspect(db,name)
        if not view.operation:
            if not view.fingerprint or backup_btn.cget('text')==tr('Revisar respaldo'):
                status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
                return 'error'
            return start_local_backup(name,done,fresh_only=True)
        observed=games[name].get('pending_backup') is True
        phase='r2-prepared' if view.prepared_version else 'r2-reserved'
        if view.reasons!=({phase,'pending-backup'} if observed else {phase}):
            status.config(text=tr('Respaldo incompleto. Conservá la carpeta y pedí ayuda antes de continuar.')+' '+games[name]['cloud'])
            return 'error'
        return start_local_backup(name,done,observed_backup=observed,reviewed=view)

    def start_local_backup(name,done,*,observed_backup=False,complete=False,fresh_only=False,reviewed=None):
        nonlocal zip_job,local_request,stage_pin
        from dataclasses import replace
        if type(complete) is not bool or (complete and observed_backup is not True):return 'error'
        if edit_session.waiting:
            if name in edit_session.waiting:observed_proofs.pop(name,None)
            return 'cancel'
        g=games.get(name)
        review=tr('Lote detenido. Cerrá SavePhoenix y volvé a abrirlo para revisar los perfiles.')
        if (active or zip_job or login_job or upload_job is not None or closing_window
                or root.grab_current() or watcher and watcher.waiting):
            status.config(text=tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            return 'cancel'
        if name in edit_session.conflicts or name in edit_session.unconfirmed:
            observed_proofs.pop(name,None)
            return 'error'
        if g and canonical_row(g)!=canonical_row(edit_session.model.get(name)):
            observed_proofs.pop(name,None)
            edit_session.conflicts.add(name)
            status.config(text=review)
            return 'error'
        if (not g or manual_data(g) or g.get('trial') or g.get('mode')=='off'
                or type(observed_backup) is not bool or g.get('pending_backup',False) is not observed_backup
                or recovery_pending(g) or 'account' in g or any(g.get(k) for k in
                    ('mirror','external','drive_root','drive_folder','pending_upload'))):
            status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
            return 'error'
        if observed_backup:
            since=quiet_since.get(g.get('exe'))
            if (g.get('observe') is not True or not watcher or since is None
                    or time.monotonic()<max(since+watcher.quiet_seconds,retry_backup.get(name,0))):
                if reviewed:status.config(text=tr('Esperá a que el juego esté cerrado y volvé a intentar.'))
                return 'cancel'
        if not supported or not g.get('exe') or history_lock(g)[1]:
            observed_proofs.pop(name,None)
            if observed_backup:quiet_since.pop(g.get('exe'),None)
            status.config(text=tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
            return 'error'
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        def release():
            nonlocal zip_job,local_request
            local_request=None
            zip_job=False
            for w,state in states:w.config(state=state)
        def reservation_flow():
            from recovery_protocol import empty_backup as empty
            cancelled=stage_pin.cancelled
            pins=canonical_row(edit_session.pins[name])
            guard=dispatch._closed_guard(db,before,g['exe'],image,pins,cancelled)
            pool=ThreadPoolExecutor(max_workers=1)
            def current(expected):
                if (cancelled.is_set() or edit_session.waiting or pick.get()!=name
                        or games.get(name) is not g or canonical_row(g)!=before.row_json
                        or history_lock(g)[1] or guard() is not True or edit_session.backup_request(name)!=before
                        or operations.inspect(db,name)!=expected):raise ValueError()
            def finish(result,text):
                nonlocal stage_pin
                pool.shutdown(wait=False)
                stage_pin=None
                release()
                # Resolving a reservation never counts as a successful backup.
                done('error' if result=='error' else 'cancel')
                status.config(text=name+' · '+text)
                if result=='resolved':
                    try:refresh()
                    except Exception:status.config(text=review)
            def receive(future,choice=None):
                if not future.done():
                    root.after(40,receive,future,choice)
                    return
                try:
                    result=future.result()
                    if choice is None:
                        current(reviewed)
                        partial=isinstance(result,empty.PartialReview)
                        prompt=tr('Quedó un archivo incompleto. No sirve para restaurar. ¿Conservarlo en su lugar y permitir otro respaldo?' if partial else
                                  'El respaldo se interrumpió antes de crear archivos. ¿Cancelar la reserva sin cambiar la partida?')
                        path=result.path if partial else result.cache
                        consent=msg.askyesno(tr('Revisar respaldo'),f'{name}\n{path}\n\n{prompt}',parent=root,default='no')
                        if consent is not True:
                            finish('cancel',tr('Sin cambios. El respaldo sigue interrumpido.'))
                            return
                        current(reviewed)
                        job=pool.submit(dispatch.resolve_reservation,db,before,reviewed,guard,result,consent=consent)
                        root.after(40,receive,job,result)
                        return
                    # recorded() verifies the receipt, not the absence of a new reservation.
                    key=empty.b.EMPTY+choice.operation
                    with empty.archive._reader(db) as conn:
                        raw=empty.b._raw(conn,key)
                        if raw is None or empty.recorded(db,choice) is not True:raise ValueError()
                        revision=operations._revision(conn)
                        current(result)
                        if empty.b._raw(conn,key)!=raw or operations._revision(conn)!=revision:raise ValueError()
                except Exception:
                    edit_session.conflicts.add(name)
                    finish('error',tr('No se pudo confirmar el resultado. Reiniciá SavePhoenix y revisá el historial.'))
                    return
                finish('resolved',tr('Interrupción resuelta. No se creó ninguna copia nueva.'))
            status.config(text=tr('Verificando respaldos…')+' · '+name)
            root.after(40,receive,pool.submit(dispatch.review_reservation,db,before,reviewed,guard))
            return 'pending'
        def poll():
            nonlocal view_pending
            if not future.done():
                root.after(40,poll)
                return
            # Consume and adopt in one UI turn. Never retry on an uncertain ACK.
            try:
                receipt=dispatcher.finish(request,future)
                if games.get(name) is not g or canonical_row(g)!=request.row_json:raise ValueError()
                if request.observed is not observed_backup or (receipt.outcome=='completed')!=complete:raise ValueError()
                if reviewed and (receipt.outcome!='reconciled' or receipt.version!=reviewed.prepared_version):raise ValueError()
                edit_session.adopt_backup(name,receipt,ticket=request.ticket)
                games[name]=deepcopy(edit_session.model[name])
                if observed_backup and not complete and not reviewed:
                    ticket=replace(request.ticket,generation=edit_session.generation[name])
                    observed_proofs[name]=(ticket,receipt.row_json)
            except Exception:
                edit_session.conflicts.add(name)
                done('error')
                release()
                status.config(text=name+' · '+review)
                return
            done('ok')
            release()
            success=tr('Copia local verificada o sin cambios. ')
            if complete:
                success={'es':'Respaldo verificado y finalizado','en':'Backup verified and completed',
                         'pt':'Backup verificado e concluído','fr':'Sauvegarde vérifiée et terminée',
                         'de':'Sicherung geprüft und abgeschlossen','zh-CN':'备份已验证并完成',
                         'ja':'バックアップの検証と処理が完了しました'}[idiomas.current]
            elif observed_backup:
                success={
                    'es':'Respaldo verificado · finalización pendiente',
                    'en':'Backup verified · completion pending',
                    'pt':'Backup verificado · finalização pendente',
                    'fr':'Sauvegarde vérifiée · finalisation en attente',
                    'de':'Sicherung geprüft · Abschluss ausstehend',
                    'zh-CN':'备份已验证 · 等待完成',
                    'ja':'バックアップ検証済み · 完了処理待ち',
                }[idiomas.current]
            if reviewed:
                success=tr('Copia recuperada. Los avances posteriores necesitan otro respaldo.')
            if complete and g.get('drive_on_close'):
                if not edit_session.waiting and pick.get()==name:
                    try:refresh()
                    except Exception:view_pending=True
                elif edit_session.waiting:view_pending=True
                try:copy_drive((name,receipt,archives,auto_link))
                except Exception:status.config(text=name+' · '+tr('Respaldo local confirmado. Copia en Drive sin confirmar.'))
                return
            if edit_session.waiting or pick.get()!=name:
                status.config(text=name+' · '+success)
                if not edit_session.waiting:return
                view_pending=True
                return
            if pick.get()==name:
                status.config(text=success)
                try:refresh()
                except Exception:status.config(text=review)
        auto_link=connection
        archives=None
        if complete and g.get('drive_on_close'):
            try:
                from recovery_protocol import lineage
                archives=lineage._inventory(Path(g['cloud']))
            except Exception:pass  # Drive must never prevent local completion.
        proof=observed_proofs.pop(name,None)
        if complete and proof is None:return 'cancel'
        zip_job=True
        try:
            if complete and proof!=(edit_session.backup_ticket(name),canonical_row(g)):raise ValueError()
            for w,_ in states:w.config(state='disabled')
            if reviewed:
                from types import SimpleNamespace
                from recovery_protocol import operations,dispatch
                before=edit_session.backup_request(name)
                image=dispatch._image(g['exe'])
                if before.row_json!=canonical_row(g) or operations.inspect(db,name)!=reviewed:raise ValueError()
                stage_pin=SimpleNamespace(cancelled=threading.Event())
                if not reviewed.prepared_version:return reservation_flow()
                try:
                    prompt=tr('¿Verificar y registrar esta copia interrumpida? La partida actual no se modifica ni se incluye.')
                    if msg.askyesno(tr('Revisar respaldo'),f"{name}\n{reviewed.prepared_version}\n{g['cloud']}\n\n{prompt}",
                                    parent=root,default='no') is not True:
                        release()
                        return 'cancel'
                    if (stage_pin.cancelled.is_set() or edit_session.waiting or pick.get()!=name
                            or history_lock(g)[1] or dispatch._image(g['exe'])!=image or games.get(name) is not g
                            or canonical_row(g)!=before.row_json or edit_session.backup_request(name)!=before
                            or operations.inspect(db,name)!=reviewed):raise ValueError()
                finally:stage_pin=None
            status.config(text=tr('Verificando respaldos…')+' · '+name)
            pool=ThreadPoolExecutor(max_workers=1)
            try:
                request,future=dispatcher.submit(pool,edit_session,name,complete=complete,fresh_only=fresh_only,reviewed=reviewed)
                local_request=request
            finally:pool.shutdown(wait=False)
        except Exception:
            stage_pin=None
            edit_session.conflicts.add(name)
            release()
            status.config(text=review)
            return 'error'
        root.after(40,poll)
        return 'pending'

    def save(closing=False,done=metricas.noop):
        if game().get('trial'):
            status.config(text=tr('Prueba activa. El respaldo inicial sigue protegido. Terminá la prueba para guardar los cambios.'))
            return 'error'
        g=game()
        enabled(g)
        if manual_data(g):return manual_job(pick.get(),g,'save',done=done)
        if not closing and not g.get('exe'):
            if not msg.askokcancel(tr('Respaldar ahora'),tr('Sin ejecutable no se puede comprobar el cierre. Cerrá el juego antes de continuar.')):
                return 'cancel'
            enabled(g)
        if closing:backup_on_close(g,guard_idle)
        else:backup(g,guard=guard_idle)
        require_clear(g)
        g.pop('pending_backup',None)
        retry_upload.pop(pick.get(),None)
        save_settings()
        status.config(text=tr('Copia local verificada · sincronización pendiente') if g.get('pending_upload')
                      else tr('Copia local verificada o sin cambios. '))
        return 'ok'
    def configure_external():
        nonlocal zip_job
        g=game()
        guard_idle()
        if upload_job or login_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        zip_job=True
        try:
            if g.get('external'):
                if msg.askyesno('SavePhoenix',tr('¿Desactivar la copia externa y olvidar los envíos pendientes? Se conservan los archivos.')):
                    g.pop('external')
                return
            if not supported or not hasattr(os,'listvolumes'):
                raise ValueError(tr('La copia externa requiere Windows y Python 3.12 o superior.'))
            if not g.get('exe') or not (g.get('observe') or g.get('on_exit',True)):
                raise ValueError(tr('Elegí el ejecutable y activá el respaldo al cerrar.'))
            folder=fd.askdirectory(parent=root,title=tr('Copia externa al cerrar'),mustexist=True)
            if not folder:return
            try:
                binding=intercambio.bind_external(Path(folder))
            except (OSError,ValueError):
                raise ValueError(tr('No se pudo verificar el volumen y la carpeta.'))
            validate_external_folder(Path(folder),games.values())
            if msg.askyesno('SavePhoenix',tr('¿Copiar los respaldos de {game} al cerrar en {folder}?').format(game=pick.get(),folder=folder)):
                g['external']=binding
                retry_external.pop(pick.get(),None)
        finally:
            zip_job=False
    def drive_library():
        nonlocal zip_job,stage_pin
        from types import SimpleNamespace
        from recovery_protocol import drive_review,operations
        from recovery_protocol.classifier import require
        if active or zip_job or login_job or upload_job is not None or closing_window or root.grab_current():return
        name=pick.get()
        link=connection
        if name not in games:return status.config(text=tr('Agregá un juego primero.'))
        if not link:return status.config(text=tr('Usuario actual')+' → '+tr('Conectar con Google'))
        failure=tr('No se pudo consultar Drive. Revisá la conexión y volvé a intentar.')
        try:
            request=edit_session.backup_request(name)
            client,user=link
            uid=drive_folders._id(user['permissionId'])
            require(request.ticket.owner[0]==(uid,))
            targets=[r for r in request.ticket.owner[1] if r[0]==uid]
            if not targets:return status.config(text=tr('Usuario actual')+' → '+tr('Configurar carpeta de Drive'))
            (_,folder,title),=targets
            gate=operations.inspect(db,name)
            require(gate.allows('transfer'))
            key=games[name]['game_key']
        except Exception:
            return status.config(text=failure)
        stop=threading.Event()
        def same_session():
            return (connection is link and link[0] is client and link[1] is user
                    and user.get('permissionId')==uid)
        def valid():
            return not stop.is_set() and same_session()
        def check_context():
            require(same_session() and not edit_session.waiting and pick.get()==name
                    and request==edit_session.backup_request(name) and canonical_row(games[name])==request.row_json
                    and operations.inspect(db,name)==gate)
        def current():
            require(valid())
            check_context()
        try:current()
        except Exception:return status.config(text=failure)
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        zip_job=True
        stage_pin=SimpleNamespace(cancelled=stop)
        panel=None
        issued=None
        busy=True
        cancelled=False
        def cancel():
            nonlocal cancelled
            cancelled=True
            stop.set()
            if busy:
                hint.config(text=tr('Cancelando…'))
            else:release(tr('Cancelado'))
        def release(text,adopt=None):
            nonlocal zip_job,stage_pin
            if not stage_pin or stage_pin.cancelled is not stop:return
            if panel and panel.winfo_exists():panel.destroy()
            for w,state in states:w.config(state=state)
            try:
                if adopt:adopt()
            except Exception:
                text=tr('Importación sin confirmar. Revisá el historial antes de volver a intentarlo.')
            finally:
                stop.set()
                stage_pin=None
                zip_job=False
            transfer_selection()
            status.config(text=text)
        def read():
            nonlocal issued
            issued=drive_review.review(db,gate,link,guard=valid)
            return issued
        from recovery_protocol import drive_catalog,drive_eligibility,drive_stage
        catalog=None
        def search():
            nonlocal busy
            if busy:return
            try:
                current()
                busy=True
                select.config(state='disabled')
                hint.config(text=tr('Consultando Drive…'))
                def discover():
                    nonlocal catalog
                    catalog=drive_catalog.discover(db,link,guard=valid)
                    return catalog
                background(discover,lambda result:finish(issued,result))
            except Exception:release(failure)
        def finish(inv,remote=False):
            nonlocal busy
            busy=False
            if cancelled:return release(tr('Cancelado'))
            if not stage_pin or stage_pin.cancelled is not stop:return
            try:
                current()
                require(type(inv) is drive_review.Inventory and inv is issued and inv.client() is client
                        and inv[:5]==(gate,uid,folder,title,key))
                if not inv.versions and remote is False:
                    g=games[name]
                    empty=tr('No hay copias de este juego en Drive.')
                    if (inv.folder or g.get('id') or g.get('base') or any(Path(g['cloud']).iterdir())):
                        return release(empty)
                    box.pack_forget()
                    hint.config(text=empty)
                    select.config(text=tr('Buscar otras bibliotecas'),state='normal',command=search)
                    return
                choices=None
                if remote is not False:
                    require(type(remote) is drive_catalog.Catalog and remote is catalog and remote.client() is client
                            and remote.context==drive_catalog._context(db,uid) and remote.context[3:]==(uid,folder,title)
                            and all(lib.game_key!=key for lib in remote.libraries))
                    choices=[(lib,v) for lib in remote.libraries for v in reversed(lib.versions)]
                    current()
                    if not choices:return release(tr('No hay copias de este juego en Drive.'))
                    box.pack(before=back,fill='both',expand=True,padx=12,pady=8)
                    select.config(text=tr('Descargar y revisar'))
                    items=[v for lib,v in choices]
                else:items=inv.versions[::-1]
                for i,v in enumerate(items,1):
                    date=datetime.datetime.strptime(v.name[3:18],'%Y%m%d-%H%M%S')
                    if choices:
                        code=choices[i-1][0].game_key[:16]
                        listing.config(width=62)
                        listing.insert('end',f'{i} · {code} · {date:%d/%m/%Y %H:%M:%S} · {v.size:,} B')
                    else:listing.insert('end',f'{i} · {date:%d/%m/%Y  %H:%M:%S} · {v.size:,} B')
                rendered=listing.get(0,'end')
                listing.focus_set()
                hint.config(text=tr('Elegí una versión. Las fechas provienen del nombre de la copia.')+'\n'+tr('Se descargarán temporalmente esta copia y sus anteriores necesarias.'))
                if choices:
                    hint.config(text=tr('Bibliotecas sin título verificado. Elegí por código y fecha.')+'\n'+hint.cget('text'))
                def choose():
                    nonlocal busy
                    if busy:return
                    try:
                        current()
                        index,=listing.curselection()
                        item=items[index]
                        select.config(state='disabled')
                        listing.config(state='disabled')
                        from recovery_protocol import drive_plan,lineage,portable
                        require(listing.get(0,'end')==rendered)
                        label=rendered[index]
                        cache=Path(games[name]['cloud'])
                        pin=portable.destination(cache)
                        local=lineage._inventory(cache)
                        hint.config(text=tr('Descargando y verificando…'))
                        busy=True
                        issued_plan=receipt=None
                        if choices:
                            lib,version=choices[index]
                            def download_other():
                                nonlocal issued_plan,receipt
                                issued_plan=drive_eligibility.plan(db,gate,link,remote,lib,version,guard=valid)
                                require(type(issued_plan) is drive_eligibility.Plan and not local
                                        and portable.destination(cache)==pin and issued_plan.library==lib and issued_plan.version==item and issued_plan.view==gate
                                        and issued_plan.local_key==key and issued_plan.cache==str(cache)
                                        and issued_plan.catalog==remote)
                                receipt=drive_stage.download_catalog(db,issued_plan,link,guard=valid)
                                require(type(receipt) is drive_stage.CatalogReceipt and receipt.plan is issued_plan
                                        and receipt.recheck(db,link,guard=valid) is True)
                                return receipt
                            def reviewed(result):
                                nonlocal busy
                                if cancelled:return release(tr('Cancelado'))
                                if not stage_pin or stage_pin.cancelled is not stop:return
                                error=tr('No se pudo verificar la descarga. Revisá Drive y volvé a intentar.')
                                try:
                                    require(result is receipt and type(result) is drive_stage.CatalogReceipt
                                            and result.plan is issued_plan and result.parts[0].version==item)
                                    def checked():
                                        current()
                                        require(listing.curselection()==(index,) and listing.get(0,'end')==rendered
                                                and choices[index]==(lib,item) and stage_pin and stage_pin.cancelled is stop)
                                        drive_stage._isolated(db,result.folder,result.pin,name)
                                        drive_stage._members(result.folder,result.pin,{
                                            drive_stage._path(result.folder,i):part.stamp for i,part in enumerate(result.parts)})
                                        drive_stage._CatalogSource(issued_plan).finish(db,valid)
                                        current()
                                        require(result is receipt and result.plan is issued_plan
                                                and result.parts[0].version==item and choices[index]==(lib,item)
                                                and listing.curselection()==(index,) and listing.get(0,'end')==rendered
                                                and stage_pin and stage_pin.cancelled is stop)
                                    checked()
                                    busy=False
                                    box.pack_forget()
                                    select.pack_forget()
                                    summary=tr('Descarga verificada. Sin vincular, importar ni restaurar.')
                                    hint.config(text=summary+'\n'+label)
                                    details=tk.Text(panel,height=6,width=48,wrap='char')
                                    details.insert('end',item.name+'\n'+tr('Destinos locales')+'\n'+
                                                   '\n'.join(path for path,kind in issued_plan.destinations)+
                                                   '\n'+tr('Destino del historial')+'\n'+str(cache))
                                    details.config(state='disabled')
                                    details.pack(before=back,fill='both',expand=True,padx=12,pady=8)
                                    from recovery_protocol import drive_binding as binding
                                    choice=binding.Review(result,name,uid,folder,lib.folder,item.name,
                                                          lib.game_key,issued_plan.destinations,str(cache))
                                    description=details.get('1.0','end-1c')
                                    def associate():
                                        nonlocal busy
                                        if busy or not valid():return
                                        busy=True
                                        connect.config(state='disabled')
                                        uncertain=tr('Vínculo sin confirmar. Reiniciá y revisá Copias en Drive.')
                                        issued_binding=approved=None
                                        def consent(candidate):
                                            nonlocal approved
                                            require(approved is None and type(candidate) is binding.Review
                                                    and candidate.receipt is result and candidate==choice and valid())
                                            approved=candidate
                                            return True
                                        def apply():
                                            nonlocal issued_binding
                                            issued_binding=binding.bind(db,result,link,consent=consent,guard=valid)
                                            return issued_binding
                                        def bound(saved):
                                            if not stage_pin or stage_pin.cancelled is not stop:return
                                            try:
                                                if isinstance(saved,Exception) and not isinstance(saved,binding.UnconfirmedBinding):
                                                    if cancelled:
                                                        # Read-only preimage check. The operation guard stays cancelled.
                                                        drive_stage._CatalogSource(issued_plan).finish(db,same_session)
                                                        check_context()
                                                        return release(tr('Cancelado'))
                                                    current()
                                                    return release(failure)
                                                require(type(saved) is binding.Binding and saved is issued_binding
                                                        and approved is not None and saved.approved is approved
                                                        and approved==choice and approved.receipt is result)
                                                exact=dict(games[name],game_key=lib.game_key,game_id=lib.game_key)
                                                require(saved.row_json==canonical_row(exact))
                                                drive_stage._members(result.folder,result.pin,{
                                                    drive_stage._path(result.folder,i):part.stamp for i,part in enumerate(result.parts)})
                                                require(portable.destination(cache)==pin and not any(cache.iterdir())
                                                        and saved.view==operations.inspect(db,name) and saved.view.allows('transfer')
                                                        and edit_session._backup_ticket(name)==request.ticket
                                                        and canonical_row(games[name])==request.row_json
                                                        and not edit_session.waiting and pick.get()==name and valid()
                                                        and listing.curselection()==(index,) and listing.get(0,'end')==rendered)
                                                edit_session.accepted(name,exact,exact)
                                                games[name]=exact
                                                require(saved.view==operations.inspect(db,name)
                                                        and edit_session.backup_request(name).row_json==saved.row_json
                                                        and not edit_session.waiting and valid() and pick.get()==name
                                                        and listing.curselection()==(index,) and listing.get(0,'end')==rendered)
                                            except Exception:
                                                edit_session.conflicts.add(name)
                                                return release(uncertain)
                                            release(tr('Juego vinculado. Volvé a abrir Copias en Drive para elegir qué importar.'))
                                        try:
                                            checked()
                                            require(details.get('1.0','end-1c')==description)
                                            prompt='\n'.join((name,label,description,'',
                                                tr('¿Vincular esta biblioteca al juego local? Tu partida se conserva. No se importan ni restauran copias.')))
                                            answer=msg.askyesno(tr('Vincular a este juego'),prompt,parent=panel,default='no')
                                            if answer is not True or cancelled:return release(tr('Cancelado'))
                                            checked()
                                            require(details.get('1.0','end-1c')==description)
                                            hint.config(text=tr('Vinculando…'))
                                            back.config(text=tr('Cancelar'),command=cancel)
                                            panel.protocol('WM_DELETE_WINDOW',cancel)
                                            panel.bind('<Escape>',lambda e:cancel())
                                            background(apply,bound)
                                        except Exception:release(error)
                                    connect=ttk.Button(panel,text=tr('Vincular a este juego'),command=associate)
                                    connect.pack(side='right',padx=12,pady=8)
                                    def close():
                                        if busy:return cancel()
                                        try:checked()
                                        except Exception:return release(error)
                                        release(summary)
                                    back.config(text=tr('Cerrar'),command=close)
                                    panel.protocol('WM_DELETE_WINDOW',close)
                                    panel.bind('<Escape>',lambda e:close())
                                except Exception:release(error)
                            return background(download_other,reviewed)
                        def prepare():
                            nonlocal issued_plan,receipt
                            receipt=drive_stage.download(db,inv,link,item.name,guard=valid)
                            require(type(receipt) is drive_stage.Receipt and receipt.inventory is inv
                                    and receipt.selected==item.name and receipt.parts[0].version==item)
                            result=drive_plan.review(db,gate,link,receipt,item.name,guard=valid)
                            require(type(result) is drive_plan.Plan and result.receipt is receipt
                                    and result.cache==cache and result.pin==pin
                                    and result.local==tuple(sorted(local.items())))
                            require(result.recheck(db,gate,link,item.name,guard=valid) is True)
                            issued_plan=result
                            return result
                        def confirm(result):
                            nonlocal busy
                            if cancelled:return release(tr('Cancelado'))
                            if not stage_pin or stage_pin.cancelled is not stop:return
                            try:
                                require(type(result) is drive_plan.Plan and result is issued_plan
                                        and result.receipt is receipt and receipt.inventory is inv
                                        and receipt.selected==item.name and receipt.parts[0].version==item)
                                state={'new':'Historial local vacío.','compatible':'Historial compatible.',
                                       'existing':'Estas copias ya están en el historial.',
                                       'divergent':'El historial local tiene otras versiones. No se pueden combinar.',
                                       'conflict':'Las copias no coinciden. Revisá el historial local.'}[result.status]
                                count=len({p.version.name for p in receipt.parts}-{p.name for p in local})
                                def checked_download(expected=local):
                                    # Drive was observed by the worker. Only recheck local evidence on Tk.
                                    current()
                                    receipt._files()
                                    require(stage_pin and stage_pin.cancelled is stop and result is issued_plan
                                            and receipt.inventory is inv and receipt.selected==item.name
                                            and receipt.parts[0].version==item and items[index] is item
                                            and rendered[index]==label and portable.destination(cache)==pin
                                            and lineage._inventory(cache)==expected)
                                    current()
                                checked_download()
                                require(listing.curselection()==(index,) and listing.get(index)==label)
                                busy=False
                                box.destroy()
                                select.destroy()
                                hint.config(text='\n\n'.join((label,tr('Descarga verificada. Sin importar ni restaurar.'),
                                    tr(state),tr('Copias ausentes en este equipo')+f' · {count}',tr('Destino del historial')+'\n'+str(cache))))
                                def close():
                                    if busy:return
                                    try:
                                        checked_download()
                                    except Exception:
                                        return release(tr('No se pudo verificar la descarga. Revisá Drive y volvé a intentar.'))
                                    release(tr('Descarga verificada. Sin importar ni restaurar.'))
                                back.config(text=tr('Cerrar'),command=close)
                                panel.protocol('WM_DELETE_WINDOW',close)
                                panel.bind('<Escape>',lambda e:close())
                                if result.status in ('new','compatible'):
                                    def add_history():
                                        nonlocal busy
                                        if busy or not stage_pin or stage_pin.cancelled is not stop:return
                                        busy=True
                                        add.config(state='disabled')
                                        uncertain=tr('Importación sin confirmar. Revisá el historial antes de volver a intentarlo.')
                                        issued_import=None
                                        def publish():
                                            nonlocal issued_import
                                            saved=drive_plan.import_history(db,gate,link,result,item.name,
                                                consent=lambda candidate:candidate is result,guard=valid)
                                            require(type(saved) is drive_plan.ImportReceipt and saved.approved==result and saved.approved.receipt is receipt
                                                    and saved.recheck(db,gate,link,item.name,guard=valid) is True)
                                            issued_import=saved
                                            return saved
                                        def imported(saved):
                                            if not stage_pin or stage_pin.cancelled is not stop:return
                                            try:
                                                require(type(saved) is drive_plan.ImportReceipt and saved is issued_import
                                                        and saved.approved==result and saved.approved.receipt is receipt and result.receipt is receipt)
                                                published=dict(saved.local)
                                                require(len(published)==len(saved.local)
                                                        and set(published)=={cache/p.version.name for p in receipt.parts}
                                                        and all(published[p]==s for p,s in local.items()))
                                                checked_download(published)
                                                def adopt():
                                                    checked_download(published)
                                                    refresh()
                                                    checked_download(published)
                                                text=tr('Copias nuevas: {n} · Ya verificadas: {k}').format(n=count,k=len(local))
                                                release(text+' · '+tr('Elegí una versión en Historial para restaurarla.'),adopt)
                                            except Exception:release(uncertain)
                                        try:
                                            checked_download()
                                            require(count==len(result.missing)>0)
                                            prompt='\n'.join((name,label,item.name,str(cache),
                                                tr('Copias ausentes en este equipo')+f' · {count}','',
                                                tr('¿Añadir estas copias al historial? No reemplaza partidas activas ni las restaura.')))
                                            answer=msg.askyesno(tr('Añadir al historial'),prompt,parent=panel,default='no')
                                            if answer is not True:return release(tr('Cancelado'))
                                            checked_download()
                                            hint.config(text=tr('Importando…'))
                                            back.config(text=tr('Cancelar'),command=cancel)
                                            panel.protocol('WM_DELETE_WINDOW',cancel)
                                            panel.bind('<Escape>',lambda e:cancel())
                                            background(publish,imported)
                                        except Exception:release(uncertain)
                                    add=ttk.Button(panel,text=tr('Añadir al historial'),command=add_history)
                                    add.pack(side='right',padx=12,pady=8)
                            except Exception:release(tr('No se pudo verificar la descarga. Revisá Drive y volvé a intentar.'))
                        background(prepare,confirm)
                    except Exception:release(failure)
                select.config(command=choose)
                listing.bind('<<ListboxSelect>>',lambda e:select.config(state='normal'
                    if listing.curselection() and listing.cget('state')=='normal' else 'disabled'))
            except Exception:release(failure)
        try:
            for w,_ in states:w.config(state='disabled')
            panel=tk.Toplevel(root)
            panel.title(tr('Copias en Drive'))
            panel.transient(root)
            panel.protocol('WM_DELETE_WINDOW',cancel)
            panel.bind('<Escape>',lambda e:cancel())
            ttk.Label(panel,text=name,wraplength=420).pack(pady=6)
            hint=ttk.Label(panel,text=tr('Consultando Drive…'),wraplength=420)
            hint.pack(padx=12)
            box=ttk.Frame(panel)
            box.pack(fill='both',expand=True,padx=12,pady=8)
            listing=tk.Listbox(box,height=6,width=48,exportselection=False,font=('Consolas',-15))
            scroll=ttk.Scrollbar(box,command=listing.yview)
            listing.config(yscrollcommand=scroll.set)
            scroll.pack(side='right',fill='y')
            listing.pack(fill='both',expand=True)
            back=ttk.Button(panel,text=tr('Cancelar'),command=cancel)
            back.pack(side='left',padx=12,pady=8)
            select=ttk.Button(panel,text=tr('Descargar y revisar'),state='disabled')
            select.pack(side='right',padx=12,pady=8)
            panel.update_idletasks()
            panel.geometry(f'+{max(0,root.winfo_rootx()+(root.winfo_width()-panel.winfo_reqwidth())//2)}'
                           f'+{max(0,root.winfo_rooty()+(root.winfo_height()-panel.winfo_reqheight())//2)}')
            panel.grab_set()
            background(read,finish)
        except Exception:release(failure)

    def drive_scope(g,uid,folder):
        return digest(canonical_row([uid,folder,g['game_key'],g['cloud'],g['save'],g.get('locations'),g.get('exe')]).encode())

    def configure_close_drive():
        from recovery_protocol.classifier import require
        name=pick.get()
        g=game()
        guard_idle()
        link=connection
        request=edit_session.backup_request(name)
        require(request.row_json==canonical_row(g) and not request.observed)
        after=deepcopy(g)
        if 'drive_on_close' in g:
            prompt=tr('¿Desactivar la copia a Drive al cerrar este juego?')
            after.pop('drive_on_close')
        else:
            if not link:return status.config(text=tr('Usuario actual')+' → '+tr('Conectar con Google'))
            if not supported or not g.get('exe') or g.get('observe') is not True:
                return status.config(text=tr('Configurá la detección de cierre en Configurar juego.'))
            uid=drive_folders._id(link[1]['permissionId'])
            require(request.ticket.owner[0]==(uid,) and not manual_data(g) and not g.get('trial') and 'account' not in g)
            targets=[r for r in request.ticket.owner[1] if r[0]==uid]
            if not targets:return status.config(text=tr('Usuario actual')+' → '+tr('Configurar carpeta de Drive'))
            (_,folder,title),=targets
            prompt='\n'.join((link[1].get('emailAddress') or uid,title,folder,
                tr('¿Copiar a Drive el respaldo local y sus versiones anteriores necesarias al cerrar este juego?')))
            after['drive_on_close']=drive_scope(g,uid,folder)
        if msg.askyesno(tr('Drive al cerrar'),name+'\n'+prompt,parent=root,default='no') is not True:return
        guard_idle()
        require(not zip_job and not login_job and not edit_session.waiting and connection is link
                and name==pick.get() and request==edit_session.backup_request(name)
                and canonical_row(games[name])==request.row_json)
        if 'drive_on_close' in after:require(link[1]['permissionId']==uid)
        edit_session.commit(name,after,kind='update')
        games[name]=deepcopy(edit_session.model[name])
        refresh()

    def copy_drive(completed=None):
        nonlocal zip_job,stage_pin
        from recovery_protocol import dispatch,drive_export,lineage,operations
        from recovery_protocol.classifier import require
        if completed:
            from types import SimpleNamespace
            name,receipt,archives,original_link=completed
            status.config(text=name+' · '+tr('Respaldo local confirmado. Copia en Drive sin confirmar.'))
            if not connection or connection is not original_link or not archives or edit_session.waiting:return
        if active or zip_job or login_job or upload_job is not None or closing_window or root.grab_current():
            if completed:return
            return status.config(text=tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        if not completed:name=pick.get()
        link=connection
        choice=None if completed else versions.curselection()
        if name not in games:return status.config(text=tr('Agregá un juego primero.'))
        if not link:return status.config(text=tr('Usuario actual')+' → '+tr('Conectar con Google'))
        if not completed and not choice:return status.config(text=tr('Seleccioná una versión.'))
        g=games[name]
        raw=g.get('exe')
        if not raw:return status.config(text=tr('No encuentro el ejecutable. Elegilo de nuevo.'))
        failure=tr('No se pudo confirmar la copia. Revisá Drive y el historial local.')
        if completed:failure=name+' · '+tr('Respaldo local confirmado. Copia en Drive sin confirmar.')
        try:
            require(supported and not manual_data(g) and not g.get('trial') and g.get('mode')!='off')
            guard_restore(g)
            request=edit_session.backup_request(name)
            uid=drive_folders._id(link[1]['permissionId'])
            require(request.ticket.owner[0]==(uid,) and not request.observed and request.row_json==canonical_row(g))
            target=[r for r in request.ticket.owner[1] if r[0]==uid]
            if completed:require(target)
            if not target:return status.config(text=tr('Usuario actual')+' → '+tr('Configurar carpeta de Drive'))
            (_,folder,title),=target
            gate=operations.inspect(db,name)
            require(gate.allows('transfer') and not gate.excluded)
            if completed:
                require(receipt.outcome=='completed' and receipt.row_json==request.row_json
                        and receipt.version==g['id'] and g['drive_on_close']==drive_scope(g,uid,folder))
                path=Path(g['cloud'])/receipt.version
                local=archives
                require(path in local and lineage._inventory(path.parent)==local)
                pin=SimpleNamespace(cancelled=threading.Event())
            else:
                context=inventory_context
                path=rows[choice[0]]
                pin=checked_row(g,path,context)
                local=lineage._inventory(path.parent)
                require(set(local)==set(inventory_files) and all(_same_archive(st,p.stat()) for p,st in inventory_files.items()))
            closed_guard=dispatch._closed_guard(db,request,raw,dispatch._image(raw),
                                               canonical_row(edit_session.pins[name]),pin.cancelled)
            def valid():
                return (connection is link and link[1].get('permissionId')==uid
                        and closed_guard() and lineage._inventory(path.parent)==local)
            def current():
                if not completed:
                    require(pick.get()==name and versions.curselection()==choice
                            and rows[choice[0]]==path and checked_row(g,path,context)==pin)
                require(not edit_session.waiting and games.get(name) is g
                        and request==edit_session.backup_request(name) and canonical_row(g)==request.row_json
                        and operations.inspect(db,name)==gate and valid())
            current()
        except Exception:
            status.config(text=failure)
            return
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        zip_job=True
        stage_pin=pin
        issued=None
        def release(text):
            nonlocal zip_job,stage_pin
            stage_pin=None
            zip_job=False
            for w,state in states:w.config(state=state)
            transfer_selection()
            status.config(text=text)
        def send():
            nonlocal issued
            issued=drive_export.export_history(db,gate,link,guard=valid,selected=path.name)
            require(valid())
            return issued
        def finish(result):
            try:
                require(type(result) is drive_export.CopyReceipt and result is issued
                        and result[:5]==(gate,uid,folder,path.name,local[path]))
                result.recheck(db,g['game_key'])
                current()
            except Exception:
                release(failure)
                return
            release((name+' · ' if completed else '')+tr('Copia verificada en Drive.')+' '+path.name)
        try:
            for w,_ in states:w.config(state='disabled')
            if not completed:
                prompt='\n'.join((name,path.name,link[1].get('emailAddress') or uid,title,folder,'',
                                  tr('¿Copiar esta versión y las anteriores necesarias para reconstruir su historial?')))
                if msg.askyesno(tr('Copiar a Drive'),prompt,parent=root,default='no') is not True:
                    release(tr('Cancelado'))
                    return
            current()
            status.config(text=tr('Verificando respaldos…'))
            background(send,finish)
        except Exception:release(failure)

    def export_history(review=False):
        nonlocal zip_job,stage_pin
        from types import SimpleNamespace
        from recovery_protocol import operations,portable
        if active or zip_job or login_job or upload_job is not None or closing_window or root.grab_current():return
        name=pick.get()
        g=game()
        guard_closed(g)
        view=operations.inspect(db,name)
        if not view.allows('usb') or manual_data(g) or (not review and not g.get('id')):
            status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
            return
        request=edit_session.backup_request(name)
        profile=saved_name(db.last_account())
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        cancelled=threading.Event()
        def release():
            nonlocal zip_job,stage_pin
            stage_pin=None
            zip_job=False
            for w,state in states:w.config(state=state)
        def current():
            guard_closed(g)
            if (cancelled.is_set() or edit_session.waiting or pick.get()!=name or games.get(name) is not g
                    or canonical_row(g)!=request.row_json or edit_session.backup_request(name)!=request
                    or saved_name(db.last_account())!=profile or operations.inspect(db,name)!=view):raise ValueError()
        failure=tr('Falló la verificación.') if review else tr('Exportación sin confirmar. Revisá la carpeta, la conexión y el espacio disponible.')
        uncertain=tr('Importación sin confirmar. Revisá el historial antes de volver a intentarlo.')
        def copy(approved):
            from recovery_protocol import archive,session
            frozen=json.loads(request.row_json)
            def boundary():
                if cancelled.is_set():return False
                if frozen.get('exe'):verify_game_closed(frozen)
                with archive._reader(db) as reader:
                    rows,owner=session._read(db,reader)
                return (not cancelled.is_set() and canonical_row(rows[name])==request.row_json
                        and canonical_row(owner)==canonical_row(request.ticket.owner)
                        and (db.device,physical_path(Path(db.path).absolute()))==request.ticket.identity)
            return portable.import_history(db,view,approved,consent=lambda candidate:candidate is approved,
                                           guard=lambda:not cancelled.is_set(),boundary=boundary,receipt=True)
        def finish(approved=None):
            nonlocal job,inventory_request,inventory_context
            if not job.done():
                root.after(60,finish,approved)
                return
            try:
                result=job.result()
                current()
                if portable.destination(folder)!=pin:raise ValueError()
                if approved is not None:
                    if type(result) is not portable.ImportReceipt or result.approved!=approved:raise ValueError()
                    result.recheck()
                    current()
                    added=len(result.local)-len(approved.local)
                    text=tr('Copias nuevas: {n} · Ya verificadas: {k}').format(n=added,k=len(approved.local))
                    text+=' · '+tr('Elegí una versión en Historial para restaurarla.')
                elif review:
                    if physical_path(source)!=source_pin:raise ValueError()
                    alias,target,items,heads,chosen=result.summary
                    text=tr('Solo revisión · No se importó nada')
                    lines=[name+' · '+alias+' · '+str(len(items))+' ZIP','→ '+chosen,'⇒ '+str(target)]
                    others=[version for version,_,_ in items if version!=chosen]
                    lines.extend(others[:8])
                    if len(others)>8:lines.append('…')
                    lines.extend(['',tr('¿Importar todas las versiones? La partida activa no cambia. Podés restaurar después.')])
                    result.check_local()
                    result.recheck()
                    if msg.askyesno(tr('Importar al historial'),'\n'.join(lines),parent=root,default='no') is True:
                        current()
                        result.check_local()
                        result.recheck()
                        status.config(text=tr('Importando…')+' · '+name)
                        pool=ThreadPoolExecutor(max_workers=1)
                        try:job=pool.submit(copy,result)
                        finally:pool.shutdown(wait=False)
                        root.after(60,finish,result)
                        return
                else:
                    directory,added,kept=result
                    text=tr('Copias nuevas: {n} · Ya verificadas: {k}').format(n=added,k=kept)+' · '+directory.name
            except portable.HistoryConflict:text=tr('El historial local es diferente. Se conservaron ambas bibliotecas.')
            except portable.IncompleteHistory:text=uncertain if approved else tr('Historial incompleto. Sincronizá las copias faltantes.')
            except portable.DifferentGame:text=uncertain if approved else tr('Otro juego o ubicaciones incompatibles')
            except Exception:text=uncertain if approved else failure
            else:
                if approved is not None:
                    release()
                    reload_failed=False
                    try:
                        try:refresh()
                        except Exception:reload_failed=True
                        result.recheck()
                        current()
                        if reload_failed:
                            text=tr('Importación confirmada. Usá «Reintentar lectura» en Historial.')
                            retry_read.pack(side='left',fill='x',expand=True,pady=3,padx=2)
                    except Exception:
                        text=uncertain
                        reload_failed=True
                    if reload_failed:
                        inventory_request=inventory_context=None
                        inventory_files.clear()
                        versions.loading=False
                        restore_btn.config(state='disabled')
                        export_zip.config(state='disabled')
                        summary.config(text=text)
                    status.config(text=text)
                    return
            release()
            status.config(text=text)
        zip_job=True
        stage_pin=SimpleNamespace(cancelled=cancelled)
        try:
            for w,_ in states:w.config(state='disabled')
            current()
            if review:
                path=fd.askopenfilename(parent=root,title=tr('Revisar historial USB'),filetypes=[('SavePhoenix','PG-*.zip')])
                choice=None
                if path:
                    source=Path(path)
                    folder=source.parent.parent
                    if source.parent.name!=source.stem or source.suffix!='.zip':raise ValueError()
                    source_pin=physical_path(source)
                    choice=folder,portable.destination(folder)
            else:choice=_history_folder(root)
            if not choice:
                release()
                return
            folder,pin=choice
            current()
            status.config(text=tr('Verificando respaldos…' if review else 'Exportando…')+' · '+name)
            pool=ThreadPoolExecutor(max_workers=1)
            try:
                if review:
                    job=pool.submit(portable.review_history,db,view,folder,pin,selected=source.name,receipt=True,
                                    guard=lambda:not cancelled.is_set())
                else:job=pool.submit(portable.export_history,db,view,folder,pin,profile,
                                guard=lambda:not cancelled.is_set())
            finally:pool.shutdown(wait=False)
            root.after(60,finish)
        except Exception:
            release()
            status.config(text=failure)

    def transfer_zip(importing=False,*,external_name=None,done=metricas.noop):
        nonlocal zip_job
        from copy import deepcopy
        context=inventory_context
        automatic=external_name is not None
        name=external_name if automatic else pick.get()
        g=games[name] if automatic else game()
        guard_closed(g)
        if zip_job or upload_job is not None or login_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        if g.get('trial'):raise ValueError(tr('Terminá la prueba primero.'))
        profile=deepcopy(g)
        profiles=deepcopy(list(games.values())) if not importing else ()
        executables=tuple(observed())
        source_pin=None
        if automatic:
            source=Path(profile['cloud'])/profile['external']['pending'][0]
        elif not importing:
            if not versions.curselection():raise ValueError(tr('Seleccioná una versión.'))
            source=rows[versions.curselection()[0]]
            source_pin=checked_row(g,source,context)
        results=queue.SimpleQueue()
        def guard():
            guard_processes(executables)
            require_clear(profile)
            if source_pin:source_pin.verify(source,profile=profile)
        def worker():
            try:
                target=intercambio.external_folder(profile['external']) if automatic else destination
                if automatic:
                    guard()
                    validate_external_folder(target,profiles)
                path=portable_zip(profile,source,target,guard,importing=importing,profiles=profiles,source_pin=source_pin)
            except Exception as exc:
                results.put((None,str(exc) if type(exc) is ValueError else tr('Falló la verificación.')))
            else:
                results.put((path,None))
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        def release():
            nonlocal zip_job
            zip_job=False
            for w,state in states:w.config(state=state)
        def finish():
            try:path,error=results.get_nowait()
            except queue.Empty:
                root.after(100,finish)
                return
            release()
            if recovery_pending(g):
                done('error')
                status.config(text=tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
                return
            done('error' if error is not None else 'ok')
            if automatic:
                binding=g['external']
                if error is None:
                    binding['last']=binding['pending'].pop(0)
                    retry_external.pop(name,None)
                    save_settings()
                    show_monitor()
                else:
                    # A damaged version must not strand subsequent snapshots.
                    binding['pending'].append(binding['pending'].pop(0))
                    retry_external[name]=time.monotonic()+30
                    status.config(text=name+' · '+tr('Copia externa pendiente. Revisá la unidad y el espacio disponible.'))
                    return
            if error is not None:
                status.config(text=name+' · '+error)
                msg.showerror('SavePhoenix',name+' · '+error,parent=root)
                return
            if importing:
                if pick.get()==name and games.get(name) is g:refresh()
                text=tr('Copia importada. Revisá el historial antes de restaurar.')
            else:
                text=tr('Respaldo exportado y verificado: {name}').format(name=path.name)
            status.config(text=name+' · '+text)
        # Native dialogs run nested event loops. Reserve the cache before opening them.
        zip_job=True
        started=False
        try:
            for w,_ in states:w.config(state='disabled')
            if importing:
                # Peek at one entry, including files hidden from the history list.
                # portable_zip still checks the destination after confirmation.
                destination=Path(profile['cloud'])
                try:
                    for part in (*reversed(destination.parents),destination):
                        check(part)
                    with os.scandir(destination) as entries:
                        occupied=next(entries,None) is not None
                except OSError:
                    raise ValueError(tr('Historial inválido.')) from None
                if occupied or profile.get('id'):
                    reason=tr('Para importar necesitás un historial vacío. Para recuperar una copia de este historial, elegila y pulsá Restaurar versión seleccionada.')
                    status.config(text=reason)
                    msg.showerror('SavePhoenix',reason,parent=root)
                    return 'error'
                selected=fd.askopenfilename(parent=root,title=tr('Importar respaldo'),filetypes=[('SavePhoenix','PG-*.zip')])
                if not selected:return 'cancel'
                if not msg.askyesno('SavePhoenix',tr('¿Importar esta copia de confianza al historial local sin aplicarla?')):return 'cancel'
                source=Path(selected)
            elif not automatic:
                folder=fd.askdirectory(parent=root,title=tr('Exportar respaldo'),mustexist=True)
                if not folder:return
                destination=Path(folder)
            if manual_data(g) and not msg.askyesno('SavePhoenix',warning()+'\n'+str(source)+' → '+str(destination),parent=root):return 'cancel'
            if source_pin:
                checked_row(g,source,context)
                source_pin.verify()
            status.config(text=(tr('Importando…') if importing else tr('Exportando…'))+' · '+name)
            threading.Thread(target=worker,daemon=True,name='SavePhoenix-ZIP').start()
            started=True
            root.after(100,finish)
            return 'pending'
        finally:
            if not started:release()
    def resume_restore():
        nonlocal zip_job
        from copy import deepcopy
        if active or upload_job is not None or login_job or zip_job:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        name=pick.get()
        g=deepcopy(games[name])
        stored=db.load_games()
        normalized=deepcopy(stored)
        for key,profile in normalized.items():
            profile.setdefault('device',alias)
            profile.setdefault('game_key',digest(key.strip().casefold().encode()))
        def context():
            owner=db.last_account()
            return (owner,db.allows_drive(),db.root_for(owner) if owner else None,
                    db.root_for(g['account']) if g.get('account') else None)
        reviewed=context()
        import rescate_ui
        session=connection
        def current():
            # GameLibrary.name is plain model state, never query the Treeview here.
            return pick.name==name and connection is session and normalized==games and not active
        def profiles():
            # No Tk calls here: fresh complete SQLite map on each worker check.
            fresh=db.load_games()
            if not current() or fresh!=stored or context()!=reviewed or not recovery_pending(g):
                raise ValueError('changed')
            if g.get('exe'):verify_game_closed(g)
            return fresh
        def finished():
            nonlocal zip_job
            zip_job=False
            refresh()
        zip_job=True
        try:
            guard_idle()
            if not current():raise ValueError(tr('Revisá el perfil y las copias pendientes.'))
            rescate_ui.show(root,name,g,profiles,current,finished)
        except Exception:
            finished()
            raise

    def recover(done):
        nonlocal zip_job,stage_pin
        from recovery_protocol import operations, session
        name=pick.get()
        applying=name in applicable
        finishing=name in committed_names
        g=game()
        context=inventory_context
        choice=versions.curselection()
        if (not choice or not supported or not g.get('exe') or manual_data(g) or g.get('trial')
                or active or zip_job or upload_job is not None or login_job or closing_window
                or root.grab_current() or watcher and watcher.waiting or edit_session.waiting
                or 'account' in g or any(g.get(k) for k in ('mirror','external','drive_root','drive_folder','pending_upload'))):
            status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
            return 'cancel'
        guard_restore(g)
        path=rows[choice[0]]
        label=row_labels[choice[0]]
        pin=checked_row(g,path,context)
        inventory=inventory_files.copy()
        failed=tr('Operación interrumpida. Revisá el historial antes de jugar.')
        def snapshot():
            if not applying:return edit_session.backup_request(name)
            if (name in edit_session.unconfirmed or g.get('pending_backup')
                    or canonical_row(g)!=canonical_row(edit_session.before[name])
                    or canonical_row(g)!=canonical_row(edit_session.model[name])):raise ValueError()
            return (name,edit_session.identity,canonical_row(edit_session.owner),
                    edit_session.generation[name],canonical_row(g),edit_session.pins[name])
        try:
            request=snapshot()
            gate=operations.inspect(db,name)
            if applying:
                valid=({'committed'}<=gate.reasons<={'committed','notice','previous','archive-open'}
                       if finishing else {'prepared'}<=gate.reasons<={'prepared','notice','previous','incomplete'})
                if path.name!=applicable[name] or not gate.fingerprint or gate.excluded or not valid:raise ValueError()
            elif (request.observed or request.row_json!=canonical_row(g)
                    or not gate.allows('restore') or gate.excluded):raise ValueError()
        except Exception:
            edit_session.conflicts.add(name)
            status.config(text=name+' · '+failed)
            return 'error'
        states=[(w,w.cget('state')) for w in [*controls,versions]]
        def release(result,text):
            nonlocal zip_job,stage_pin
            stage_pin=None
            if applying and (result=='error' or (finishing and result=='ok')):applicable.pop(name,None)
            zip_job=False
            for w,state in states:w.config(state=state)
            transfer_selection()
            if result!='cancel' and not (finishing and result=='ok'):
                edit_session.conflicts.add(name)
                if pick.get()==name:
                    if name not in applicable:restore_btn.config(state='disabled')
                    backup_btn.config(state='disabled')
            status.config(text=name+' · '+text)
            done(result)
        def current():
            if (edit_session.waiting or pick.get()!=name or versions.curselection()!=choice
                    or snapshot()!=request or (not applying and canonical_row(g)!=request.row_json)
                    or rows[choice[0]]!=path or checked_row(g,path,context)!=pin):
                raise ValueError()
            guard_restore(g)
        def work(approved=None):
            status.config(text=tr('Verificando respaldos…')+' · '+name)
            pool=ThreadPoolExecutor(max_workers=1)
            try:future=pool.submit(_apply_local_version if applying else _prepare_local_version,db,request,pin,inventory,gate,approved)
            finally:pool.shutdown(wait=False)
            def poll():
                if not future.done():
                    root.after(40,poll)
                    return
                try:
                    result=future.result()
                    current()
                    if approved is None:
                        if operations.inspect(db,name)!=gate:raise ValueError()
                        targets=roots(g) if finishing else (result[0].slots if applying else result.items)
                        paths='\n'.join(str(slot[0]) for slot in targets)
                        prompt=(name+' · '+label+'\n'+path.name+'\n\n'+paths+'\n\n'
                                '¿Preparar esta versión? Se conservará el estado anterior. '
                                'La partida activa seguirá intacta. Aplicarla requerirá otra revisión. '
                                'Hasta entonces, los respaldos quedarán pausados.')
                        if applying:
                            prompt=(name+' · '+label+'\n'+path.name+'\n\n'+paths+'\n\n'
                                    '¿Aplicar esta versión ahora? Se conservará la partida anterior si existía. '
                                    'Los respaldos seguirán pausados hasta la revisión final.')
                        if finishing:
                            copies='\n'.join(str(dst) for _,dst,state in result[0].objects[:-1]
                                             if state and state!='absent')
                            prompt=(name+' · '+label+'\n'+path.name+'\n\nPartida actual (no se modifica)\n'+paths+
                                    '\n\n'+('Copia anterior conservada en\n'+copies if copies else 'No había partida anterior.')+
                                    '\n\n¿Finalizar la restauración y volver a permitir respaldos?')
                        if confirm_restore(g,'Finalizar restauración' if finishing else tr('Restaurar'),prompt) is not True:
                            release('cancel',tr('Cancelado'))
                            return
                        current()
                        work(result)
                        return
                    if finishing:
                        from recovery_protocol import closure
                        result,evidence=result
                        with recovery_archive._reader(db) as conn:
                            if conn.execute('SELECT evidence FROM retirement_v2 WHERE operation=?',
                                            (result,)).fetchone()!=(evidence,):raise ValueError()
                        final=operations.inspect(db,name)
                        if (result!=approved[0].operation or closure.outcome(db,result)!='retired'
                                or not final.allows('backup') or final.excluded or not final.fingerprint
                                or session._pin(g)!=request[-1] or edit_session._identity()!=request[1]):
                            raise ValueError()
                        edit_session.accepted(name,g,g)
                        committed_names.remove(name)
                        staged_names.remove(name)
                    elif applying:
                        final=operations.inspect(db,name)
                        if final.excluded or not {'committed','notice'}<=final.reasons<={'committed','notice','previous'}:
                            raise ValueError()
                        result,evidence,installed_pin=result
                        if (operations.c.read(db,name)[2]!=evidence or session._pin(result)!=installed_pin
                                or edit_session._identity()!=request[1]):raise ValueError()
                        edit_session.accepted(name,result,result)
                        games[name]=deepcopy(result)
                        committed_names.add(name)
                except Exception:
                    if finishing:
                        release('error','No se pudo confirmar el cierre. Volvé a abrir SavePhoenix para revisar el estado.')
                        return
                    if applying:
                        release('error','No se pudo confirmar la aplicación. Revisá la partida antes de jugar.')
                        return
                    if approved is not None:
                        index=recovery_index.inspect(db)
                        if index.reasons.get(name,set()) & {'staging','prepared'}:staged_names.add(name)
                    release('error',failed+' No se aplicó la versión. Revisá el estado pendiente antes de continuar.')
                    return
                if finishing:
                    release('ok','Restauración finalizada. La partida actual sigue intacta.')
                    refresh()
                    return
                staged_names.add(name)
                if applying:
                    applicable[name]=path.name
                    release('ok','Versión aplicada. Se conservó el progreso anterior si existía. Falta la revisión final.')
                    refresh()
                    return
                applicable[name]=path.name
                release('ok','Restauración preparada · falta revisar y aplicar. La partida activa sigue intacta.')
                show_monitor()
            root.after(40,poll)
        zip_job=True
        stage_pin=pin
        try:
            for w,_ in states:w.config(state='disabled')
            work()
        except Exception:
            release('error',failed)
        return 'pending'
    def choose():
        context=inventory_context
        g=game()
        guard_restore(g)
        if not versions.curselection(): raise ValueError(tr('Seleccioná una fila marcada como Rama.'))
        p=rows[versions.curselection()[0]]
        pin=checked_row(g,p,context)
        if not confirm_restore(g,tr('Restaurar esta rama'),preview(g,p,pin)+'\n'+tr('¿Restaurar esta rama sin unir las versiones? Se conservarán ambas ramas y el estado anterior.')):return 'cancel'
        guard_restore(g)
        checked_row(g,p,context)
        pin.verify()
        original=graph(g)[0]
        if intercambio.connected(g): sync()
        if graph(g)[0]!=original: raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
        checked_row(g,p,context)
        pin.verify()
        if len(original)<2 or p.name not in original:raise ValueError(tr('Seleccioná una de las versiones en conflicto.'))
        resolve(g,p,require_closed=lambda:guard_restore(g),source_pin=pin,transaction=admit())
        status.config(text=tr('Rama restaurada. El conflicto sigue pendiente. La unión está desactivada.'))
    def play():
        nonlocal active
        g=game()
        enabled(g)
        if not g.get('exe') or not Path(g['exe']).is_file():
            if not choose_executable(g):return 'cancel'
        guard_closed(g)
        epoch=restoration_epoch
        mode=prepare_to_play(
            g,connection,sync,
            lambda:msg.askyesno(tr('Jugar sin sincronizar'),tr('Google Drive no está disponible. ¿Jugar con la copia local sin descargar otras versiones?')),
            require_closed=lambda:guard_restore(g),admit=admit)
        if mode is None:return
        if epoch==restoration_epoch:save_settings()
        guard_closed(g)
        proc=subprocess.Popen([g['exe']],cwd=Path(g['exe']).parent)
        active=True
        if watcher and g.get('observe') and not g.get('trial'):
            # Popen has already confirmed a launch, even if this process is very short-lived.
            states={p['exe']:monitor_states.get(p['exe']) for p in games.values()
                    if p.get('exe') and p.get('observe') and not p.get('trial')}
            states[g['exe']]=True
            watcher.update(states)
        status.config(text=tr('Esperando el cierre del juego…'))
        for w in controls:w.config(state='disabled')
        def poll():
            nonlocal active
            if proc.poll() is None or (supported and vigilancia.snapshot([g['exe']]).get(g['exe']) is not False):root.after(2000,poll)
            else:
                active=False
                for w in controls:w.config(state='normal')
                show_account()
                language.config(state='readonly')
                if watcher and g.get('observe') and not g.get('trial'):
                    # The external watcher waits for all matching instances and owns this backup.
                    run(lambda:None)
                elif g.get('trial'):run(lambda:None)
                elif g.get('on_exit',True) and mode=='offline':
                    def save_offline():
                        backup_on_close(g,guard_idle)
                        if 'account' in g:g['pending_upload']=True
                        status.config(text=tr('Respaldo local listo. Sincronizá cuando vuelva Google Drive.'))
                    run(save_offline)
                elif g.get('on_exit',True): run(lambda:save(closing=True))
                else:
                    status.config(text=tr('Juego cerrado. Respaldo manual seleccionado.'))
                    run(lambda:None)
        root.after(3000,poll)
    controls=[pick,language]
    def line(parent=frame):
        bar=ttk.Frame(parent)
        bar.pack(fill='x')
        return bar
    def button(t,f,bar=frame,style='TButton',pack=True,*,standalone=False):
        def invoke():
            if touring:return
            if bar is ui.profile.panel:ui.profile.panel.place_forget()
            run(f,standalone=standalone)
        w=ttk.Button(bar,text=tr(t),style=style,command=invoke)
        if bar is ui.top:
            w.configure(width=0,style='Toolbar.TButton')
        if pack:
            if bar in (frame,ui.side,ui.settings,ui.banner,ui.profile.panel):
                w.pack(fill='x',pady=3)
            else:
                w.pack(side='left',fill='x',expand=True,pady=3,padx=2)
        fixed.append((w,t))
        controls.append(w)
        return w
    button('Editar nombre',edit_name,ui.profile.panel,standalone=True)
    button('Configurar carpeta de Drive',configure_private_root,ui.profile.panel,standalone=True)
    link_drive=button('Conectar con Google',login,ui.profile.panel,standalone=True)
    sign_out=button('Cerrar sesión',logout,ui.profile.panel,standalone=True)
    button('Crear una cuenta de Google',create_account,ui.profile.panel,standalone=True)
    add_btn=button('Agregar',edit,ui.side,standalone=True)
    if not games:add_btn.pack_forget()
    quick_add=button('Agregar juego',lambda:edit(),ui.intro,'Action.TButton',pack=False,standalone=True)
    quick_add.place(relx=.5,rely=.51,anchor='center',width=276,height=42)
    game_only=[button('Configurar juego',lambda:edit(pick.get()),ui.side,standalone=True)]
    button('Configuración',settings,ui.top,pack=False,standalone=True).pack(side='right',before=language,padx=(0,4))
    library_btn=button('Biblioteca de Drive',library,ui.side,standalone=True)
    button('Reportar fallo',report,ui.side,standalone=True)
    button('Ventana media',ui.medium,ui.top,standalone=True)
    button('Pantalla completa · F11',ui.toggle,ui.top,standalone=True)
    button('Minimizar',root.iconify,ui.top,standalone=True)
    monitor_note=label('',bar=ui.banner)
    monitor_note.config(foreground=arcade.GOLD,wraplength=620)
    bar=line()
    local_action=measured('backup',local_backup_action)
    backup_btn=button('Respaldar ahora',local_action,bar,'Action.TButton',standalone=True)
    sync_btn=button('Sincronizar y actualizar historial',measured('sync',lambda done:sync()),bar,pack=False)
    game_only.append(sync_btn)
    def show_paths():
        g=games.get(pick.get())
        if not g or touring or zip_job or active:return
        data=dict(g,save='\n'.join(str(p) for p,_ in roots(g)))
        text=tr('Local   {save}\nCopias   {cloud}').format(**data)
        if g.get('account'):text+='\nGoogle Drive'
        elif g.get('mirror'):text+='\n'+tr('Carpeta sincronizada')+'   '+g['mirror']
        text+='\n'+tr('Ejecutable: {name}').format(name=g.get('exe') or '—')
        if g.get('manual_restore'):text+='\n'+tr('Restauración manual activa: al jugar se conserva tu elección.')
        msg.showinfo(pick.get(),text,parent=root)
    game_start=len(controls)
    label('Iniciá el juego como siempre, con o sin Steam. Para respaldar al cerrar, elegí el ejecutable y activá la primera opción.',bar=ui.settings).config(wraplength=625)
    settings_bar=line(ui.settings)
    button('Ver rutas',show_paths,settings_bar,standalone=True)
    button('Elegir ejecutable del juego',configure_exe,settings_bar)
    button('Copia externa al cerrar',configure_external,settings_bar)
    close_drive=button('Drive al cerrar',configure_close_drive,ui.settings,standalone=True)
    def option(title,key,var):
        def update():
            g=game()
            enabled(g)
            if key=='observe' and var.get():
                if not supported:
                    raise ValueError(tr('La detección de juegos está disponible en Windows.'))
                if not g.get('exe') or not Path(g['exe']).is_file():
                    if not choose_executable(g):
                        var.set(False)
                        return
            if key=='observe':
                g['mode']='auto' if var.get() else 'manual'
                g['on_exit']=var.get()
            if key=='on_exit' and not g.get('observe'):
                g['mode']='launcher' if var.get() else 'manual'
            g[key]=var.get()
            if key=='observe' and not var.get():
                g.pop('pending_backup',None)
            if key=='auto' and var.get():
                # Explicitly re-enabling automatic restore resumes syncing before playing.
                g.pop('manual_restore',None)
        cb=ttk.Checkbutton(ui.settings,text=tr(title),variable=var,state='disabled',command=lambda:run(update))
        cb.pack(anchor='w',pady=3)
        fixed.append((cb,title))
        controls.append(cb)
    option('Respaldar al cerrar, incluso desde Steam u otro acceso','observe',observe)
    option('Restaurar antes de jugar desde aquí si no hay conflicto','auto',auto)
    option('Respaldar al cerrar si inicio desde aquí sin detección','on_exit',on_exit)
    advanced=line(ui.settings)
    trial_button=button('Crear respaldo e iniciar modo de prueba',trial,advanced)
    launch=button('Jugar y respaldar al salir',play,advanced)
    game_only.extend(controls[game_start:])
    # Keep one selection in History. This tab never chooses a version implicitly.
    def transfer_row(parent):
        row=line(parent)
        row.columnconfigure(1,weight=1)
        return row
    def transfer_action(row,key,fn):
        w=button(key,fn,row,pack=False,standalone=fn in (transfer_zip,export_history))
        w.grid(row=0,column=0,sticky='ew',padx=(0,12),pady=5)
        row.columnconfigure(0,minsize=298)
        return w
    def hint(row,key):
        w=ttk.Label(row,text=tr(key),wraplength=330)
        w.grid(row=0,column=1,sticky='w',pady=3)
        if key:fixed.append((w,key))
        return w
    def transfer_selection(*args):
        nonlocal selected_path
        choice=versions.curselection()
        path=rows[choice[0]] if choice and rows and choice[0]<len(rows) else None
        if path!=selected_path:
            invalidate_row()
            selected_path=path
        available=(path is not None and inventory_context is not None and not zip_job
                 and not active and not upload_job and not any(shown_lock) and pick.cget('state')!='disabled')
        allowed=available and pick.get() not in staged_names
        apply=pick.get() in applicable
        action='Finalizar restauración' if pick.get() in committed_names else 'Aplicar versión preparada'
        restore_btn.config(text=action if apply else tr('Restaurar versión seleccionada'),
                           state='normal' if allowed or (available and apply and path.name==applicable[pick.get()]) else 'disabled')
        drive_copy.config(state='normal' if allowed else 'disabled')
        export_zip.config(state='normal' if allowed else 'disabled')
        resolve_btn.config(state='normal' if allowed and path.name in branch_names else 'disabled')
        if path is not None:
            export_hint.config(text=tr('Copiar a una carpeta o USB')+'\n'+row_labels[choice[0]])
        else:export_hint.config(text=tr('Elegí una versión en Historial para copiarla a una carpeta o USB.'))
    library_out=transfer_row(ui.transfers)
    history_export=transfer_action(library_out,'Copiar historial',export_history)
    history_review=button('Revisar historial USB',lambda:export_history(True),library_out,pack=False,standalone=True)
    history_review.grid(row=0,column=1,sticky='ew')
    out=transfer_row(ui.transfers)
    export_zip=transfer_action(out,'Exportar respaldo',transfer_zip)
    export_hint=hint(out,'')
    incoming=transfer_row(ui.transfers)
    import_zip=transfer_action(incoming,'Importar ZIP de SavePhoenix',measured('import',lambda done:transfer_zip(True,done=done)))
    hint(incoming,'Agrega una copia al historial vacío. Para aplicarla, volvé a Historial.')
    raw_bar=line(ui.transfers)
    ttk.Separator(raw_bar).pack(fill='x',pady=4)
    incoming=transfer_row(raw_bar)
    game_only.append(transfer_action(incoming,'Importar partida existente',measured('import',existing_save)))
    hint(incoming,'Guardá una copia de un archivo o carpeta del juego sin reemplazar tu progreso.')
    apply_import=transfer_row(raw_bar)
    game_only.append(transfer_action(apply_import,'Restaurar importada',measured('restore',lambda done:existing_save(done,True))))
    hint(apply_import,'Revisá la copia importada o la anterior y confirmá antes de reemplazar la partida en esta PC.')
    summary=label('Historial · hora local',17)
    summary.config(foreground=arcade.TEXT)
    actions=line()
    actions.pack(side='bottom')
    apply_btn=button('Aplicar versión nueva',measured('restore',lambda done:apply()),actions,'TButton',False)
    bar=ttk.Frame(frame)
    bar.pack(fill='both',expand=True,pady=6)
    versions=tk.Listbox(bar,height=4,width=45,exportselection=False,bg=arcade.PANEL,fg=arcade.TEXT,
                        highlightthickness=0,bd=0,selectbackground='#584fa8',selectforeground='white',activestyle='underline',font=('Consolas',-15))
    scroll=ttk.Scrollbar(bar,orient='vertical',command=versions.yview)
    scroll.pack(side='right',fill='y')
    versions.config(yscrollcommand=scroll.set)
    versions.pack(fill='both',expand=True)
    versions.bind('<<ListboxSelect>>',transfer_selection)
    ui.book.bind('<<NotebookTabChanged>>',transfer_selection)
    # Preparation alone must not count as a completed restore.
    restore_btn=button('Restaurar versión seleccionada',lambda:recover(metricas.noop),actions,standalone=True)
    button('Copias en Drive',drive_library,actions,standalone=True)
    drive_copy=button('Copiar a Drive',copy_drive,actions,standalone=True)
    resolve_btn=button('Restaurar esta rama',choose,actions,pack=False)
    resolve_btn.config(state='disabled')
    retry_read=button('Reintentar lectura',refresh,actions,pack=False,standalone=True)
    local_actions=(backup_btn,restore_btn,export_zip,import_zip,history_export,history_review)
    resume_btn=button('Revisar recuperación',resume_restore,actions,'Ready.TButton',False,standalone=True)
    offer=ttk.Frame(ui.foot)
    offer.pack(fill='x')
    notice=ttk.Label(offer,text=tr('Beta · ¿Medir pasos lentos? Métricas apagadas'))
    notice.pack(side='left')
    fixed.append((notice,'Beta · ¿Medir pasos lentos? Métricas apagadas'))
    button('Ver opciones',lambda:privacy(root),offer,standalone=True)
    button('Ahora no',offer.pack_forget,offer,standalone=True)
    status=label('Solo necesitás el .exe para automatizar el respaldo al cerrar el juego.',bar=ui.foot)
    status.config(wraplength=640)
    def empty_hint():
        if not games:
            ui.book.pack_forget()
            ui.intro.pack(fill='both',expand=True)
            ui.intro.redraw()
    empty_hint()
    if not games:game_only[0].config(state="disabled")
    view_pending=False
    def defer_view():
        nonlocal view_pending,inventory_request,inventory_context,retained
        if not edit_session.waiting:return False
        view_pending=True
        invalidate_row()
        inventory_request=inventory_context=retained=None
        versions.loading=False
        ui.book.pack_forget()
        title.config(text=pick.get() or tr('Mis partidas'))
        monitor_note.config(text=', '.join(sorted(edit_session.waiting))+' · '+tr('Error del monitor. Se reintentará.'))
        return True
    def switch(event):
        code=list(idiomas.names)[language.current()]
        try:
            idiomas.select(code)
        except OSError as e:
            language.current(list(idiomas.names).index(idiomas.current))
            msg.showerror('SavePhoenix',str(e) if type(e) is ValueError else tr('Operación interrumpida. Revisá el historial antes de jugar.')+' ('+type(e).__name__+')')
            return
        ui.book.tab(ui.log,text=tr('Historial'))
        ui.book.tab(ui.settings,text=tr('Automatización'))
        ui.book.tab(ui.transfers,text=tr('Recuperación y USB'))
        empty_hint()
        for widget,key in fixed:
            if widget is summary and not games: continue
            widget.config(text=tr(key))
        if defer_view():return
        show_account()
        try: refresh()
        except Exception as e: status.config(text=str(e))
    language.bind('<<ComboboxSelected>>',switch)
    def show_monitor():
        nonlocal last_monitor_note
        pick.update()
        name=pick.get()
        g=games.get(name,{})
        exe=g.get('exe')
        notes=[]
        pending=bool(g and recovery_pending(g))
        blocked=g and shown_game is g and shown_lock and shown_lock[1]
        if blocked and (not g.get('observe') or pending or monitor_states.get(exe) is False):
            notes.append(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
        if name in committed_names:
            notes.append('Restauración registrada · revisión final pendiente')
        elif name in applicable:
            notes.append('Seleccioná la versión preparada para aplicarla.')
        elif name in staged_names:
            notes.append(tr('Restauración interrumpida · recuperación pendiente'))
        elif pending:
            notes.append(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        elif notes:
            pass  # Do not suggest a manual action while the game is running.
        elif g.get('mode')=='off':
            notes.append(tr('Desactivado'))
        elif g.get('trial'):
            notes.append(tr('Detección pausada durante la prueba.'))
        else:
            if g and not (g.get('observe') and monitor_states.get(exe) is None):
                notes.append(tr('En esta PC + Google Drive') if g.get('account') else
                             tr('Carpeta sincronizada') if g.get('mirror') else tr('Solo en esta PC'))
            if g.get('observe'):
                if not exe or not Path(exe).is_file():
                    notes.append(tr('No encuentro el ejecutable. Elegilo de nuevo.'))
                elif monitor_states.get(exe) is True:
                    notes.append(tr('Juego detectado. El respaldo se hará al cerrar.'))
                elif monitor_states.get(exe) is None:
                    notes.append(tr('Aún no pude confirmar el estado del juego.'))
                elif g.get('pending_backup'):
                    notes.append(tr('Copia pendiente · esperando cierre estable'))
                else:
                    notes.append(tr('Automático al cerrar'))
            elif manual_data(g):notes.append(tr('Solo manual'))
            elif g:
                notes.append(tr('Al pulsar Respaldar ahora') if not exe or not g.get('on_exit',True) else tr('Respaldar al cerrar si inicio desde aquí sin detección'))
            if g.get('folder_pending'):
                notes.append(tr('Carpeta de Drive pendiente. Se conserva el historial local.'))
            elif g.get('drive_folder') and not g.get('id'):
                notes.append(tr('Carpeta de Drive lista.'))
            if g.get('pending_upload'):
                notes.append(tr('Copia local verificada · sincronización pendiente'))
            elif g.get('id') and g.get('synced_id')==g.get('id'):
                if 'account' in g:
                    if connection and connection[1]['permissionId']==g['account']:
                        notes.append(tr('Copias sincronizadas con Google Drive.'))
                elif g.get('mirror'):notes.append(tr('Carpeta actualizada. Confirmá la subida en tu proveedor.'))
            if g.get('account') and account_state=='authorize':
                notes.append(tr('Volvé a autorizar Google Drive.'))
            elif name in notices:notes.append(notices[name])
            elif g.get('account') and (not connection or connection[1]['permissionId']!=g['account']):
                notes.append(tr('Conectá la cuenta de Google original.'))
        if g.get('external') and not recovery_pending(g):
            notes.append(tr('Copia externa pendiente') if g['external']['pending'] else tr('Copia externa activada'))
        note='  /  '.join(notes)
        if note!=last_monitor_note:
            monitor_note.config(text=note)
            last_monitor_note=note

    def upload_in_background(name,g):
        nonlocal upload_job
        profile=g.copy()
        session=connection
        upload_job=name
        def upload():
            can_sync=clear_guard(profile,guard_idle)
            try:
                can_sync()
                before=set(Path(profile['cloud']).glob('PG-*.zip'))
                result=intercambio.exchange(profile,session,can_sync,db=db)
                can_sync()
                changed=before!=set(Path(profile['cloud']).glob('PG-*.zip'))
                upload_outcomes.put((name,profile.get('id'),None,result,changed))
            except Exception as exc:
                failure=nube.login_failure(exc) if profile.get('account') else 'unknown'
                upload_outcomes.put((name,profile.get('id'),failure,None,False))
        try:
            monitor_history(monitor_states)
            threading.Thread(target=upload,daemon=True,name='SavePhoenix-Sync').start()
        except Exception:
            upload_job=None
            raise

    def monitor_history(states):
        g=games.get(pick.get())
        if not g or active or zip_job or pick.cget('state')=='disabled':return
        lock=history_lock(g,states)
        if lock!=shown_lock:refresh(lock=lock)
    last_observed=None
    def dispatch_observed(states,now):
        nonlocal last_observed
        from recovery_protocol import operations
        if (not supported or edit_session.waiting or zip_job or active or watcher.waiting or touring
                or login_job or upload_job is not None or closing_window or library_swap or root.grab_current()
                or any(states.get(exe) is not False for exe in observed())):return
        names=list(games)
        offset=names.index(last_observed)+1 if last_observed in games else 0
        for name in names[offset:]+names[:offset]:
            g=games[name]
            exe=g.get('exe')
            if (name in edit_session.conflicts or name in edit_session.unconfirmed
                    or g.get('pending_backup') is not True or g.get('observe') is not True
                    or not exe or exe not in quiet_since or now<quiet_since[exe]+watcher.quiet_seconds
                    or now<retry_backup.get(name,0) or g.get('mode') not in ('manual','auto','launcher')
                    or manual_data(g) or g.get('trial') or recovery_pending(g) or 'account' in g
                    or any(g.get(k) for k in ('mirror','external','drive_root','drive_folder','pending_upload','folder_pending'))):
                continue
            last_observed=name
            # No automatic resolution of pre-existing intents or ambiguous acknowledgments.
            view=operations.inspect(db,name)
            if view.operation:
                observed_proofs.pop(name,None)
                continue
            if not view.fingerprint or view.reasons!={'pending-backup'}:
                if view.reasons=={'busy'}:
                    retry_backup[name]=now+30
                    status.config(text=name+' · '+tr('Error del monitor. Se reintentará.'))
                else:
                    edit_session.conflicts.add(name)
                    observed_proofs.pop(name,None)
                    status.config(text=name+' · '+tr('Operación interrumpida. Revisá el historial antes de jugar.'))
                return
            final=name in observed_proofs
            def phase(done):
                return start_local_backup(name,done,observed_backup=True,complete=final,fresh_only=not final)
            # Count the cycle only at the second receipt. Never chain from poll.
            result=measured('backup',phase)() if final else phase(metricas.noop)
            if result!='pending':retry_backup[name]=now+30
            return

    def monitor_frame_tick():
        nonlocal upload_job,connection,deferred_refresh,view_pending,last_monitor_note
        if failed_backups:failed_backups.intersection_update(games)
        exes=set(observed())
        try:
            states=vigilancia.snapshot(exes) if exes else {}
        except Exception:
            if local_request:dispatcher.invalidate(local_request)
            if stage_pin:stage_pin.cancelled.set()
            # A missed sample breaks the confirmed quiet interval.
            quiet_since.clear()
            observed_proofs.clear()
            monitor_states.clear()
            monitor_states.update(dict.fromkeys(exes))
            watcher.update(monitor_states)
            if not stage_pin and not local_request and not edit_session.waiting:
                monitor_history(monitor_states)
                show_monitor()
            raise
        monitor_states.clear()
        monitor_states.update(states)
        closed=set(watcher.update(states))
        for name,(ticket,row) in tuple(observed_proofs.items()):
            exe=games.get(name,{}).get('exe')
            if (states.get(exe) is not False or exe in closed or name in edit_session.conflicts
                    or ticket.generation!=edit_session.generation.get(name) or canonical_row(games.get(name))!=row
                    or name in edit_session.waiting or name in edit_session.unconfirmed):
                del observed_proofs[name]
        if local_request:
            exe=games[local_request.name].get('exe')
            if states.get(exe) is not False or exe in closed:dispatcher.invalidate(local_request)
        now=time.monotonic()
        # A durable pending flag can predate this watcher, even on cold start.
        for exe in exes | quiet_since.keys():
            if exe in exes and states.get(exe) is False:quiet_since.setdefault(exe,now)
            else:quiet_since.pop(exe,None)
        for name,g in games.items():
            exe=g.get('exe')
            if name in staged_names or not g.get('observe') or g.get('trial') or g.get('mode')=='off' or recovery_pending(g):continue
            if (states.get(exe) is True or exe in closed) and not g.get('pending_backup'):
                edit_session.waiting.add(name)
            if exe in closed:retry_backup.pop(name,None)
        if stage_pin:
            if edit_session.waiting or any(states.get(exe) is not False for exe in exes):
                stage_pin.cancelled.set()
            return
        if local_request:return
        # Keep observations across quiet samples. Never run legacy work
        # while a write is busy or the observed identity is uncertain.
        for name in tuple(edit_session.waiting):
            if name in edit_session.conflicts:continue
            try:
                edit_session.commit(name,games[name],kind='observe')
            except sqlite3.Error:
                break
            except (OSError,ValueError,KeyError):
                continue
            games[name]['pending_backup']=True
        if edit_session.waiting:
            last_monitor_note=None
            monitor_note.config(text=', '.join(sorted(edit_session.waiting))+' · '+tr('Error del monitor. Se reintentará.'))
            return
        if view_pending and not (active or zip_job or upload_job):
            last_monitor_note=None
            if not ui.book.winfo_manager():show_account()
            refresh()
            view_pending=False
            return
        if not legacy_writes_enabled:
            if edit_session.conflicts <= staged_names and not zip_job and not active:
                monitor_history(states)
                show_monitor()
                if deferred_refresh and not login_job:refresh()
            dispatch_observed(states,now)
            return
        if edit_session.conflicts:return
        monitor_history(states)
        show_monitor()
        if zip_job or active or watcher.waiting or any(v is not False for v in states.values()):
            return
        try: finished,version,failure,session,new_files=upload_outcomes.get_nowait()
        except queue.Empty:pass
        else:
            upload_job=None
            profile=games.get(finished)
            if not profile or profile.get('id')!=version or recovery_pending(profile):
                deferred_refresh=True
            elif failure is None:
                notices.pop(finished,None)
                if session and not connection:
                    connection=session
                    db.remember_account(connection[1]['permissionId'])
                    show_account()
                if profile and profile.get('id')==version:
                    if version and (profile.get('pending_upload') or profile.get('synced_id')!=version):
                        profile.pop('pending_upload',None)
                        profile['synced_id']=version
                        save_settings()
                    if pick.get()==finished:
                        deferred_refresh=True
                    elif new_files:
                        status.config(text=tr('Hay versiones para revisar en {name}.').format(name=finished))
            else:
                diagnostico.record('error_sincronizacion')
                if failure=='authorization':
                    notices.pop(finished,None)
                    require_authorization()
                else:
                    notices[finished]=tr('Error de sincronización. Se reintentará.')
        if deferred_refresh and upload_job is None: refresh()
        for name,g in games.items():
            if g.get('trial') or g.get('mode')=='off' or recovery_pending(g):continue
            exe=g.get('exe')
            if g.get('pending_backup') and g.get('observe') and states.get(exe) is False and now>=retry_backup.get(name,0):
                try:
                    guard_closed(g)
                    backup_on_close(g,guard_idle)
                    require_clear(g)
                    g.pop('pending_backup',None)
                    save_settings()
                except (OSError,sqlite3.DatabaseError,ValueError,RuntimeError,zipfile.BadZipFile):
                    # Keep the verified id/base so an unchanged retry reuses the ZIP.
                    g['pending_backup']=True
                    if name not in failed_backups:
                        diagnostico.record('error_respaldo_automatico')
                        failed_backups.add(name)
                    retry_backup[name]=now+30
                    status.config(text=tr('Respaldo pendiente para {name}. Se reintentará al cerrar el juego.').format(name=name))
                else:
                    retry_upload.pop(name,None)
                    failed_backups.discard(name)
                    status.config(text=tr('Respaldo automático listo: {name}').format(name=name))
                    if pick.get()==name:refresh()
        for name,g in games.items():
            if login_job or upload_job is not None or root.grab_current() is not None:break
            if recovery_pending(g):continue
            if (g.get('external',{}).get('pending') and g.get('mode')!='off' and not g.get('trial')
                    and states.get(g.get('exe')) is False and now>=retry_external.get(name,0)):
                retry_external[name]=now+30
                transfer_zip(external_name=name)
                break
            if g.get('account') and (account_state=='authorize' or not db.allows_drive(g['account'],g.get('drive_root'))):
                continue
            if intercambio.due(g,now,retry_upload.get(name,0)):
                guard_idle()
                retry_upload[name]=now+90
                upload_in_background(name,g)
                break
            if (g.get('observe') and not intercambio.connected(g) and not g.get('trial')
                    and pick.get()==name and now>=retry_upload.get(name,0)):
                retry_upload[name]=now+90
                refresh()
        show_monitor()
        prepare_pending()
        check_steam(now)
    def watch_tick():
        nonlocal monitor_timer,monitor_failed
        if closed:return
        # Tk has consumed this timer. Its wrapper releases the command on return.
        monitor_timer=None
        try:
            if touring or library_swap:
                quiet_since.clear()
                observed_proofs.clear()
                if local_request:dispatcher.invalidate(local_request)
                if stage_pin:stage_pin.cancelled.set()
                return
            monitor_frame_tick()
        except Exception:
            if not monitor_failed:diagnostico.record('error_monitor')
            monitor_failed=True
            status.config(text=tr('Error del monitor. Se reintentará.'))
        else:
            if monitor_failed and all(v is not None for v in monitor_states.values()):
                monitor_failed=False
                if status.cget('text')==tr('Error del monitor. Se reintentará.'):
                    status.config(text='')
        finally:
            if not closed:monitor_timer=root.after(3500,watch_tick)
    closing_window=False
    def close():
        nonlocal closing_window
        if closing_window:return
        closing_window=True
        try:
            if zip_job:
                msg.showinfo('SavePhoenix',tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
                return
            accepted_active=active
            if accepted_active and not msg.askyesno(tr('Juego abierto'),tr('Si salís ahora no se hará el respaldo al cierre. ¿Salir igualmente?')): return
            if watcher and any(g.get('observe') for g in games.values()):
                answer=msg.askyesnocancel(tr('Detección en segundo plano'),tr('¿Minimizar para seguir detectando juegos?\nSí · Minimizar. No · Salir y detener la detección.'))
                if answer is None:return
                if answer:
                    root.iconify()
                    return
            if edit_session.waiting:
                pending=frozenset(edit_session.waiting)
                warning={
                    'es':'Hay detecciones sin guardar. Si salís, pueden perderse. ¿Salir igualmente?',
                    'en':'Some detections are unsaved and may be lost on exit. Exit anyway?',
                    'pt':'Há detecções não salvas que podem ser perdidas ao sair. Sair mesmo assim?',
                    'fr':'Des détections non enregistrées risquent d’être perdues. Quitter quand même ?',
                    'de':'Ungespeicherte Spielerkennungen können verloren gehen. Trotzdem beenden?',
                    'zh-CN':'退出可能导致尚未保存的游戏检测记录丢失。仍要退出吗？',
                    'ja':'未保存のゲーム検出記録が失われる可能性があります。終了しますか？',
                }[idiomas.current]
                if not msg.askyesno(tr('Detección en segundo plano'),', '.join(sorted(pending))+'\n'+warning,
                                    parent=root,default='no'):return
                if edit_session.waiting-pending:return
            if active and not accepted_active:
                msg.showinfo('SavePhoenix',tr('Juego abierto')+' · '+tr('Reintentar'),parent=root)
                return
            if zip_job:
                msg.showinfo('SavePhoenix',tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
                return
            root.destroy()
        finally:
            closing_window=False
    root.protocol('WM_DELETE_WINDOW',close)
    def present_game():
        nonlocal deferred_refresh,inventory_request,inventory_context,retained
        if pick.get() not in games:
            invalidate_row()
            inventory_request=inventory_context=retained=None
            inventory_files.clear()
            versions.loading=False
            ui.book.pack_forget()
            apply_btn.pack_forget()
            rows.clear()
            versions.delete(0,'end')
            game_only[0].config(state='disabled')
            backup_btn.config(state='disabled')
            title.config(text=tr('Mis partidas'))
            status.config(text=tr('Elegí un juego de la lista.'))
            return False
        if active or zip_job or pick.cget('state')=='disabled':return False
        if not ui.book.winfo_manager():
            if upload_job is not None:
                deferred_refresh=True
                return False
            ui.intro.pack_forget()
            ui.book.pack(fill='both',expand=True)
            backup_btn.config(state='normal')
        return True
    def selected_game():
        if defer_view() or not present_game():return
        status.config(text=tr('Perfil seleccionado.'))
        try:refresh()
        except Exception as e:status.config(text=str(e))
    pick.changed=selected_game
    if guide and tutorial(initial=True):
        db.close()
        root.destroy()
        return
    if games:
        try:refresh()
        except Exception as exc:status.config(text=str(exc))
    (backup_btn if games else quick_add).focus_set()
    show_account()
    for name,g in games.items():
        if g.get('pending_backup'): retry_backup[name]=time.monotonic()+7
    if watcher:monitor_timer=root.after(500,watch_tick)
    if '--minimized' in sys.argv[1:]:root.iconify()
    if marker.pending:
        def offer_recovery():
            if root.state() in ('iconic','withdrawn') or root.grab_current():
                root.after(500,offer_recovery)
            else:
                report_ui.interruption(root,app_version,marker,profiles=games.values())
        root.after(150,offer_recovery)
    try: root.mainloop()
    finally:
        db.close()
if __name__=='__main__':main()
