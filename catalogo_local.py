"""Static Windows save locations. Sources are references, never requested at runtime."""
import os
from pathlib import Path, PureWindowsPath
import re
import stat

CATALOG = (
    dict(appid='413150', title='Stardew Valley', root='Roaming',
         relative='StardewValley/Saves',
         source='https://www.stardewvalley.net/missing-corrupt-save-file-troubleshooting-guide/'),
    dict(appid='427520', title='Factorio', root='Roaming', relative='Factorio/saves',
         source='https://wiki.factorio.com/Application_directory'),
)


def _trusted_profile(profile, roaming):
    base = PureWindowsPath(profile)
    return (base.is_absolute() and re.fullmatch(r'[A-Za-z]:', base.drive)
            and len(base.parts) >= 3 and '..' not in base.parts
            and PureWindowsPath(roaming) == base / 'AppData' / 'Roaming')


def _roaming():
    if os.name != 'nt':
        return None
    import ctypes
    # Current user shell folders, without CSIDL_FLAG_CREATE or environment expansion here.
    def folder(csidl):
        out = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl | 0x4000, None, 0, out):
            raise OSError()
        return out.value
    profile, roaming = folder(0x28), folder(0x1a)
    if not _trusted_profile(profile, roaming):
        return None
    root = Path(roaming)
    if ctypes.windll.kernel32.GetDriveTypeW(root.anchor) != 3:  # DRIVE_FIXED
        return None
    return root


def locate(appid):
    """Return one exact match or decline. Never enumerate directories or open saves."""
    matches = [row for row in CATALOG if row['appid'] == appid]
    if len(matches) != 1 or matches[0]['root'] != 'Roaming':
        return None
    row = matches[0]
    parts = row['relative'].split('/')
    if len(parts) != 2 or not all(re.fullmatch('[A-Za-z0-9_-]+', p) for p in parts):
        return None
    try:
        root = _roaming()
        if not root or not root.is_absolute() or '..' in root.parts:
            return None
        path = root.joinpath(*parts)
        for component in (*reversed(path.parents), path):
            info = component.lstat()
            if (not stat.S_ISDIR(info.st_mode)
                    or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                return None
        return row['title'], path
    except OSError:
        return None


def candidates(guard, *, appid=None, advanced=False):
    """Only the explicit AppID fallback can suggest a folder without Steam."""
    import steam_local
    guard()
    rows = [dict(steam_id=r['appid']) for r in CATALOG
            if appid is None or r['appid'] == appid]
    if advanced:
        if not appid:
            return []
    else:
        try:
            if not steam_local.idle():
                raise ValueError
            rows = list(steam_local.installed(rows, guard))
        except (ImportError, FileNotFoundError):
            return []
    found = []
    for row in rows:
        guard()
        key = row['steam_id']
        match = locate(key)
        if match:
            found.append((key, *match))
    guard()
    return found
