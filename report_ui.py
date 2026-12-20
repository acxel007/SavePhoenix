"""User-controlled feedback: local export first; no background sharing."""
from pathlib import Path
import webbrowser

import diagnostico
from idiomas import tr


ISSUE_FORM = 'https://github.com/acxel007/SavePhoenix/issues/new?template=fallo.yml'


def open_report(parent, version, metrics=None, *, profiles=None):
    import tkinter as tk
    from tkinter import ttk, filedialog as fd, messagebox as msg

    dlg = tk.Toplevel(parent)
    dlg.title(tr('Informe de diagnóstico'))
    dlg.transient(parent)
    frame = ttk.Frame(dlg, padding=14)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text=tr('Contá qué pasó y qué esperabas que ocurriera.'), wraplength=560).pack(anchor='w')
    comment = tk.Text(frame, height=4, width=66, wrap='word')
    comment.pack(fill='x', pady=5)
    photos = []
    notes = ttk.Label(frame, wraplength=560)
    notes.pack(anchor='w')
    warning = tr('Revisá los PNG/JPEG originales. Pueden mostrar datos personales y conservar metadatos EXIF con tu ubicación GPS.')
    ttk.Label(frame, text=warning, wraplength=510).pack(anchor='w', pady=4)

    def select_photos():
        chosen = fd.askopenfilenames(parent=dlg, filetypes=[('PNG / JPG', '*.png *.jpg *.jpeg')])
        if not chosen:
            return
        if len(chosen) > 3:
            msg.showwarning('SavePhoenix', tr('Elegí hasta tres fotos para el informe.'), parent=dlg)
            return
        photos[:] = chosen
        notes.configure(text=tr('Fotos elegidas: {n}').format(n=len(photos)))

    def no_photos():
        photos.clear()
        notes.configure(text='')

    picks = ttk.Frame(frame)
    picks.pack(fill='x')
    ttk.Button(picks,text=tr('Elegir fotos'),command=select_photos).pack(side='left',padx=(0,5))
    ttk.Button(picks,text=tr('Quitar fotos'),command=no_photos).pack(side='left')

    def prepare(save=False):
        try:
            detail = comment.get('1.0','end-1c')
            result = diagnostico.report_text(version,detail)
        except ValueError:
            msg.showerror('SavePhoenix',tr('Revisá el comentario y el tamaño de los archivos.'),parent=dlg)
            return
        preview = tk.Toplevel(dlg)
        preview.transient(dlg)
        preview.title(tr('Revisar antes de compartir'))
        pane = ttk.Frame(preview,padding=12)
        pane.pack(fill='both',expand=True)
        snapshot = metrics.review_snapshot() if save and metrics is not None else None
        summary = snapshot[1] if snapshot else ''
        attach = tk.BooleanVar(master=preview, value=False)
        tabs = ttk.Notebook(pane)
        tabs.pack(fill='both', expand=True)

        def page(name, text):
            tab = ttk.Frame(tabs)
            tabs.add(tab, text=name)
            area = ttk.Frame(tab)
            area.pack(fill='both', expand=True)
            view = tk.Text(area, height=7, width=68, wrap='word')
            scroll = ttk.Scrollbar(area, command=view.yview)
            view.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right', fill='y')
            view.insert('1.0', text)
            view.configure(state='disabled')
            view.pack(fill='both', expand=True)
            return tab

        page('diagnostico.txt', result)
        if summary:
            tab = page(tr('Métricas locales')+' · metricas.json', summary)
            ttk.Checkbutton(tab, text=tr('Revisé el JSON y quiero incluir estas métricas'), variable=attach,
                            command=lambda: save_button.configure(text=caption())).pack(anchor='w')
        ttk.Label(pane, text=tr('Los comentarios y fotos pueden revelar datos privados. Elegí una carpeta sin sincronización. Desactivar métricas no borra archivos exportados.'), wraplength=510).pack(anchor='w', pady=4)
        selected = tuple(photos)
        include = tk.BooleanVar(master=preview, value=False)
        if selected:
            ttk.Label(pane, text=warning, wraplength=510).pack(anchor='w', pady=4)
            names = tk.Listbox(pane, height=len(selected))
            names.insert('end', *(Path(f).name for f in selected))
            names.pack(fill='x')
        if save:
            if selected:
                ttk.Checkbutton(pane, text=tr('Revisé las fotos y quiero incluir los originales'), variable=include,
                                command=lambda: save_button.configure(text=caption())).pack(anchor='w')
            def caption():
                if attach.get():
                    return tr('Guardar ZIP local con fotos y métricas') if include.get() else tr('Guardar ZIP local con métricas')
                return tr('Guardar ZIP local con fotos') if include.get() else tr('Guardar ZIP local (solo texto)')

            def export():
                approved_photos = selected if include.get() else ()
                approved_summary = summary if attach.get() else None
                attach.set(False)
                include.set(False)
                save_button.configure(text=caption())
                out=fd.asksaveasfilename(parent=preview,initialfile='SavePhoenix-reporte.zip',
                                         defaultextension='.zip',filetypes=[('ZIP','*.zip')])
                if not out:return
                if approved_summary and snapshot != metrics.review_snapshot():
                    msg.showwarning('SavePhoenix', tr('Las métricas cambiaron. No se guardó el ZIP. Volvé a revisar el informe.'), parent=preview)
                    preview.destroy()
                    return
                try:
                    diagnostico.export_reviewed(out,result,approved_photos,summary=approved_summary,profiles=profiles)
                except (OSError,ValueError):
                    msg.showerror('SavePhoenix',tr('No se guardó el ZIP. Elegí un archivo nuevo en una carpeta local sin sincronización, fuera de partidas, importaciones y respaldos. Revisá los adjuntos.'),
                                  parent=preview)
                    return
                msg.showinfo('SavePhoenix',tr('Informe guardado. Nada se envió.'),parent=preview)
                preview.destroy()
            save_button = ttk.Button(pane, text=caption(), command=export)
            save_button.pack(fill='x', pady=6)
        preview.grab_set()
        dlg.wait_window(preview)
        dlg.grab_set()

    row = ttk.Frame(frame)
    row.pack(fill='x',pady=6)
    ttk.Button(row,text=tr('Ver diagnóstico'),command=prepare).pack(side='left',padx=(0,4))
    ttk.Button(row,text=tr('Revisar y exportar'),command=lambda:prepare(True)).pack(side='left',padx=(0,4))
    ttk.Label(frame,text=tr('Correo de soporte (opcional)')).pack(anchor='w')
    address = ttk.Entry(frame)
    address.pack(fill='x',pady=4)
    def email_draft():
        try: url=diagnostico.draft_email(address.get().strip(),version)
        except ValueError:
            msg.showerror('SavePhoenix',tr('Escribí una dirección de correo válida.'),parent=dlg)
            return
        msg.showinfo('SavePhoenix',tr('Adjuntá el ZIP revisado al borrador. SavePhoenix no envía el correo.'),parent=dlg)
        webbrowser.open(url)
    ttk.Button(frame,text=tr('Abrir borrador de correo'),command=email_draft).pack(anchor='w',pady=4)

    def public_form():
        if msg.askyesno('SavePhoenix', tr('El informe que publiques en GitHub será público. No pegues datos personales ni adjuntes capturas sin revisar. ¿Abrir el formulario vacío?'),
                        parent=dlg, default=msg.NO):
            webbrowser.open(ISSUE_FORM)

    ttk.Button(frame,text=tr('Formulario público de GitHub'),command=public_form).pack(anchor='w')
    dlg.grab_set()
    parent.wait_window(dlg)


