"""Independent save roots. No absolute device path goes into a snapshot."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import unicodedata
import uuid
from pathlib import Path

from idiomas import tr


def location_rows(g):
    return g.get('locations', [{'path': g['save'], 'kind': 'folder'}])


def location_label(row):
    label = row.get('label') or Path(row['path']).name
    if not isinstance(label, str):
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    label = unicodedata.normalize('NFC', label.strip()).casefold()
    if not label or label in ('.', '..') or any(c in '/\\:' or not c.isprintable() for c in label):
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    return label


def _ordered(g):
    rows = location_rows(g)
    if len(rows) == 1 and rows[0]['kind'] == 'folder':
        return [(rows[0], None)]
    labeled = [(row, location_label(row)) for row in rows]
    if len({label for _, label in labeled}) != len(labeled):
        raise ValueError(tr('Cada ubicación necesita un identificador distinto.'))
    return sorted(labeled, key=lambda item: item[1])


def roots(g):
    return [(Path(row['path']), row['kind']) for row, _ in _ordered(g)]


def layout(g):
    # A lone folder keeps the original archive layout. Every other layout
    # carries hashed logical IDs, so an old positional manifest fails closed.
    return ['/' if label is None else 'v2:' + row['kind'] + ':' + hashlib.sha256(label.encode()).hexdigest()
            for row, label in _ordered(g)]


def validate_roots(g):
    if manual_data(g):
        validate_manual_path(Path(g["save"]))
        if (len(location_rows(g)) != 1 or g.get('mode') != 'manual'
                or any(g.get(k) for k in ('exe','auto','account','observe','on_exit','external','mirror'))):
            raise ValueError(tr("Solo manual"))
    items = [(Path(row['path']), row['kind']) for row in location_rows(g)]
    if not items or str(items[0][0]) != g['save']:
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    _ordered(g)
    home = Path.home().resolve()
    unsafe = {home, *(home / d for d in ('Documents', 'Desktop', 'Saved Games',
                                          'Downloads', 'AppData', 'Documents/My Games'))}
    unsafe.update(Path(os.environ[k]).resolve() for k in
                  ('APPDATA', 'LOCALAPPDATA', 'ProgramFiles', 'SystemRoot', 'OneDrive') if os.getenv(k))
    used = []
    for p, kind in items + [(Path(g[k]), 'dest') for k in ('cloud', 'mirror') if g.get(k)]:
        if kind not in ('folder', 'file', 'dest') or not p.is_absolute():
            raise ValueError(tr('Revisá las ubicaciones y su orden.'))
        if os.path.lexists(p):
            check(p)
        r = p.resolve()
        if kind != 'dest' and (r in unsafe or r.parent == r or r in home.parents
                               or r in Path(__file__).resolve().parents or r == Path(__file__).resolve()
                               or g.get('exe') and Path(g['exe']).resolve().is_relative_to(r)):
            raise ValueError(tr('Elegí solo la carpeta del juego.'))
        if any(r.is_relative_to(x) or x.is_relative_to(r) for x in used):
            raise ValueError(tr('Separá las carpetas.'))
        used.append(r)
    return used


def check(p):
    stat = p.lstat()
    # Allow Windows cloud placeholders, but never traverse symbolic links or junctions.
    if getattr(stat, 'st_file_attributes', 0) & 1024:
        if getattr(stat, 'st_reparse_tag', 0) & 0xffff0fff != 0x9000001a:
            raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
    elif p.is_symlink():
        raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))


def paths_by_key(items):
    if len(items) == 1 and items[0][1] == 'folder':
        return [('', items[0][0], 'folder')]
    return [(f'{i}/', path, kind) for i, (path, kind) in enumerate(items)]


def source_files(items):
    def walk(p, key):
        check(p)
        if p.is_dir():
            for child in p.iterdir():
                yield from walk(child, key + child.name + ('/' if child.is_dir() else ''))
        elif p.is_file():
            yield key, p
        else:
            raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    for prefix, root, kind in paths_by_key(items):
        if kind == 'file':
            if os.path.lexists(root):
                check(root)
                if not root.is_file():
                    raise ValueError(tr('Revisá las ubicaciones y su orden.'))
                yield prefix + 'slot', root
        else:
            yield from walk(root, prefix)


def hash_file(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprints(items):
    return {key: hash_file(p) for key, p in source_files(items)}


def journal(items):
    key = json.dumps([(os.path.normcase(str(p.resolve())), k) for p, k in items]).encode()
    return items[0][0].parent / ('.savephoenix-set-' + hashlib.sha256(key).hexdigest()[:24] + '.json')


def recover_profile_set(g):
    # A restore initiated before identifier-based layouts used GUI order for
    # its journal. Honor that order only for the exact local pending journal.
    ordered = roots(g)
    original = [(Path(row['path']), row['kind']) for row in location_rows(g)]
    if ordered != original and os.path.lexists(journal(original)):
        if os.path.lexists(journal(ordered)):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        recover_set(original)
    else:
        recover_set(ordered)


def previous(p, token):
    return p.with_name(p.name + '.previa-' + token)


def _entry(path):
    # Only absence is safe to interpret as a missing file. Propagate I/O errors.
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _journal_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    return record


def restore_binding(data):
    if not isinstance(data,dict):raise ValueError(tr('Falló la verificación.'))
    if 'r1' not in data:return None
    if data.pop('format',None)!='SavePhoenix-R1':raise ValueError(tr('Falló la verificación.'))
    link=data.pop('r1')
    if (not isinstance(link,list) or len(link)!=3 or
            not all(isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h) for h in link)):
        raise ValueError(tr('Falló la verificación.'))
    return link


def recovery_moves(items, *, suffix=None):
    marker = journal(items)
    pending = tr('Hay una restauración pendiente. Revisá la carpeta de partidas.')
    check(marker)
    if not marker.is_file():
        raise ValueError(pending)
    try:
        record = json.loads(marker.read_text(encoding='utf-8'), object_pairs_hook=_journal_fields)
    except (ValueError, RecursionError) as exc:
        raise ValueError(pending) from exc
    restore_binding(record)
    if set(record) != {'token', 'present'}:
        raise ValueError(pending)
    token, present = record['token'], record['present']
    if (not isinstance(token, str) or not re.fullmatch('[a-f0-9]{16}', token)
            or not isinstance(present, list) or len(present) != len(items)
            or not all(type(v) is bool for v in present)):
        raise ValueError(pending)

    # Validate the entire set before moving even the first destination.
    moves = []
    for (p, kind), existed in zip(items, present):
        old = previous(p, token)
        current = _entry(p) is not None
        saved = _entry(old) is not None
        if (kind not in ('folder', 'file') or not p.parent.is_dir()
                or (saved and not existed) or (existed and not saved and not current)):
            raise ValueError(pending)
        for path, found in ((p, current), (old, saved)):
            if found:
                check(path)
                if not (path.is_dir() if kind == 'folder' else path.is_file()):
                    raise ValueError(tr('Revisá las ubicaciones y su orden.'))
        if existed and not saved:
            continue  # Not yet moved, or already recovered on a previous attempt.
        if current:
            interrupted = p.with_name(p.name + '.interrumpida-' + (suffix or uuid.uuid4().hex[:10]))
            if _entry(interrupted) is not None:
                raise ValueError(pending)
            moves.append((p, interrupted))
        if saved:
            moves.append((old, p))
    return token, moves


def recover_set(items, check_record=None):
    marker = journal(items)
    if _entry(marker) is None:
        return
    if check_record: check_record()
    _, moves = recovery_moves(items)
    for source, dest in moves:
        if check_record: check_record()
        source.rename(dest)
    if check_record: check_record()
    marker.unlink()


def _publish_journal(marker, token, present, record=None):
    tmp = marker.with_suffix('.' + token)
    created = None
    try:
        with tmp.open('x', encoding='utf-8') as stream:
            created = os.fstat(stream.fileno())
            data=dict(token=token,present=present)
            if record:record.bind(data,created)
            json.dump(data, stream)
            stream.flush()
            os.fsync(stream.fileno())
        if record:
            record.prepare(tmp, created, marker, data)
        if _entry(marker) is not None:
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        tmp.rename(marker)
    except Exception:
        if created is not None:
            current = _entry(tmp)
            if current is not None and os.path.samestat(created, current):
                tmp.unlink(missing_ok=True)
        raise


def physical_path(path):
    """Pin each ancestor as well as the leaf. Only the leaf may be absent."""
    chain = []
    for p in (*reversed(path.parents), path):
        st = _entry(p)
        if st is None and p == path:
            chain.append(None)
        elif (not st or not st.st_ino or p.is_symlink()
              or getattr(st, 'st_file_attributes', 0) & 1024):
            raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
        else:
            chain.append((st.st_dev, st.st_ino))
    return tuple(chain)


def cleanup_stage(base, pin):
    try:
        if physical_path(base) == pin:
            shutil.rmtree(base)
    except (ValueError, OSError):
        pass  # A displaced staging tree is not ours to remove.


class ReviewedSwap:
    """Track only our own renames after the last read-only remote check."""
    def __init__(self, guard, items, stages, old):
        self.guard = guard
        self.paths = {}
        self.changed = set()
        self.check_record = None
        for (dest, kind), (stage, _), previous_path in zip(items, stages, old):
            if _entry(previous_path) is not None:
                raise FileExistsError()
            for path in (dest, stage, previous_path):
                self.paths[path] = self.state(path, kind)
            if self.paths[previous_path][1][-1] is not None:
                raise FileExistsError()

    @classmethod
    def for_recovery(cls, guard, targets):
        swap = cls(guard, (), (), ())
        swap.paths = targets.copy()
        return swap

    @staticmethod
    def state(path, kind):
        pin = physical_path(path)
        contents = fingerprints([(path, kind)]) if pin[-1] is not None else None
        return kind, pin, contents

    def check(self, *, rollback=False):
        if not rollback:
            self.guard()
        for path, expected in self.paths.items():
            kind, pin, _ = expected
            if rollback and path not in self.changed and pin[-1] is not None:
                continue
            if self.state(path, kind) != expected:
                raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))

        if self.check_record:
            self.check_record()

    def move(self, source, dest):
        self.check()
        kind, src, contents = self.paths[source]
        _, target, _ = self.paths[dest]
        if src[-1] is None or target[-1] is not None:
            raise ValueError(tr('Falló la verificación.'))
        source.rename(dest)
        self.paths[dest] = kind, target[:-1] + (src[-1],), contents
        self.paths[source] = kind, src[:-1] + (None,), None
        self.changed.update((source, dest))


def restore_set(items, archive, files, before, guard, *, record, precommit=None):
    """Stage on each destination volume, then journal one reversible transaction."""
    stages = []
    pins = {}
    token = uuid.uuid4().hex[:16]
    marker = journal(items)
    try:
        for dest, kind in items:
            base = Path(tempfile.mkdtemp(dir=dest.parent, prefix='.savephoenix-stage-'))
            if precommit:
                pins[base] = physical_path(base)
            stages.append((base / 'item', kind))
            if kind == 'folder':
                stages[-1][0].mkdir()
                if precommit:
                    pins[stages[-1][0]] = physical_path(stages[-1][0])
        for key in files:
            number, sep, rel = key.partition('/')
            if not sep or not number.isdecimal() or int(number) >= len(items):
                raise ValueError(tr('Ruta no válida'))
            root, kind = stages[int(number)]
            if precommit:
                anchor = root if kind == 'folder' else root.parent
                if physical_path(anchor) != pins[anchor]:
                    raise ValueError(tr('Falló la verificación.'))
            if kind == 'file':
                if rel != 'slot':
                    raise ValueError(tr('Ruta no válida'))
                out = root
            else:
                out = root / rel
                if root not in out.resolve().parents:
                    raise ValueError(tr('Ruta no válida'))
                out.parent.mkdir(parents=True, exist_ok=True)
            with archive.open('data/' + key) as src, out.open('xb') as dst:
                if precommit and kind == 'file':
                    pins[root] = physical_path(root)
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        swap = None
        if precommit:
            if any(physical_path(base) != pin for base, pin in pins.items()):
                raise ValueError(tr('Falló la verificación.'))
            swap = ReviewedSwap(guard, items, stages, [previous(p, token) for p, _ in items])
        if fingerprints(stages) != files or fingerprints(items) != before:
            raise ValueError(tr('Falló la verificación.'))
        if swap:
            precommit()
            swap.check()
        elif guard:
            guard()
        present = [_entry(p) is not None for p, _ in items]
        if any(_entry(previous(p, token)) is not None for p, _ in items):
            raise FileExistsError()
        record.clear()
        _publish_journal(marker, token, present, record)
        record.check()
        if swap:
            swap.check_record = record.check
        try:
            for (p, _), (stage, _), exists in zip(items, stages, present):
                if swap:
                    if exists:
                        swap.move(p, previous(p, token))
                    if swap.paths[stage][1][-1] is not None:
                        swap.move(stage, p)
                else:
                    if guard:
                        guard()
                    if exists:
                        record.check()
                        p.rename(previous(p, token))
                    if stage.exists():
                        record.check()
                        stage.rename(p)
            if swap:
                swap.check()
            else:
                record.check()
        except Exception:
            if record.transaction:raise
            if swap:
                swap.check(rollback=True)
            recover_set(items, record.check)
            raise
        # After the last complete check, only the empty staging paths are
        # retired. Their temporary parents disappear before the Drive callback.
        if record.transaction and record.transaction.defer:
            for stage,_ in stages:
                if swap.paths[stage][1][-1] is not None:raise ValueError(tr('Falló la verificación.'))
                del swap.paths[stage]
        record.finish(swap)
        return next((previous(p, token) for (p, _), exists in zip(items, present) if exists),
                    items[0][0].parent)
    finally:
        for stage, _ in stages:
            if precommit:
                try:
                    if _entry(stage) is None or physical_path(stage) == pins.get(stage):
                        cleanup_stage(stage.parent, pins[stage.parent])
                except (ValueError, OSError):
                    pass
            else:
                shutil.rmtree(stage.parent, ignore_errors=True)


def manual_data(g):
    return g.get('category') in ('application', 'documents')


def check_private_name(name):
    value = unicodedata.normalize('NFKC', name).casefold().rstrip(' .')
    compact = re.sub(r'[\W_]', '', value)
    if (value in {'.ssh','.gnupg','.aws','.azure','.kube','.docker','.config','.git',
                   '.npmrc','.netrc','.pypirc','wallet.dat','key4.db','cert9.db'}
            or value.startswith(('.env','id_rsa','id_ed25519','id_dsa','id_ecdsa','~$'))
            or value.endswith(('.pem','.pfx','.p12','.key','.ppk','.kdbx','.kdb','.jks','.lock','.p8','.gpg','.rdp','.ovpn'))
            or any(word in compact for word in (
                'password','passphrase','passwd','contrasena','contraseña','senha','credential',
                'credencial','token','secret','apikey','privatekey','accesskey','keychain',
                'keystore','oauth','claveprivada','chaveprivada','authdata','authenticator',
                'login','cookie','session','localstorage','keyfile','autofill','webdata','localstate',
                'chrome','chromium','firefox','mozilla','bravesoftware','operasoftware','vivaldi',
                'browser','lastpass','bitwarden','keepass','vault','keyring'))
            or compact in {'edge','opera','operagx','brave','safari','userdata','profiles','wallet','auth','keys'}):
        raise ValueError(tr('La selección contiene datos sensibles o archivos de bloqueo. Elegí otro destino.'))


def validate_manual_path(path, *, removable=False):
    if not path.is_absolute() or '..' in path.parts or path.drive.startswith('\\\\'):
        raise ValueError(tr('Elegí un archivo o una carpeta específica en un disco local.'))
    if os.name == 'nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in ((2,3) if removable else (3,)):
            raise ValueError(tr('Elegí un archivo o una carpeta específica en un disco local.'))
    for p in reversed([path,*path.parents]):
        if p != path or os.path.lexists(p):
            check(p)
            if getattr(p.lstat(),'st_file_attributes',0) & 1024:
                raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
    home = Path.home().resolve()
    location = path.resolve()
    broad = {'users','usuarios','documents','documentos','downloads','descargas','desktop',
             'escritorio','pictures','videos','music','appdata','local','locallow','roaming',
             'windows','program files','program files (x86)','programdata','onedrive','public',
             'saved games','my games','bibliotecas','system32','home'}
    if (location == home or location in home.parents or location == location.parent
            or location.name.casefold() in broad
            or location.parent.name.casefold() in {'users','usuarios','home'}
            or location in Path(__file__).resolve().parents):
        raise ValueError(tr('Elegí un archivo o una carpeta específica en un disco local.'))
    for part in location.parts[1:]:
        check_private_name(part)
        if part.casefold() in {'windows','program files','program files (x86)','programdata',
                               'savephoenix','.partidas-cache','onedrive'} or part.casefold().startswith('onedrive - '):
            raise ValueError(tr('Elegí un archivo o una carpeta específica en un disco local.'))


def validate_feedback_path(path, profiles, *, removable=False):
    """Keep manual diagnostic exports out of monitored and replicated trees."""
    from collections.abc import ValuesView
    # An exhausted iterator must never look like an empty profile list on retry.
    if (not isinstance(profiles, (list, tuple, ValuesView))
            or str(path).startswith('//') or ':' in str(path)[len(path.anchor):]):
        raise PermissionError()
    validate_manual_path(path,removable=removable)
    _exclude_profile_paths(path,profiles)


def _exclude_profile_paths(path,profiles):
    destination = path.resolve()
    ancestors = [parent.stat() for parent in path.parents]

    def exclude(folder):
        if not folder.is_absolute() or destination.is_relative_to(folder.resolve()):
            raise PermissionError()
        try:
            info = folder.stat()
        except FileNotFoundError:
            return
        # Volume GUIDs, drive letters and aliases can denote the same directory.
        if any(os.path.samestat(info, parent) for parent in ancestors):
            raise PermissionError()

    exclude(Path.home()/'.savephoenix-imports')
    exclude(Path.home()/'.partidas-cache')
    try:
        for profile in profiles:
            locations = roots(profile)
            if not locations:
                raise PermissionError()
            for folder, _ in locations:
                exclude(folder)
            for key in ('save', 'cloud', 'mirror'):
                if profile.get(key):
                    exclude(Path(profile[key]))
            if profile.get('external') is not None:
                from intercambio import external_folder
                exclude(external_folder(profile['external']))
    except (KeyError, TypeError, AttributeError, RuntimeError) as exc:
        raise PermissionError() from exc


def check_closed_file(path):
    if os.name != 'nt':
        return
    # A read-only probe with no sharing catches open handles without launching the app.
    import ctypes
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE)
    create.restype = w.HANDLE
    handle = create(str(path), 0x80000000, 0, None, 3, 0, None)
    if handle == w.HANDLE(-1).value:
        raise ValueError(tr('Cerrá la aplicación y revisá los permisos del archivo.'))
    kernel.CloseHandle(w.HANDLE(handle))


def check_manual_tree(g):
    """Preflight before reading contents. Do not follow links or skip sensitive children."""
    validate_roots(g)
    def visit(p):
        check_private_name(p.name)
        check(p)
        stat = p.lstat()
        if getattr(stat,'st_file_attributes',0) & 1024:
            raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
        if p.is_dir():
            for child in p.iterdir():
                visit(child)
        elif not p.is_file() or stat.st_nlink != 1:
            raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))
        else:
            check_closed_file(p)
    for path,kind in roots(g):
        if kind == 'folder' or os.path.lexists(path):
            visit(path)
