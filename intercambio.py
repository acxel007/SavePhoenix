"""Append-only folder exchange and background session handling."""
import os
from functools import lru_cache
from pathlib import Path
import tempfile

import nube
from idiomas import tr
from ubicaciones import check, hash_file


def stamp(p):
    stat = p.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=4096)
def cached_digest(path, signature, algorithm):
    # Only for polling existing, immutable archives. Manual sync and restore
    # always read the content. No paths or file data are persisted here.
    value = hash_file(path) if algorithm == 'sha256' else nube._checksum(path)
    if stamp(path) != signature:
        raise ValueError(tr('Falló la verificación.'))
    return value


def compare(path, algorithm, background):
    if background:
        return cached_digest(path, stamp(path), algorithm)
    return hash_file(path) if algorithm == 'sha256' else nube._checksum(path)


def copy_missing(source, target, guard, background=False, compared=None):
    check(source)
    check(target)
    for original in sorted(source.glob('PG-*.zip')):
        if not nube.VERSION.fullmatch(original.name):
            continue
        if compared is not None and original.name in compared:
            continue
        guard()
        check(original)
        dest = target / original.name
        if os.path.lexists(dest):
            check(dest)
            if dest.stat().st_size != original.stat().st_size or compare(dest, 'sha256', background) != compare(original, 'sha256', background):
                raise ValueError(tr('Copia diferente con el mismo nombre.'))
            if compared is not None:
                compared.add(original.name)
            continue
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=target, delete=False, suffix='.partial') as out:
                tmp = Path(out.name)
                with original.open('rb') as src:
                    for chunk in iter(lambda: src.read(1024 * 1024), b''):
                        guard()
                        out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if hash_file(tmp) != hash_file(original):
                raise ValueError(tr('Falló la verificación.'))
            guard()
            # On Windows rename fails if the target appeared meanwhile.
            if os.name == 'nt':
                tmp.rename(dest)
            else:
                os.link(tmp, dest)
            if compared is not None:
                compared.add(original.name)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)


def exchange(profile, connection, guard, background=False):
    guard()
    if profile.get('trial') or profile.get('mode') == 'off':
        raise ValueError(tr('Sincronización en pausa.'))
    cache = Path(profile['cloud'])
    check(cache)
    if 'account' in profile:
        if not connection:
            connection = nube.connect(False)
        if not connection:
            raise ValueError(tr('Conectá la cuenta de Google original.'))
        nube.sync(connection, profile, guard, checksum=lambda p: compare(p, 'md5', background))
    elif profile.get('mirror'):
        mirror = Path(profile['mirror'])
        compared = set()
        copy_missing(mirror, cache, guard, background, compared)
        copy_missing(cache, mirror, guard, background, compared)
    return connection


def connected(g):
    return bool(g.get('account') or g.get('mirror'))


def due(g, now, retry):
    return (connected(g) and not g.get('trial') and g.get('mode') != 'off'
            and not g.get('pending_backup') and now >= retry
            and (g.get('pending_upload') or g.get('mode') != 'manual'))
