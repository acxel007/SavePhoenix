"""Append-only folder exchange and background session handling."""
import os
import re
from pathlib import Path
import tempfile

import nube
from idiomas import tr
from ubicaciones import check, hash_file


def copy_missing(source, target, guard):
    check(source)
    check(target)
    for original in sorted(source.glob('PG-*.zip')):
        if not nube.VERSION.fullmatch(original.name):
            continue
        guard()
        check(original)
        dest = target / original.name
        if os.path.lexists(dest):
            check(dest)
            if dest.stat().st_size != original.stat().st_size or hash_file(dest) != hash_file(original):
                raise ValueError(tr('Copia diferente con el mismo nombre.'))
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
            guard()
            if hash_file(tmp) != hash_file(original):
                raise ValueError(tr('Falló la verificación.'))
            guard()
            # On Windows rename fails if the target appeared meanwhile.
            if os.name == 'nt':
                tmp.rename(dest)
            else:
                os.link(tmp, dest)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)


def exchange(profile, connection, guard, *, db=None):
    guard()
    if profile.get('trial') or profile.get('mode') == 'off':
        raise ValueError(tr('Sincronización en pausa.'))
    cache = Path(profile['cloud'])
    check(cache)
    if 'account' in profile:
        if profile.get('folder_pending'):
            raise ValueError(tr('Carpeta de Drive pendiente. Se conserva el historial local.'))
        owner = profile['account']
        if db is None:
            from perfil_db import ProfileDB
            db = ProfileDB()
        if not owner or not db.allows_drive(owner, profile.get('drive_root')):
            raise ValueError(tr('Conectá la cuenta de Google original.'))
        if not connection:
            connection = nube.connect(False, owner, allow_legacy=db.last_account() is None)
        if not connection or connection[1]['permissionId'] != owner:
            raise ValueError(tr('Conectá la cuenta de Google original.'))
        if profile.get('drive_root'):
            import drive_folders
            drive_folders.sync(connection, profile, guard)
        else:
            # Legacy Drive layout remains readable until the user selects a new folder.
            nube.sync(connection, profile, guard)
    elif profile.get('mirror'):
        mirror = Path(profile['mirror'])
        copy_missing(mirror, cache, guard)
        copy_missing(cache, mirror, guard)
    return connection


def connected(g):
    return bool(g.get('account') or g.get('mirror'))


def due(g, now, retry):
    return (connected(g) and not g.get('folder_pending') and not g.get('trial') and g.get('mode') != 'off'
            and not g.get('pending_backup') and now >= retry
            and (g.get('pending_upload') or g.get('mode') != 'manual'))


def external_folder(binding):
    """Address the existing directory by Windows volume GUID, never by drive letter."""
    volume = binding['volume']
    if volume not in os.listvolumes():
        raise OSError('Volume unavailable')
    folder = Path(volume)
    for part in binding['parts']:
        if not part or part in ('.', '..') or any(c in part for c in '/\\:'):
            raise ValueError('Invalid volume path')
        folder /= part
        check(folder)
    if not folder.is_dir():
        raise OSError('Directory unavailable')
    return folder


def bind_external(folder):
    """Only accept an ordinary drive mount and an existing, unredirected folder."""
    if not re.fullmatch(r'[A-Za-z]:\\', folder.anchor):
        raise ValueError('Invalid drive')
    for volume in os.listvolumes():
        try:
            mounts = os.listmounts(volume)
        except OSError:
            continue
        if folder.anchor.lower() in (m.lower() for m in mounts):
            binding = dict(volume=volume, parts=list(folder.parts[1:]), pending=[])
            if external_folder(binding).samefile(folder):
                return binding
    raise OSError('Unknown volume')
