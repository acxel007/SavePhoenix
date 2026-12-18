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
    import tempfile
    import tkinter
    from tkinter import ttk
    import google_auth_oauthlib
    import keyring
    import requests
    import Partidas
    import vigilancia

    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise RuntimeError("Expected Windows x64")
    if vigilancia.snapshot([sys.executable]).get(sys.executable) is not True:
        raise RuntimeError("Could not initialize external game monitoring")
    with tempfile.TemporaryDirectory() as td:
        save = Path(td) / "demo"
        backups = Path(td) / "backups"
        save.mkdir()
        backups.mkdir()
        profile = dict(save=str(save), cloud=str(backups))
        slot = save / "demo.sav"
        slot.write_bytes(b"first")
        Partidas.backup(profile)
        snapshot = backups / profile["id"]
        slot.write_bytes(b"second")
        preview = Partidas.preview_restore(profile, snapshot)
        old = Partidas.restore(profile, snapshot, manual=True, preview=preview)
        if slot.read_bytes() != b"first" or (old / slot.name).read_bytes() != b"second":
            raise RuntimeError("Temporary restore check failed")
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
            f"Credential backend {type(keyring.get_keyring()).__module__}",
            "Temporary backup, verification and restore passed.",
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
