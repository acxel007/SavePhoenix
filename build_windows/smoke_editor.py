"""Run with the extracted portable runtime on a Windows desktop."""

import sys, tempfile, json
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

sys.path.insert(0, str(Path(sys.executable).resolve().parents[1] / "app"))
import Partidas, idiomas


def children(w):
    for ch in w.winfo_children():
        yield ch
        yield from children(ch)


def click(w, title):
    btn = next(
        b
        for b in children(w)
        if isinstance(b, ttk.Button) and b.cget("text") == idiomas.tr(title)
    )
    btn.invoke()
    w.update()


def run(home, code):
    idiomas.current = code
    data = home / "Blue"
    data.mkdir()
    sample = data / "save.dat"
    sample.write_text("original")
    errors = []

    def test(w):
        def failure(kind, exc, tb):
            errors.append(exc)
            for dialog in w.winfo_children():
                if isinstance(dialog, tk.Toplevel):
                    dialog.destroy()

        w.report_callback_exception = failure
        w.update()

        def edit():
            dialog = next(d for d in w.winfo_children() if isinstance(d, tk.Toplevel))
            fields = [e for e in children(dialog) if type(e) is ttk.Entry]
            fields[0].insert(0, "Blue")
            click(dialog, "Siguiente")
            click(dialog, "+ Carpeta")
            click(dialog, "Siguiente")
            click(dialog, "Guardar configuración")

        w.after(300, edit)
        click(w, "Agregar juego")
        if errors:
            raise errors[0]
        click(w, "Respaldar ahora")
        cfg = json.loads((home / ".partidas-pg.json").read_text())["Blue"]
        assert cfg["mode"] == "manual" and cfg["id"]
        assert Path(cfg["cloud"], cfg["id"]).is_file()
        sample.write_text("later")
        w.event_generate("<F1>")
        w.update()
        dialog = next(d for d in w.winfo_children() if isinstance(d, tk.Toplevel))
        click(dialog, "Entendido")
        listing = next(x for x in children(w) if isinstance(x, ttk.Treeview))
        listing.selection_set(listing.get_children()[0])
        w.update()
        click(w, "Restaurar versión seleccionada")
        if errors:
            raise errors[0]
        assert sample.read_text() == "original"
        assert len(list(home.glob("Blue.previa-*"))) == 1
        if errors:
            raise errors[0]
        print("Editor, local save and confirmed restore OK", idiomas.current)
        w.destroy()

    with (
        patch.object(Path, "home", return_value=home),
        patch.object(tk.Tk, "mainloop", test),
        patch.object(filedialog, "askdirectory", return_value=str(data)),
        patch.object(messagebox, "askyesno", return_value=True),
        patch.object(messagebox, "showerror", side_effect=AssertionError),
    ):
        Partidas.main()


if __name__ == "__main__":
    for code in ("es", "en", "pt"):
        with tempfile.TemporaryDirectory() as temp:
            run(Path(temp), code)
