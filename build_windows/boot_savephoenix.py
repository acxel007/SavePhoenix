"""Launch the packaged UI with an isolated Python runtime."""
import ctypes
import os
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parent))


def diagnostics_dir():
    p = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")) / "SavePhoenix"
    from diagnostico import diagnostic_directory
    return diagnostic_directory(p)


def _previous(path):
    """Only replace a recognized report, never an arbitrary file at this name."""
    import re
    import stat
    from diagnostico import _plain
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not _plain(info, stat.S_ISREG) or info.st_nlink != 1 or info.st_size > 2048:
        raise OSError
    with path.open("rb") as source:
        if not os.path.samestat(info, os.fstat(source.fileno())):
            raise OSError
        data = source.read(2049)
    text = data.decode("utf-8").replace("\r\n", "\n")
    legacy = (r"SavePhoenix · self-test passed\nPython [^\n]+ / win32 x64\n"
              r"Tcl/Tk [^\n]+\nSSL [^\n]+\nSQLite [^\n]+: temporary profile migrated\n"
              r"Credential backend [^\n]+\nNo account connected\. No game data accessed\.\n")
    current = (r"SavePhoenix self-test v1\nVersion: [\w .()+-]{1,64}\n"
               r"UTC: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z\n"
               r"Status: (STARTED|PASS|FAIL (STARTUP|MONITOR|SQLITE|BACKUP|TK))\n")
    if not (re.fullmatch(current, text) or re.fullmatch(legacy, text)):
        raise OSError
    return data


def _publish(path, data, expected):
    from tempfile import NamedTemporaryFile
    from diagnostico import diagnostic_directory
    directory = diagnostic_directory(path.parent)
    tmp = NamedTemporaryFile(dir=directory, prefix=".self-test-", delete=False)
    staged = Path(tmp.name)
    identity = os.fstat(tmp.fileno())
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        diagnostic_directory(directory)
        if (not os.path.samestat(identity, staged.lstat()) or _previous(staged) != data
                or _previous(path) != expected):
            raise OSError
        os.replace(staged, path)
    except BaseException:
        try:
            diagnostic_directory(directory)
            if os.path.samestat(identity, staged.lstat()):
                staged.unlink()
        except OSError:
            pass
        raise


def _startup():
    import ssl
    import nube
    import Partidas
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise RuntimeError
    from keyring.backends.Windows import WinVaultKeyring
    backend = nube._oauth_components()[0]
    # WinVault checks its platform dependencies in priority, without opening the vault.
    if not isinstance(backend, WinVaultKeyring) or not backend.priority > 0:
        raise RuntimeError


def _monitor():
    import vigilancia
    if vigilancia.snapshot([sys.executable]).get(sys.executable) is not True:
        raise RuntimeError


def _sqlite():
    from tempfile import TemporaryDirectory
    from perfil_db import ProfileDB
    with TemporaryDirectory() as tmp:
        home = Path(tmp)
        old = home / "legacy.json"
        old.write_text('{"Self-test":{"mode":"manual"}}', encoding="utf-8")
        legacy = old.read_bytes()
        db = ProfileDB(path=home / "settings.sqlite3", legacy_path=old, device="self-test")
        if db.load_games() != {"Self-test": {"mode": "manual"}} or old.read_bytes() != legacy:
            raise RuntimeError


def _backup():
    from tempfile import TemporaryDirectory
    import Partidas
    with TemporaryDirectory() as tmp:
        save, cache = Path(tmp) / "demo", Path(tmp) / "history"
        save.mkdir()
        cache.mkdir()
        (save / "level.txt").write_bytes(b"demo")
        game = dict(save=str(save), cloud=str(cache), mode="manual")
        Partidas.backup(game)
        if Partidas.info(cache / game["id"])["files"] != game["base"]:
            raise RuntimeError


def _tk():
    import tkinter
    from tkinter import ttk
    root = tkinter.Tk()
    try:
        root.withdraw()
        ttk.Label(root, text="SavePhoenix").pack()
        root.update()
    finally:
        root.destroy()


def self_test():
    from datetime import datetime, timezone
    from version_savephoenix import VERSION
    path = diagnostics_dir() / "self-test.txt"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    header = f"SavePhoenix self-test v1\nVersion: {VERSION}\nUTC: {stamp}\nStatus: "
    started = (header + "STARTED\n").encode()
    _publish(path, started, _previous(path))
    result = "PASS"
    for code, check in (("STARTUP", _startup), ("MONITOR", _monitor), ("SQLITE", _sqlite),
                        ("BACKUP", _backup), ("TK", _tk)):
        try:
            check()
        except Exception:
            result = "FAIL " + code
            break
    _publish(path, (header + result + "\n").encode(), started)
    return result == "PASS"


def run_self_test():
    try:
        if self_test():
            return 0
        message = "Prueba fallida. Revisá self-test.txt. / Test failed. Check self-test.txt."
    except Exception:
        message = ("No se pudo guardar el resultado. No confíes en informes anteriores.\n"
                   "Could not save the result. Disregard previous reports.")
    ctypes.windll.user32.MessageBoxW(0, message, "SavePhoenix", 0x10)
    return 1


def startup_error():
    try:
        from version_savephoenix import VERSION
        with (diagnostics_dir() / "startup-error-v1.txt").open("x", encoding="utf-8") as output:
            output.write(f"STARTUP_ERROR {VERSION}\n")
    except Exception:
        pass


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(run_self_test())
    try:
        from Partidas import main
        main()
    except Exception:
        startup_error()
        ctypes.windll.user32.MessageBoxW(
            0,
            "SavePhoenix no pudo iniciarse. / SavePhoenix failed to start.\n"
            "STARTUP_ERROR",
            "SavePhoenix",
            0x10,
        )
        sys.exit(1)
