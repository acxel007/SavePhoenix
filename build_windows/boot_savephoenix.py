"""Launch the packaged UI with an isolated Python runtime."""
import ctypes
import os
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))


def diagnostics_dir():
    p = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")) / "SavePhoenix"
    p.mkdir(exist_ok=True, parents=True)
    return p


def self_test():
    import ssl
    import sqlite3
    from tempfile import TemporaryDirectory
    import tkinter
    from tkinter import ttk
    import google_auth_oauthlib
    import keyring
    import requests
    import Partidas
    import vigilancia
    from perfil_db import ProfileDB

    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise RuntimeError("Expected Windows x64")
    if vigilancia.snapshot([sys.executable]).get(sys.executable) is not True:
        raise RuntimeError("Could not initialize external game monitoring")
    with TemporaryDirectory() as tmp:
        home = Path(tmp)
        old = home / "legacy.json"
        old.write_text('{"Self-test":{"mode":"manual"}}', encoding="utf-8")
        legacy = old.read_bytes()
        db = ProfileDB(path=home / "settings.sqlite3", legacy_path=old, device="self-test")
        if db.load_games() != {"Self-test": {"mode": "manual"}} or old.read_bytes() != legacy:
            raise RuntimeError("Could not migrate a temporary profile")
    root = tkinter.Tk()
    try:
        root.withdraw()
        ttk.Label(root, text="SavePhoenix").pack()
        root.update()
        rows = [
            "SavePhoenix · self-test passed",
            f"Python {sys.version.split()[0]} / {sys.platform} x64",
            f"Tcl/Tk {root.tk.call('info', 'patchlevel')}",
            f"SSL {ssl.OPENSSL_VERSION}",
            f"SQLite {sqlite3.sqlite_version}: temporary profile migrated",
            f"Credential backend {type(keyring.get_keyring()).__module__}",
            "No account connected. No game data accessed.",
        ]
        (diagnostics_dir() / "self-test.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    finally:
        root.destroy()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--self-test"]:
            self_test()
        else:
            from Partidas import main
            main()
    except Exception as exc:
        try:
            frames = traceback.extract_tb(exc.__traceback__)
            lines = [type(exc).__name__] + [
                f"{Path(frame.filename).name}:{frame.lineno} ({frame.name})"
                for frame in frames
            ]
            (diagnostics_dir() / "startup-error.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass
        ctypes.windll.user32.MessageBoxW(
            0,
            "SavePhoenix no pudo iniciarse. / SavePhoenix failed to start.\n"
            "Para diagnóstico / For diagnostics: %LOCALAPPDATA%\\SavePhoenix\\startup-error.txt",
            "SavePhoenix",
            0x10,
        )
        sys.exit(1)
