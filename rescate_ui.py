"""Local rescue only. The marker is never a source of instructions."""
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from idiomas import tr
import rescate_local as local
from ubicaciones import roots


class Cancelled(Exception):
    pass


def show(root, name, game, profiles, current, finished):
    win=tk.Toplevel(root)
    win.title(tr('Revisar recuperación'))
    win.transient(root)
    win.geometry(f'{min(810,root.winfo_screenwidth()-40)}x{min(620,root.winfo_screenheight()-84)}')
    win.columnconfigure(0,weight=1)
    win.rowconfigure(2,weight=1)
    warning=tr('Guardá una copia local. Tus partidas e historial no cambiarán. La recuperación seguirá pendiente y la automatización pausada.')
    hint=tr('Opcional: elegí previas o desplazadas junto al original. El nombre no prueba su origen. Solo se copiará lo listado.')
    header=ttk.Label(win,text=warning+' '+hint,wraplength=740)
    header.grid(sticky='ew',padx=12,pady=6)
    header.bind('<Configure>',lambda event:header.configure(wraplength=max(100,event.width-4)))
    tools=ttk.Frame(win)
    tools.grid(sticky='ew',padx=10)
    view=ScrolledText(win,wrap='char',height=5,width=20,font='TkDefaultFont')
    view.grid(sticky='nsew',padx=12,pady=6)
    note=ttk.Label(win,wraplength=730)
    note.grid(sticky='ew',padx=12)
    progress=ttk.Progressbar(win,mode='indeterminate')
    progress.grid(sticky='ew',padx=12,pady=4)
    bottom=ttk.Frame(win)
    bottom.grid(sticky='ew',padx=10,pady=6)
    destination=None
    extras=[]
    plan=None
    busy=False
    final=False
    stopped=threading.Event()
    events=queue.SimpleQueue()
    roles={'active':tr('Actual'),'previous':tr('Previa'),'displaced':tr('Desplazada')}
    failure=tr('No se pudo verificar. Cerrá el juego, revisá el perfil, las ubicaciones, el espacio y los permisos. No uses carpetas parciales.')
    target=tr('Elegir destino local')

    def display(lines):
        view.config(state='normal')
        view.delete('1.0','end')
        view.insert('end','\n'.join(lines))
        view.config(state='disabled')
        view.yview_moveto(0)

    def reset():
        nonlocal plan
        plan=None
        action.config(text=tr('Revisar archivos'),state='normal' if destination else 'disabled')
        display([name,target+' · '+str(destination or '—')]+
                [roles['active']+' · '+str(p) for p,_ in roots(game)]+[str(p) for p in extras])
        note.config(text=tr('Elegí una carpeta local fuera de partidas, respaldos y sincronización.'))

    def choose(kind):
        nonlocal destination
        if busy:return
        if kind=='clear':
            extras.clear()
        else:
            path=(filedialog.askopenfilename(parent=win) if kind=='file' else
                  filedialog.askdirectory(parent=win,mustexist=True))
            if not path:return
            if kind=='destination':destination=Path(path)
            elif Path(path) not in extras:extras.append(Path(path))
        reset()

    def close():
        if busy:
            if not final:
                stopped.set()
                cancel.config(state='disabled')
            return
        win.destroy()
        finished()

    def set_busy(value):
        nonlocal busy
        busy=value
        for widget in [*tools.winfo_children(),action]:
            widget.config(state='disabled' if value else 'normal')
        if value:progress.start()
        else:
            progress.stop()
            cancel.config(state='normal')

    def poll():
        nonlocal plan,final
        if not final and not current():stopped.set()
        try:kind,value=events.get_nowait()
        except queue.Empty:
            win.after(35,poll)
            return
        if kind=='verify':
            final=True
            cancel.config(state='disabled')
            note.config(text=tr('Verificando, ya no se puede cancelar.'))
            value.set()
            win.after(35,poll)
            return
        set_busy(False)
        if kind=='cancel':
            close()
            return
        if kind=='preview' and not stopped.is_set():
            plan=value
            lines=[name,target+' · '+str(plan.destination)]
            for source in plan.sources:
                files=[e for e in source.entries if e.sha256]
                size=(tr('{count} archivos · {size} bytes').format(count=len(files),size=sum(e.size for e in files))
                      if source.entries else tr('Faltante'))
                lines.append(f'{roles[source.role]} · {size}\n{source.path}')
            display(lines)
            note.config(text=hint)
            action.config(text=tr('Guardar copia de rescate'))
        elif kind in ('done','unverified'):
            for widget in [*tools.winfo_children(),action]:widget.config(state='disabled')
            cancel.config(text=tr('Cerrar'))
            display([str(value),warning])
            note.config(text=tr('Copia verificada de la selección') if kind=='done' else
                        tr('Salida sin verificar. No la uses ni la borres.'))
        else:
            final=False
            reset()
            reason=(tr('Sin archivos para copiar. Revisá las ubicaciones y agregá una previa o desplazada si existe.')
                    if kind=='empty' else failure)
            note.config(text=reason)
            messagebox.showerror('SavePhoenix',reason,parent=win)

    def start():
        if busy or not destination:return
        if plan and not messagebox.askyesno(tr('Guardar copia de rescate'),
                name+'\n'+str(destination)+'\n'+tr('¿Está cerrado el juego y querés copiar solo lo revisado?'),
                parent=win,default='no'):return
        if not current():
            messagebox.showerror('SavePhoenix',failure,parent=win)
            return
        stopped.clear()
        set_busy(True)
        note.config(text=tr('Verificando respaldos…') if not plan else tr('Copiando la selección…'))
        def guard():
            if stopped.is_set():raise Cancelled()
        def phase():
            ready=threading.Event()
            events.put(('verify',ready))
            if not ready.wait(5):raise Cancelled()
            guard()
        def work():
            try:
                if plan is None:
                    result=local.preview(profiles(),name,destination,tuple(extras),guard=guard)
                    profiles()
                    guard()
                    events.put(('preview',result))
                else:
                    result=local.rescue(plan,profiles,confirmed=True,guard=guard,finalizing=phase)
                    events.put(('done',result))
            except local.UnverifiedRescue as exc:events.put(('unverified',exc.path))
            except Cancelled:events.put(('cancel',None))
            except ValueError as exc:events.put(('empty' if exc.args==('no-files',) else 'error',None))
            except Exception:events.put(('error',None))
        try:threading.Thread(target=work).start()
        except RuntimeError:events.put(('error',None))
        win.after(35,poll)

    for key,text in [('destination',target),('folder',tr('+ Carpeta')),('file',tr('+ Archivo')),('clear',tr('Quitar extras'))]:
        ttk.Button(tools,text=text,command=lambda k=key:choose(k)).pack(side='left',padx=2)
    action=ttk.Button(bottom,command=start,style='Action.TButton')
    action.pack(side='left')
    cancel=ttk.Button(bottom,text=tr('Cancelar'),command=close)
    cancel.pack(side='right')
    win.protocol('WM_DELETE_WINDOW',close)
    win.bind('<Escape>',lambda _:close())
    reset()
    win.grab_set()
    tools.winfo_children()[0].focus_set()
