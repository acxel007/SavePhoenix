"""Build SavePhoenix for x64 Windows from a build host with Python 3.12+ and Go."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import struct
import subprocess
import tarfile
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
RUNTIME_SHA256 = "8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932"
# The build script can run directly without importing the UI or changing sys.path.
portable_name = runpy.run_path(str(SOURCE / "version_savephoenix.py"))["portable_name"]
LAUNCHER = "SavePhoenix.exe"
APP = ("Partidas.py", "rescate_local.py", "rescate_ui.py", "first_use.py", "idiomas.py", "mensajes.json", "nube.py", "vigilancia.py", "inicio_windows.py", "steam_local.py", "catalogo_local.py",
       "ubicaciones.py", "intercambio.py", "arcade.py", "perfil_db.py", "drive_folders.py", "diagnostico.py", "metricas.py", "version_savephoenix.py", "report_ui.py")


RECOVERY = (
    "abandon", "archive", "classifier", "closure", "continuation", "coordination",
    "decision", "dispatch", "drive_binding", "drive_catalog", "drive_eligibility",
    "drive_export", "drive_plan", "drive_review", "drive_root", "drive_stage",
    "empty_backup", "lineage", "local_backup", "metadata", "operations", "pending",
    "portable", "prepared", "registry", "rescue", "retirement", "session", "staging",
)


def hash_file(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pe_type(p, gui=False):
    with p.open("rb") as f:
        assert f.read(2) == b"MZ", p
        f.seek(60)
        f.seek(struct.unpack("<I", f.read(4))[0])
        header = f.read(94)
    assert header[:6] == b"PE\0\0\x64\x86" and header[24:26] == b"\x0b\x02", p
    if gui:
        assert header[92:94] == b"\x02\x00", p


def wheel_install(path, folder):
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            p = PurePosixPath(member.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in member.filename or any(
                part.endswith(".data") for part in p.parts
            ):
                raise ValueError(f"Unsupported wheel layout: {path.name}")
        archive.extractall(folder)


def desktop_resource():
    """Read only the owner-selected Desktop export. Do not copy the input file."""
    try:
        source = Path(os.environ["SAVEPHOENIX_DESKTOP_JSON"]).resolve(strict=True)
        if source.is_relative_to(SOURCE) or source.stat().st_size > 65536:
            raise ValueError()
        data = json.loads(source.read_text(encoding="utf-8-sig"))
        if set(data) != {"installed"}:
            raise ValueError()
        client = data["installed"]
        if client["project_id"] != os.environ["SAVEPHOENIX_PROJECT_ID"] or not client["project_id"]:
            raise ValueError()
        cid, value = client["client_id"], client["client_secret"]
        if not re.fullmatch(r"[0-9]+-[a-z0-9]+[.]apps[.]googleusercontent[.]com", cid):
            raise ValueError()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError()
        return json.dumps({"installed": {"client_id": cid, "client_secret": value}},
                          sort_keys=True).encode("ascii")
    except (KeyError, OSError, TypeError, ValueError):
        raise ValueError("Expected the external SavePhoenix Desktop export and matching project ID") from None


def stage_resources(stage, desktop=None):
    app = stage / "app"
    app.mkdir()
    for name in APP:
        shutil.copy2(SOURCE / name, app / name)
    package = app / "recovery_protocol"
    package.mkdir()
    # The source uses a namespace package. Keep packaged imports local to app.
    (package / "__init__.py").touch(exist_ok=False)
    source = SOURCE / package.name
    if source.is_symlink():
        raise ValueError("Unexpected recovery package link")
    for module in RECOVERY:
        path = source / (module + ".py")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Invalid recovery module: " + module)
        shutil.copy2(path, package)
    shutil.copy2(HERE / "boot_savephoenix.py", app)
    if desktop:
        (app / "credentials.desktop.json").write_bytes(desktop)
    docs = stage / "Guías"
    docs.mkdir()
    (docs / 'docs').mkdir()
    for item in (
        'GUIA.md', 'GUIDE.en.md', 'GUIDE.fr.md', 'GUIDE.de.md', 'GUIDE.zh-CN.md', 'GUIDE.ja.md', 'PRUEBA-RAPIDA.md', 'PRUEBAS.md', 'REFERENCIAS.md', 'UBICACIONES.md',
        'arcade.png', 'configurar-juego.png', 'drive-library.png', 'drive-ready.png',
        'google-account-menu.png', 'portable-zip.png', 'main.zh-CN.png', 'library.zh-CN.png', 'main.ja.png', 'library.ja.png',
    ):
        shutil.copy2(SOURCE / 'docs' / item, docs / 'docs' / item)
    (docs / 'docs' / 'voluntarios').mkdir()
    for name in ('TESTERS-PRIVADOS.md', 'TESTERS-PRIVADOS.en.md'):
        shutil.copy2(SOURCE / 'docs' / 'voluntarios' / name, docs / 'docs' / 'voluntarios' / name)
    (docs / 'build_windows').mkdir()
    shutil.copy2(HERE / 'README.md', docs / 'build_windows' / 'README.md')
    for name in ("LEEME.txt", "README.md", "README.en.md", "README.pt.md"):
        text=(SOURCE / name).read_text(encoding='utf-8')
        text=text.replace('](SHA256SUMS.txt)', '](https://github.com/acxel007/SavePhoenix/blob/main/SHA256SUMS.txt)')
        (docs / name).write_text(text,encoding='utf-8')
    intro = (HERE / "ABRIR.txt").read_text(encoding="utf-8")
    if desktop:
        intro = "PRUEBA AUTORIZADA CON GOOGLE · No distribuir. Incluye el cliente público Desktop.\n" + intro
    (stage / "ABRIR.txt").write_text(intro, encoding="utf-8")

def write_portable(stage, output, *, google_desktop=False):
    files = []
    client = stage / "app" / "credentials.desktop.json"
    for path in stage.rglob("*"):
        name = path.name.casefold()
        if path.is_symlink() or name in {"__pycache__", ".partidas-cache", ".savephoenix-imports", ".cache", ".partidas-pg.json"}:
            raise ValueError("Unexpected link or private cache in portable")
        if not path.is_file():
            continue
        if path != client and (re.match(r"(credentials|client_secret|tokens?|refresh_token).*\.(json|pickle|pkl|txt)$", name)
                               or name.endswith((".db", ".sqlite", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".pyc"))):
            raise ValueError("Unexpected private data in portable")
        files.append(path)
    if (client in files) != google_desktop:
        raise ValueError("Desktop configuration does not match the selected variant")
    final = output / portable_name(google_desktop)
    with zipfile.ZipFile(final, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(files):
            z.write(path, path.relative_to(stage.parent).as_posix())
    with zipfile.ZipFile(final) as z:
        if z.testzip() is not None:
            raise ValueError("Portable ZIP integrity check failed")
    (output / "SHA256SUMS.txt").write_text(f"{hash_file(final)}  {final.name}\n", encoding="ascii")
    return final


def assemble(opts):
    desktop = desktop_resource() if opts.google_desktop else None
    output = opts.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    lock = json.loads((HERE / "wheels-win-amd64.json").read_text(encoding="utf-8"))
    if hash_file(opts.runtime) != RUNTIME_SHA256:
        raise ValueError("Downloaded CPython archive SHA-256 mismatch")
    for row in lock:
        wheel = opts.wheels / row["name"]
        if hash_file(wheel) != row["sha256"]:
            raise ValueError(f"Wheel SHA-256 mismatch: {wheel.name}")
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        scratch = Path(scratch)
        stage = scratch / "SavePhoenix"
        stage.mkdir()
        runtime = stage / "runtime"
        with tarfile.open(opts.runtime, "r:gz") as source:
            source.extractall(scratch, filter="data")
        (scratch / "python").rename(runtime)
        lib = runtime / "Lib"
        dlls = runtime / "DLLs"
        site = lib / "site-packages"
        for relative in (
            "include", "libs", "Scripts", "Lib/idlelib", "Lib/turtledemo", "Lib/ensurepip",
            "Lib/site-packages/pip", "tcl/tix8.4.3", "tcl/tk8.6/demos", "tcl/nmake",
        ):
            target = runtime / relative
            if target.exists():
                shutil.rmtree(target)
        for d in sorted(runtime.rglob("__pycache__"), key=lambda x: len(x.parts), reverse=True):
            shutil.rmtree(d)
        for d in site.glob("pip-*.dist-info"):
            shutil.rmtree(d)
        for d in dlls.glob("_test*.pyd"):
            d.unlink()
        for d in (runtime / "tcl").rglob("*.lib"):
            d.unlink()
        for row in lock:
            wheel_install(opts.wheels / row["name"], site)
        stage_resources(stage, desktop)
        notices = stage / "Licencias"
        shutil.copytree(HERE / "notices", notices)
        shutil.copy2(runtime / "LICENSE.txt", notices / "CPython-LICENSE.txt")
        shutil.copy2(runtime / "tcl" / "tk8.6" / "license.terms", notices / "Tk-LICENSE.txt")
        for info in site.glob("*.dist-info"):
            candidates = [p for p in info.rglob("*") if p.is_file() and any(
                q in p.name.casefold() for q in ("license", "copying", "notice", "copyright")
            )]
            if not candidates:
                raise RuntimeError(f"No license notice in shipped distribution: {info.name}")
            for p in candidates:
                dest = notices / info.name / p.relative_to(info)
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(p, dest)
        shutil.copy2(HERE / "wheels-win-amd64.json", notices / "wheels.json")
        env = os.environ | {
            "GOOS": "windows", "GOARCH": "amd64", "CGO_ENABLED": "0", "GOTOOLCHAIN": "local",
            "GOCACHE": str(scratch / "go-cache"),
        }
        subprocess.run(
            [opts.go, "build", "-trimpath", "-ldflags", "-s -w -H windowsgui",
             "-o", str(stage / LAUNCHER), str(HERE / "main_windows.go")],
            env=env, check=True,
        )
        for p in (stage / LAUNCHER, runtime / "pythonw.exe"):
            pe_type(p, gui=True)
        for p in (
            runtime / "python.exe", runtime / "python313.dll", runtime / "vcruntime140.dll",
            dlls / "_tkinter.pyd", dlls / "_ssl.pyd", dlls / "libssl-3-x64.dll",
            dlls / "libcrypto-3-x64.dll", dlls / "tcl86t.dll", dlls / "tk86t.dll",
            dlls / "_sqlite3.pyd", dlls / "sqlite3.dll",
        ):
            pe_type(p)
        for p in (
            runtime / "tcl" / "tcl8.6" / "init.tcl", runtime / "tcl" / "tk8.6" / "tk.tcl",
            lib / "encodings" / "__init__.py", site / "certifi" / "cacert.pem",
        ):
            assert p.is_file(), p
        final = write_portable(stage, output, google_desktop=opts.google_desktop)
        if opts.keep_stage:
            target = output / "SavePhoenix"
            if target.exists():
                shutil.rmtree(target)
            stage.rename(target)
        print(f"{final} {final.stat().st_size:,} bytes | SHA256 {hash_file(final)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--go", default="go")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keep-stage", action="store_true")
    parser.add_argument("--google-desktop", action="store_true",
                        help="Build a test portable using the owner-provided SavePhoenix Desktop client")
    assemble(parser.parse_args())