def interruption(parent, version, marker, *, profiles=None):
    """Closing this notice is equivalent to deferring it until the next start."""
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    pane = tk.Toplevel(parent)
    pane.transient(parent)
    pane.title(tr('Posible cierre inesperado'))
    body = ttk.Frame(pane, padding=12)
    body.pack(fill='both', expand=True)
    ttk.Label(body, wraplength=460, text=tr('Una sesión anterior pudo interrumpirse. No sabemos si fue un fallo, un apagón o un cierre forzado. Nada se envía.')).pack(anchor='w')
    details = ttk.Frame(body)
    row = ttk.Frame(body)
    row.pack(fill='x', pady=6)

    def discard():
        if not marker.discard():
            messagebox.showwarning('SavePhoenix', tr('No se pudo quitar el aviso. Puede volver a aparecer.'), parent=pane)
        pane.destroy()

    def export():
        path = filedialog.asksaveasfilename(parent=pane, initialfile='SavePhoenix-reporte.zip',
                                            defaultextension='.zip', filetypes=[('ZIP','*.zip')])
        if not path:
            return
        try:
            diagnostico.export_report(path, version, interruption=True, profiles=profiles)
        except (OSError, ValueError):
            messagebox.showerror('SavePhoenix', tr('No se guardó el ZIP. Elegí un archivo nuevo en una carpeta local sin sincronización, fuera de partidas, importaciones y respaldos. Revisá los adjuntos.'), parent=pane)
            return
        messagebox.showinfo('SavePhoenix', tr('Informe guardado. Nada se envió.'), parent=pane)
        discard()

    def review():
        details.pack(fill='x')
        save.focus_set()

    for title, action in ((tr('Revisar informe'), review), (tr('Posponer'), pane.destroy),
                          (tr('Descartar aviso'), discard)):
        ttk.Button(row, text=title, command=action).pack(side='left', expand=True, fill='x')
    ttk.Label(details, wraplength=460, text=tr('Versión actual de SavePhoenix. La sesión anterior pudo usar otra versión.')).pack(anchor='w')
    ttk.Label(details, text=diagnostico.interruption_text(version)).pack(anchor='w')
    ttk.Label(details, text=tr('Elegí una carpeta local sin sincronización, fuera de partidas y respaldos.'), wraplength=460).pack(anchor='w')
    save = ttk.Button(details, text=tr('Guardar ZIP local (solo texto)'), command=export)
    save.pack(fill='x')
    ttk.Label(details, wraplength=460, text=tr('Si querés agregar detalles, usá «Reportar fallo» por separado en la ventana principal.')).pack(anchor='w', pady=4)
    pane.bind('<Escape>', lambda event: pane.destroy())
    pane.grab_set()
