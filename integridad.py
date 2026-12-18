"""Read Beta 06 snapshots without extracting them or loading whole saves into RAM."""
import hashlib
import json
import re
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import PureWindowsPath

from idiomas import tr


def sha256(stream):
    # ZipExtFile must be read through to EOF for its CRC check.
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(block)
    return digest.hexdigest()


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(tr('Historial inválido.'))
    return obj


def validate_paths(names):
    seen = set()
    for name in names:
        parts = name.split('/')
        if (any(part in ('', '.', '..') or part.endswith((' ', '.'))
                or re.fullmatch(r'(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³])',
                                part.split('.')[0].rstrip().upper()) for part in parts)
                or any(ord(c) < 32 or c in '<>:"\\|?*' for c in name)):
            raise ValueError(tr('Ruta no válida'))
        path = PureWindowsPath(name)
        if path in seen:
            raise ValueError(tr('Ruta no válida'))
        seen.add(path)
    if any(parent in seen for path in seen for parent in path.parents):
        raise ValueError(tr('Ruta no válida'))


def manifest(archive):
    index = json.loads(archive.read('index.json'), object_pairs_hook=unique_object)
    files = index.get('files') if isinstance(index, dict) else None
    if not isinstance(files, dict) or not files:
        raise ValueError(tr('Respaldo vacío'))
    validate_paths(files)
    if any(not isinstance(h, str) or not re.fullmatch('[a-f0-9]{64}', h)
           for h in files.values()):
        raise ValueError(tr('Falló la verificación.'))
    expected = {'index.json'} | {'data/' + name for name in files}
    entries = archive.namelist()
    if len(entries) != len(expected) or set(entries) != expected:
        raise ValueError(tr('Falló la verificación.'))
    return files


def verify(path):
    try:
        with zipfile.ZipFile(path) as archive:
            files = manifest(archive)
            for name, expected in files.items():
                with archive.open('data/' + name) as stream:
                    if sha256(stream) != expected:
                        raise ValueError(tr('Falló la verificación.'))
            return files
    except (zipfile.BadZipFile, ValueError, KeyError, EOFError, zlib.error, RuntimeError) as exc:
        raise ValueError(tr('No se pudo verificar {name}. Conservá el ZIP y revisá otra versión.').format(
            name=path.name)) from exc


@dataclass(frozen=True)
class Preview:
    local: dict
    snapshot: dict

    def summary(self):
        added = len(self.snapshot.keys() - self.local.keys())
        removed = len(self.local.keys() - self.snapshot.keys())
        changed = sum(self.local[k] != self.snapshot[k] for k in self.local.keys() & self.snapshot.keys())
        return tr('Archivos verificados: {total}\nNuevos: {added}    Modificados: {changed}    Sin cambios: {same}\nSolo en la carpeta anterior: {removed}').format(
            total=len(self.snapshot), added=added, changed=changed,
            same=len(self.snapshot)-added-changed, removed=removed)
