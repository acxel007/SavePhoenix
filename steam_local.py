"""Bounded, read-only checks for explicitly associated Steam AppIDs."""
from pathlib import Path
import re

from ubicaciones import check


def valid(value):
    return isinstance(value, str) and bool(re.fullmatch('[1-9][0-9]{0,9}', value)) and int(value) < 2**32


def _read(path):
    if not path.is_absolute() or path.drive.startswith('\\\\'):
        raise ValueError
    if path.drive:
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) not in (2, 3):
            raise ValueError
    for parent in reversed(path.parents):
        check(parent)
    check(path)
    if not path.is_file():
        raise ValueError
    with path.open('rb') as stream:
        data = stream.read(524289)
    if len(data) > 524288:
        raise ValueError
    return data.decode('utf-8-sig')


def _steam():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
        return Path(winreg.QueryValueEx(key, 'SteamPath')[0])


def idle():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            return int(winreg.QueryValueEx(key, 'RunningAppID')[0]) == 0
    except FileNotFoundError:
        return True  # Steam also removes this value on exit.
    except (OSError, ValueError):
        return False


def libraries():
    home = _steam()
    result = [home/'steamapps']
    try:
        text = _read(result[0]/'libraryfolders.vdf')
        for value in re.findall(r'(?im)^\s*"path"\s*"([^"\r\n]+)"\s*$', text):
            folder = Path(value.replace('\\\\', '\\'))/'steamapps'
            if folder.is_absolute() and not folder.drive.startswith('\\\\') and '..' not in folder.parts and folder not in result:
                result.append(folder)
            if len(result) == 32:
                break
    except (OSError, ValueError):
        pass
    return result


def complete(base, appid):
    if not valid(appid):
        return False
    try:
        text = _read(base/f'appmanifest_{appid}.acf').strip()
        if not re.fullmatch(r'"AppState"\s*\{.*\}', text, re.S | re.I):
            return False
        # Read only top-level scalar fields, never nested depot settings.
        if text.count('{') != text.count('}'):
            return False
        fields = {}
        for key, value in re.findall(r'"([^"]+)"\s*"([^"]*)"', text.split('{',1)[1].split('{',1)[0]):
            key = key.lower()
            if key in fields:
                return False
            fields[key] = value
        if fields['appid'] != appid or fields['stateflags'] != '4' or int(fields['buildid']) <= 0:
            return False
        for total_key, done_key in (('bytestodownload','bytesdownloaded'),('bytestostage','bytesstaged')):
            total = int(fields.get(total_key, '0'))
            if total < 0 or total and int(fields.get(done_key, '0')) != total:
                return False
        name = fields['installdir']
        if not name or name in ('.','..') or any(c in name for c in '/\\:'):
            return False
        check(base/'common')
        folder = base/'common'/name
        check(folder)
        return folder.is_dir()
    except (OSError, ValueError, KeyError):
        return False


def unique(items):
    mapping = {}
    for item in items:
        appid = item.get('steam_id')
        if valid(appid):
            mapping[appid] = item if appid not in mapping else None
    return {key:item for key,item in mapping.items() if item}


def installed(items, guard):
    bases = libraries()
    for appid,item in unique(items).items():
        guard()
        if sum(complete(base,appid) for base in bases) == 1:
            yield item
