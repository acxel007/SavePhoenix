"""User-controlled feedback: local export first; no background sharing."""
from pathlib import Path
import webbrowser

import diagnostico
from idiomas import tr


ISSUE_FORM = 'https://github.com/acxel007/SavePhoenix/issues/new?template=fallo.yml'


def open_report(parent, version):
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
        report = tk.Text(pane,height=10,width=68,wrap='word')
        report.insert('1.0',result)
        report.configure(state='disabled')
        report.pack(fill='both',expand=True)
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
                return tr('Guardar ZIP local con fotos') if include.get() else tr('Guardar ZIP local (solo texto)')

            def export():
                approved_photos = selected if include.get() else ()
                include.set(False)
                save_button.configure(text=caption())
                out=fd.asksaveasfilename(parent=preview,initialfile='SavePhoenix-reporte.zip',
                                         defaultextension='.zip',filetypes=[('ZIP','*.zip')])
                if not out:return
                try: diagnostico.export_report(out,version,detail,approved_photos)
                except (OSError,ValueError):
                    msg.showerror('SavePhoenix',tr('No se guardó el ZIP. Revisá el comentario y el tamaño de los archivos.'),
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
