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
    ttk.Label(frame, text=tr('Revisá las fotos: se incluyen tal como las elegís y pueden contener datos privados.'),
              wraplength=560).pack(anchor='w', pady=4)

    def select_photos():
        chosen = fd.askopenfilenames(parent=dlg, filetypes=[('PNG / JPG', '*.png *.jpg *.jpeg')])
        if not chosen:
            return
        if len(chosen) > 3:
            msg.showwarning('SavePhoenix', tr('Elegí hasta tres fotos para el informe.'), parent=dlg)
            return
        photos[:] = chosen
        notes.configure(text='\n'.join(Path(f).name for f in photos))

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
        report = tk.Text(pane,height=14,width=68,wrap='word')
        report.insert('1.0',result)
        report.configure(state='disabled')
        report.pack(fill='both',expand=True)
        approved_photos = tuple(photos)
        if approved_photos:
            ttk.Label(pane,text=tr('Fotos incluidas en el ZIP:')+'\n'+
                      '\n'.join(Path(f).name for f in approved_photos),wraplength=500).pack(anchor='w')
        if save:
            def export():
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
            ttk.Button(pane,text=tr('Guardar ZIP local'),command=export).pack(fill='x',pady=6)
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
    ttk.Button(frame,text=tr('Formulario público de GitHub'),command=lambda:webbrowser.open(ISSUE_FORM)).pack(anchor='w')
    dlg.grab_set()
    parent.wait_window(dlg)
