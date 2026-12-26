"""Per-user sign-in registration. StartupApproved is advisory and read-only."""
import os
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from typing import NamedTuple

RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
APPROVED = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'
NAME = 'PartidasPG'


class State(NamedTuple):
    status: str
    command: str = ''
    previous: tuple | None = None
    approval: tuple | None = None
    permission: str = 'unknown'


def command():
    home = os.environ.get('SAVEPHOENIX_PORTABLE_HOME')
    if home:
        base = Path(home)
        if not (base/'runtime'/'pythonw.exe').is_file() or not (base/'app'/'boot_savephoenix.py').is_file():
            return ''
        paths = [base / 'SavePhoenix.exe']
    elif getattr(sys, 'frozen', False):
        paths = [Path(sys.executable)]
    else:
        paths = [Path(sys.executable).with_name('pythonw.exe'), Path(__file__).resolve().with_name('Partidas.py')]
    if not all(p.is_absolute() and p.is_file() for p in paths):
        return ''
    value = subprocess.list2cmdline([*map(str, paths), '--minimized'])
    return value if len(value.encode('utf-16-le')) < 520 else ''


def _read(reg, key):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key, 0, reg.KEY_QUERY_VALUE) as handle:
            return reg.QueryValueEx(handle, NAME)
    except FileNotFoundError:
        return None


def _moved(value):
    # Recognize only our exact legacy portable command, never another live install.
    path = value.removesuffix(' --minimized').strip('"')
    win = PureWindowsPath(path)
    if (not win.is_absolute() or len(win.drive) != 2 or win.name != 'SavePhoenix.exe'
            or '"' in path or ':' in path[2:] or '..' in win.parts or str(win) != path
            or subprocess.list2cmdline([path, '--minimized']) != value):
        return False
    try:
        Path(path).stat()
    except FileNotFoundError:
        return True
    return False


def inspect(reg=None):
    if reg is None:
        if sys.platform != 'win32':
            return State('unavailable')
        import winreg as reg
    try:
        cmd = command()
        if not cmd:
            return State('unavailable')
        old = _read(reg, RUN)
        approval = _read(reg, APPROVED)
        if old and old != (cmd, reg.REG_SZ):
            if old[1] != reg.REG_SZ or not _moved(old[0]):
                return State('foreign')
            status = 'moved'
        else:
            status = 'registered' if old else 'off'
        permission = 'unknown'
        if approval:
            data, kind = approval
            code = int.from_bytes(data[:4], 'little') if kind == reg.REG_BINARY and len(data) == 12 else None
            permission = {2: 'allowed', 3: 'blocked'}.get(code, 'unknown')
        return State(status, cmd, old, approval, permission)
    except (OSError, ValueError):
        return State('error')


def _write(reg, handle, value):
    if value is None:
        reg.DeleteValue(handle, NAME)
    else:
        reg.SetValueEx(handle, NAME, 0, value[1], value[0])


def apply(before, reg=None, *, remove_stale=False):
    if reg is None:
        import winreg as reg
    if before.status not in ('off', 'registered', 'moved') or inspect(reg) != before:
        raise OSError()
    if remove_stale and before.status != 'moved':
        raise OSError()
    target = None if remove_stale or before.status == 'registered' else (before.command, reg.REG_SZ)
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN, 0, reg.KEY_QUERY_VALUE | reg.KEY_SET_VALUE) as handle:
        if inspect(reg) != before:
            raise OSError()
        _write(reg, handle, target)
        try:
            if _read(reg, RUN) != target:
                raise OSError()
        except OSError:
            # Never revert over an unexpected third-party value.
            if _read(reg, RUN) == target:
                _write(reg, handle, before.previous)
            raise
