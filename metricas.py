"""Optional session totals. Only the UI thread starts and finishes measurements."""
import json
import math
import os
from pathlib import Path
import tempfile
import time

from idiomas import tr
from version_savephoenix import VERSION

OPERATIONS = ('add', 'configure', 'backup', 'sync', 'restore', 'import')
RESULTS = ('ok', 'error', 'cancel')
LIMIT = 1000


def noop(result):
    pass


class Session:
    def __init__(self):
        self.enabled = False
        self.clear()

    def clear(self):
        self._counts = {}
        self._generation = object()
        self._total = 0

    def consent(self, enabled):
        self.enabled = enabled is True
        if not self.enabled:
            self.clear()

    def start(self, operation):
        try:
            if (not self.enabled or type(operation) is not str or operation not in OPERATIONS
                    or self._total >= LIMIT):
                return noop
            generation = self._generation
            start = time.monotonic()
        except Exception:
            return noop

        def finish(result):
            nonlocal generation
            try:
                if generation is not self._generation or not self.enabled or self._total >= LIMIT:
                    return
                generation = None
                if type(result) is not str or result not in RESULTS:
                    return
                elapsed = time.monotonic() - start
                if not math.isfinite(elapsed) or elapsed < 0:
                    return
                bucket = next((label for end,label in ((1,'<1s'),(5,'1-5s'),(30,'5-30s'),
                              (120,'30-120s')) if elapsed < end), '120s+')
                key = operation, result, bucket
                self._counts[key] = self._counts.get(key, 0) + 1
                self._total += 1
            except Exception:
                pass  # Measuring an action must never affect its outcome.
        return finish

    def preview(self):
        if not self.enabled or not self._counts:
            return ''
        rows = [dict(operation=o, result=r, duration=d, count=count)
                for (o,r,d),count in sorted(self._counts.items())]
        return json.dumps(dict(version=VERSION, totals=rows), ensure_ascii=False, indent=2)

    def review_snapshot(self):
        """Clearing invalidates approval even if identical totals are collected again."""
        return self._generation, self.preview()

    def export(self, target, shown, confirmed, profiles):
        from ubicaciones import validate_manual_path, roots
        if confirmed is not True or not self.enabled or type(shown) is not str or not shown or shown != self.preview():
            raise PermissionError()
        path = Path(target)
        validate_manual_path(path)
        if path.suffix.lower() != '.json' or os.path.lexists(path):
            raise ValueError()
        protected = [Path.home()/'.savephoenix-imports']
        for profile in profiles:
            protected.extend(p for p,_ in roots(profile))
            protected.extend(Path(profile[k]) for k in ('cloud','mirror') if profile.get(k))
        if any(path.resolve().is_relative_to(p.resolve()) for p in protected):
            raise PermissionError()
        # Never expose a partial JSON or overwrite a file created during export.
        payload = shown.encode('utf-8')
        fd, temporary = tempfile.mkstemp(dir=path.parent, suffix='.partial')
        tmp = Path(temporary)
        identity = os.fstat(fd)
        try:
            try:
                if os.write(fd, payload) != len(payload):
                    raise OSError('Incomplete export')
                os.fsync(fd)
            finally:
                os.close(fd)
            if not os.path.samestat(identity, tmp.lstat()):
                raise PermissionError()
            if os.name == 'nt':
                os.rename(tmp, path)  # Windows rename refuses an existing target.
            else:
                os.link(tmp, path)
        finally:
            try:
                if os.path.samestat(identity, tmp.lstat()):
                    tmp.unlink()
            except FileNotFoundError:
                pass


def dialog(parent, session, profiles, dismiss):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    pane = tk.Toplevel(parent)
    pane.title(tr('Métricas locales'))
    pane.transient(parent)
    body = ttk.Frame(pane, padding=12)
    body.pack(fill='both', expand=True)
    ttk.Label(body, text=tr('¿Qué pasos de la beta llevan más tiempo?')).pack(anchor='w')
    for line in (tr('Al agregar o configurar un juego, respaldar, sincronizar, restaurar o importar, agrupamos los intentos manuales por duración aproximada y resultado (éxito, error o cancelación).'),
                 tr('Opcional. Hasta 1000 intentos en memoria solo esta sesión. Sin datos personales, partidas ni tiempo de juego. Exportar guarda un archivo local. Nada se envía ni se adjunta automáticamente.'),
                 tr('¿Necesitás ayuda? Usá «Reportar fallo» en la ventana principal, incluso con las métricas apagadas.')):
        ttk.Label(body, wraplength=540, text=line).pack(anchor='w', pady=(4,0))
    state = ttk.Label(body)
    state.pack(anchor='w', pady=5)
    options = ttk.Frame(body)
    options.pack(fill='x')
    area = ttk.Frame(body)
    area.pack(fill='both', expand=True, pady=8)
    preview = tk.Text(area, width=62, height=6, wrap='none', font=('Consolas',-13))
    scroll = ttk.Scrollbar(area, command=preview.yview)
    scroll.pack(side='right', fill='y')
    preview.configure(yscrollcommand=scroll.set)
    preview.pack(fill='both', expand=True)
    actions = ttk.Frame(body)
    actions.pack(fill='x')

    def refresh():
        state.config(text=tr('Activadas · vista previa exacta') if session.enabled else tr('Desactivadas'))
        off.config(text=tr('Dejar apagadas y borrar') if session.enabled else tr('Continuar sin activar'))
        preview.config(state='normal')
        preview.delete('1.0','end')
        preview.insert('1.0',session.preview())
        preview.config(state='disabled')
        for button in (save, clear):
            button.config(state='normal' if session.preview() else 'disabled')

    def choose(enabled):
        declined = not enabled and not session.enabled
        session.consent(enabled)
        if declined:
            pane.destroy()
        else:
            refresh()

    def erase():
        session.clear()
        refresh()

    def export():
        shown = preview.get('1.0','end-1c')
        if not shown or not session.enabled:
            return
        path = filedialog.asksaveasfilename(parent=pane,defaultextension='.json',
                initialfile='SavePhoenix-metricas.json',filetypes=[('JSON','*.json')])
        if not path or not messagebox.askyesno(tr('Métricas locales'),
                tr('¿Guardar solo el resumen visible en un archivo local? Borrar métricas no elimina archivos exportados.')+'\n'+path,
                parent=pane,default='no'):
            return
        try:
            session.export(path,shown,True,profiles)
        except Exception:
            messagebox.showerror('SavePhoenix',tr('Elegí un archivo JSON nuevo en una carpeta local fuera de partidas y respaldos.'),parent=pane)
            return
        messagebox.showinfo('SavePhoenix',tr('Resumen guardado en este equipo.'),parent=pane)

    off = ttk.Button(options,command=lambda:choose(False))
    on = ttk.Button(options,text=tr('Activar esta sesión'),command=lambda:choose(True))
    for button in (off,on):
        button.pack(side='left',expand=True,fill='x')
    clear = ttk.Button(actions,text=tr('Borrar métricas'),command=erase)
    save = ttk.Button(actions,text=tr('Exportar resumen'),command=export)
    for button in (clear,save,ttk.Button(actions,text=tr('Cerrar'),command=pane.destroy)):
        button.pack(side='left',fill='x',expand=True)
    refresh()
    pane.bind('<Escape>',lambda event:pane.destroy())
    dismiss()  # Opening the options consumes this session’s invitation, even on close.
    pane.grab_set()
    parent.wait_window(pane)
    if parent.winfo_exists() and isinstance(parent,tk.Toplevel):
        parent.grab_set()
