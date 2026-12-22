"""Static Windows save locations. Sources are references, never requested at runtime."""
import os
from pathlib import Path, PureWindowsPath
import re
import stat

_BG3 = ('1086940', 'LocalAppData', "Larian Studios/Baldur's Gate 3/PlayerProfiles/Public/Savegames/Story")

CATALOG = (
    dict(appid='413150', title='Stardew Valley', root='Roaming',
         relative='StardewValley/Saves',
         source='https://www.stardewvalley.net/missing-corrupt-save-file-troubleshooting-guide/'),
    dict(appid='427520', title='Factorio', root='Roaming', relative='Factorio/saves',
         source='https://wiki.factorio.com/Application_directory'),
    dict(appid='1091500', title='Cyberpunk 2077', root='Saved Games',
         relative='CD Projekt Red/Cyberpunk 2077',
         source='https://support.cdprojektred.com/en/cyberpunk%20/pc/sp-technical/issue/1706/where-are-my-game-saves-located'),
    dict(appid='292030', title='The Witcher 3: Wild Hunt', root='Documents',
         relative='The Witcher 3/gamesaves',
         source='https://support.cdprojektred.com/en/witcher-3/pc/sp-technical/issue/2599/how-do-i-perform-a-clean-install-of-the-game-1'),
    dict(appid='1145350', title='Hades II', root='Saved Games',
         relative='Hades II',
         source='https://www.supergiantgames.com/faqs/hades-ii/'),
    dict(appid='377160', title='Fallout 4', root='Documents',
         relative='My Games/Fallout4/Saves',
         source='https://help.bethesda.net/app/answers/detail/a_id/33403/'),
    dict(appid=_BG3[0], title="Baldur's Gate 3", root=_BG3[1], relative=_BG3[2],
         source='https://larian.com/support/faqs/retrieving-requested-files_81'),
    dict(appid='72850', title='The Elder Scrolls V: Skyrim (2011)', root='Documents',
         relative='My Games/Skyrim/Saves',
         source='https://help.bethesda.net/app/answers/detail/a_id/30598/'),
    dict(appid='1145360', title='Hades', root='Documents', relative='Saved Games/Hades',
         source='https://www.supergiantgames.com/faqs/hades/'),
    dict(appid='237930', title='Transistor', root='Documents', relative='Saved Games/Transistor',
         source='https://www.supergiantgames.com/faqs/transistor/'),
)

_FOLDERS = {
    'LocalAppData': 'F1B32785-6FBA-4FCF-9D55-7B8E7F157091',
    'Profile': '5E6C858F-0E22-4760-9AFE-EA3317B67173',
    'Roaming': '3EB685DB-65F9-4CF6-A03A-E3EF65729F3D',
    'Documents': 'FDD39AD0-238F-46AF-ADB4-6C85480369C7',
    'Saved Games': '4C5C32FF-BB9D-43B0-B5B4-2D72E54EAAA4',
}
_DEFAULTS = {'LocalAppData': 'AppData/Local', 'Roaming': 'AppData/Roaming', 'Documents': 'Documents', 'Saved Games': 'Saved Games'}


def _trusted_profile(profile, folder, kind='Roaming'):
    base = PureWindowsPath(profile)
    if kind == 'LocalAppData' and base.drive.upper() != 'C:':
        return False
    return (kind in _DEFAULTS and base.is_absolute() and bool(re.fullmatch(r'[A-Za-z]:', base.drive))
            and len(base.parts) == 3 and base.parts[1].casefold() == 'users'
            and base.name.casefold() not in ('..', 'default', 'public', 'all users', 'default user')
            and not base.name.endswith((' ', '.')) and not re.search(r'[<>:"|?*]', base.name)
            and PureWindowsPath(folder) == base / _DEFAULTS[kind])


def _known_folder(kind):
    import ctypes as c
    from uuid import UUID

    guid = (c.c_uint32 * 4).from_buffer_copy(UUID(_FOLDERS[kind]).bytes_le)
    get = c.windll.shell32.SHGetKnownFolderPath
    get.argtypes = [c.c_void_p, c.c_uint32, c.c_void_p, c.POINTER(c.c_void_p)]
    get.restype = c.c_long
    free = c.windll.ole32.CoTaskMemFree
    free.argtypes = [c.c_void_p]
    free.restype = None
    out = c.c_void_p()
    try:
        # KF_FLAG_DONT_VERIFY, current path of current user. Never request creation.
        if get(c.byref(guid), 0x4000, None, c.byref(out)) or not out.value:
            raise OSError('Known folder unavailable')
        return c.wstring_at(out)
    finally:
        if out.value:
            free(out)


def _root(kind):
    if os.name != 'nt' or kind not in _DEFAULTS:
        return None
    import ctypes
    profile, folder = _known_folder('Profile'), _known_folder(kind)
    if not _trusted_profile(profile, folder, kind):
        return None
    if ctypes.windll.kernel32.GetDriveTypeW(PureWindowsPath(profile).anchor) != 3:
        return None
    return Path(folder)


def locate(appid):
    """Return one exact match or decline. Never enumerate directories or open saves."""
    matches = [row for row in CATALOG if row['appid'] == appid]
    if len(matches) != 1 or matches[0]['root'] not in _DEFAULTS:
        return None
    row = matches[0]
    parts = row['relative'].split('/')
    # Only this fixed Public profile may use LocalAppData or the deeper template.
    if appid == _BG3[0] or row['root'] == _BG3[1]:
        if (appid, row['root'], row['relative']) != _BG3:
            return None
    elif not 1 <= len(parts) <= 3 or not all(
            re.fullmatch(r'[A-Za-z0-9_-]+(?: [A-Za-z0-9_-]+)*', p) for p in parts):
        return None
    if len(parts) == 1 and (row['root'], parts[0]) != ('Saved Games', 'Hades II'):
        return None
    try:
        root = _root(row['root'])
        if not root or not root.is_absolute() or '..' in root.parts:
            return None
        path = root.joinpath(*parts)
        for component in (*reversed(path.parents), path):
            info = component.lstat()
            if (not stat.S_ISDIR(info.st_mode)
                    or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                return None
        return row['title'], path
    except (OSError, AttributeError, ValueError):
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
