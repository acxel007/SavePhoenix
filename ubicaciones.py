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


def recover_set(items):
    marker = journal(items)
    if not os.path.lexists(marker):
        return
    check(marker)
    record = json.loads(marker.read_text(encoding='utf-8'))
    token, present = record['token'], record['present']
    if (not re.fullmatch('[a-f0-9]{16}', token) or len(present) != len(items)
            or not all(type(v) is bool for v in present)):
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    for (p, kind), existed in zip(items, present):
        old = previous(p, token)
        if existed and not os.path.lexists(old):
            if not os.path.lexists(p):
                raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
            continue
        if existed:
            check(old)
            if old.is_dir() != (kind == 'folder'):
                raise ValueError(tr('Revisá las ubicaciones y su orden.'))
        if os.path.lexists(p):
            check(p)
            p.rename(p.with_name(p.name + '.interrumpida-' + uuid.uuid4().hex[:10]))
        if existed:
            old.rename(p)
    marker.unlink()


def restore_set(items, archive, files, before, guard):
    """Stage on each destination volume, then journal one reversible transaction."""
    stages = []
    token = uuid.uuid4().hex[:16]
    marker = journal(items)
    try:
        for dest, kind in items:
            base = Path(tempfile.mkdtemp(dir=dest.parent, prefix='.savephoenix-stage-'))
            stages.append((base / 'item', kind))
            if kind == 'folder':
                stages[-1][0].mkdir()
        for key in files:
            number, sep, rel = key.partition('/')
            if not sep or not number.isdecimal() or int(number) >= len(items):
                raise ValueError(tr('Ruta no válida'))
            root, kind = stages[int(number)]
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
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        if fingerprints(stages) != files or fingerprints(items) != before:
            raise ValueError(tr('Falló la verificación.'))
        if guard:
            guard()
        present = [p.exists() for p, _ in items]
        if any(previous(p, token).exists() for p, _ in items):
            raise FileExistsError()
        tmp = marker.with_suffix('.' + token)
        with tmp.open('x', encoding='utf-8') as stream:
            json.dump(dict(token=token, present=present), stream)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.rename(marker)
        try:
            for (p, _), (stage, _), exists in zip(items, stages, present):
                if guard:
                    guard()
                if exists:
                    p.rename(previous(p, token))
                if stage.exists():
                    stage.rename(p)
            marker.unlink()
        except Exception:
            recover_set(items)
            raise
        return next((previous(p, token) for (p, _), exists in zip(items, present) if exists),
                    items[0][0].parent)
    finally:
        for stage, _ in stages:
            shutil.rmtree(stage.parent, ignore_errors=True)
