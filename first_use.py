"""Private beta acknowledgment and read-only guided tour."""
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox

import arcade
import idiomas
from idiomas import tr

# Bump for changes to either document. No account, timestamps or metrics.
REVISION = 'beta-2'


def pending(db):
    state = db.intro_state()
    if state in (REVISION + '/done', REVISION + '/skip'):
        return False, False
    return state != REVISION, True


def remember(parent, db, state):
    try:
        db.save_intro(state)
        return True
    except sqlite3.Error:
        messagebox.showerror('SavePhoenix', tr('No se pudo guardar la preferencia local.'), parent=parent)
        return False


def documents(panel):
    area = ttk.Frame(panel)
    area.pack(fill='both', expand=True, pady=(12,0))
    body = tk.Text(area, wrap='word', bg=arcade.PANEL, fg=arcade.TEXT, font=arcade.FONT,
                   padx=14, pady=8, spacing3=5, relief='flat', takefocus=True, name='documents')
    bar = ttk.Scrollbar(area, command=body.yview)
    bar.pack(side='right', fill='y')
    body.configure(yscrollcommand=bar.set)
    body.pack(fill='both', expand=True)
    body.tag_configure('heading', foreground=arcade.GOLD, font=arcade.HEAVY)
    def render():
        body.configure(state='normal')
        body.delete('1.0','end')
        body.insert('end', tr('Condiciones de prueba')+'\n', 'heading')
        body.insert('end', tr('Uso privado y voluntario. No redistribuyas la beta. Usá datos ficticios que puedas copiar. Puede haber errores y pérdida de datos. Conservá otra copia y cerrá el juego antes de restaurar. Restaurar reemplaza los datos elegidos. Podés dejar de probar cuando quieras.')+'\n\n')
        body.insert('end', tr('Solo para participantes invitados. Esta versión experimental permite respaldar y recuperar datos propios. No garantiza que un juego sea compatible ni que se recupere cada cambio. Comprobá la copia con datos descartables antes de confiar en ella. Al aceptar no activás métricas ni concedés acceso a Google.')+ '\n\n')
        body.insert('end', tr('Privacidad')+'\n', 'heading')
        body.insert('end', tr('En esta PC se guardan perfiles, rutas, preferencias, aceptación y estado del tutorial. Las copias ZIP no están cifradas. El monitor opcional consulta procesos. Los avisos de interrupción son locales.')+'\n')
        body.insert('end', tr('El idioma se guarda localmente al elegirlo. La revisión aceptada y el estado del recorrido se conservan entre sesiones. El historial incluye archivos seleccionados y metadatos de versión. Una carpeta puede contener datos privados. Revisá el contenido y quién accede a tu PC, USB o carpeta sincronizada. Tu proveedor puede subir lo que guardes allí.')+ '\n\n')
        body.insert('end', tr('Google Drive · drive.file')+ '\n\n', 'heading')
        body.insert('end', tr('Si vinculás Drive, Google verifica tu cuenta y permite consultar, subir y descargar copias y metadatos de juegos dentro del acceso autorizado. Guardamos en esta PC los identificadores de cuenta y carpeta de destino. El token de renovación va al almacén de credenciales del sistema. Cerrá sesión en el avatar para desconectar este equipo. Podés revocar el acceso en tu cuenta de Google. Las copias existentes se conservan.')+ '\n\n')
        body.insert('end', tr('Google es opcional. Si ya lo vinculaste, puede reconectarse y sincronizar copias según tu configuración. Las métricas están apagadas por defecto. Los informes se exportan localmente. Revisá texto, fotos y metadatos antes de compartirlos. Estos borradores no autorizan la distribución pública.'))
        body.insert('end', '\n\n')
        body.insert('end', tr('Si activás métricas, solo se agrupan operación, resultado y duración aproximada durante la sesión. Podés borrarlas en Configuración. Nada se envía automáticamente a soporte. Incluir métricas o fotos originales requiere permisos separados. Las fotos pueden revelar ubicación. Compartir un informe es voluntario. Un reporte en GitHub es público. Borrar las métricas o cerrar la app no elimina los archivos exportados.')+ '\n\n')
        body.configure(state='disabled')
        body.yview_moveto(0)

    return body, render


def review(root):
    pane = tk.Toplevel(root)
    pane.title(tr('Condiciones y privacidad beta')+' · '+REVISION)
    pane.transient(root)
    pane.geometry(f"790x{min(540,root.winfo_screenheight()-95)}")
    panel = ttk.Frame(pane, padding=14)
    panel.pack(fill='both', expand=True)
    ttk.Label(panel, text=tr('Beta privada · Borrador para pruebas')+'   /   '+REVISION,
              foreground=arcade.AQUA).pack(anchor='w')
    dismiss = ttk.Button(panel, text=tr('Cerrar'), command=pane.destroy)
    dismiss.pack(side='bottom')
    body, render = documents(panel)
    render()
    body.bind('<Tab>', lambda e: (dismiss.focus_set(), 'break')[1])
    pane.bind('<Escape>', lambda e:pane.destroy())
    pane.grab_set()
    body.focus_set()
    root.wait_window(pane)


def terms(root, db):
    height = min(540, root.winfo_screenheight()-95)
    root.geometry(f"790x{height}+{max(0,(root.winfo_screenwidth()-790)//2)}+{max(0,(root.winfo_screenheight()-height)//2-20)}")
    root.minsize(650, 340)
    panel = ttk.Frame(root, padding=18, name='terms')
    panel.pack(fill='both', expand=True)
    header = ttk.Frame(panel)
    header.pack(fill='x')
    language = ttk.Combobox(header, state='readonly', values=list(idiomas.names.values()), width=18)
    language.current(list(idiomas.names).index(idiomas.current))
    language.pack(side='right')
    ttk.Label(header, text='SAVE PHOENIX', foreground=arcade.GOLD, font=arcade.HEAVY).pack(side='left',padx=(0,15))
    title = ttk.Label(header, foreground=arcade.AQUA, font=arcade.HEAVY)
    title.pack(side='left')
    actions = ttk.Frame(panel)
    actions.pack(side='bottom', fill='x', pady=(10,0))
    checked = tk.BooleanVar(panel)
    check = ttk.Checkbutton(panel, variable=checked, name='agree')
    check.pack(side='bottom', anchor='w', pady=(10,0))
    body, render_documents = documents(panel)
    accepted = False

    def accept():
        nonlocal accepted
        if checked.get() and remember(panel, db, REVISION):
            accepted = True
            panel.destroy()

    leave = ttk.Button(actions, command=panel.destroy, name='leave')
    leave.pack(side='left')
    confirm = ttk.Button(actions, command=accept, name='accept', style='Action.TButton')
    confirm.pack(side='right')
    check.configure(command=lambda: confirm.configure(state='normal' if checked.get() else 'disabled'))

    def render(event=None):
        if event:
            try:
                idiomas.select(list(idiomas.names)[language.current()])
            except OSError:
                language.current(list(idiomas.names).index(idiomas.current))
                messagebox.showerror('SavePhoenix', tr('No se pudo guardar la preferencia local.'), parent=panel)
                return
        checked.set(False)
        title.configure(text=tr('Beta privada · Borrador para pruebas')+'   /   '+REVISION)
        check.configure(text=tr('Acepto las condiciones y el aviso de privacidad de esta beta.'))
        leave.configure(text=tr('Salir sin aceptar'))
        confirm.configure(text=tr('Aceptar y continuar'), state='disabled')
        render_documents()

    render()
    language.bind('<<ComboboxSelected>>', render)
    body.bind('<Tab>', lambda e: (check.focus_set(), 'break')[1])
    root.protocol('WM_DELETE_WINDOW', panel.register(panel.destroy))
    escape = root.bind('<Escape>', lambda e: panel.destroy())
    leave.focus_set()
    root.wait_window(panel)
    root.unbind('<Escape>', escape)
    return accepted


def tour(root, db, ui, add, backup, restore, library, save_name=None):
    steps = [
        (tr('Agregar juego'), tr('La detección y la sincronización se pausan durante el tutorial. Cerralo antes de jugar. Podés empezar sin Steam ni Google.')),
        (tr('1. Dónde guarda el juego sus partidas'), tr('Elegí la carpeta de progreso o archivos concretos. Evitá la carpeta de instalación.')),
        (tr('2. Dónde guarda SavePhoenix las copias'), tr('La copia local es la opción inicial. En «Cuándo» elegí el botón o el cierre automático con el .exe.')),
        (tr('Respaldar ahora'), tr('Guardá la configuración y cerrá el juego. Este botón crea primero una copia local.')),
        (tr('Historial'), tr('Seleccioná una versión y revisá el destino antes de confirmar. Repetí el recorrido en Configuración.')),
        (tr('Biblioteca de Drive'), tr('Con Google conectado, usá «Exportar biblioteca a USB» para copiar todas las versiones ya guardadas en Drive a una carpeta o disco.')),
    ]
    root.update_idletasks()
    empty = bool(ui.intro.winfo_manager())
    previous = ui.book.select()
    protocol = root.protocol('WM_DELETE_WINDOW')
    card = tk.Frame(root, name='tour', bg=arcade.PANEL, highlightthickness=2,
                    highlightbackground=arcade.AQUA, padx=14, pady=9)
    heading = tk.Label(card, bg=arcade.PANEL, fg=arcade.AQUA, font=arcade.HEAVY)
    heading.pack(anchor='w')
    note = tk.Label(card, bg=arcade.PANEL, fg=arcade.TEXT, font=arcade.FONT,
                    wraplength=655, justify='left')
    note.pack(anchor='w', pady=6)
    name_row = ttk.Frame(card)
    ttk.Label(name_row, text=tr('Nombre opcional para esta PC · Ejemplo: Luna')).pack(side='left')
    entry = ttk.Entry(name_row, width=22)
    entry.pack(side='right')
    nav = ttk.Frame(card)
    nav.pack(fill='x')
    index = 0
    outline = []
    preview = None

    def finish(result):
        if remember(root, db, REVISION + '/' + result) or result == 'skip':
            card.destroy()

    def move(delta):
        nonlocal index, preview
        if save_name and index == 0 and delta > 0 and entry.get():
            if not save_name(entry.get()):return
        if index + delta == len(steps):
            finish('done')
            return
        index = max(0, index + delta)
        for edge in outline:
            edge.destroy()
        outline.clear()
        if save_name and not index:
            name_row.pack(before=nav,fill='x',pady=(0,6))
        else:
            name_row.pack_forget()
        title, text = steps[index]
        heading.configure(text=f'{index+1} / {len(steps)}    {title}')
        note.configure(text=text)
        back.configure(state='normal' if index else 'disabled')
        forward.configure(text=tr('Terminar') if index == len(steps)-1 else tr('Siguiente'))
        if empty:
            if index >= 3:
                ui.intro.pack_forget()
                ui.book.pack(fill='both', expand=True)
            else:
                ui.book.pack_forget()
                ui.intro.pack(fill='both', expand=True)
        if index >= 3:
            ui.book.select(ui.log)
        if index in (1, 2):
            if not preview:
                preview = arcade.editor(root, '', {}, None, None, None, None, preview=True)
            win, view, block, source, options, timing, footer = preview
            target = source if index == 1 else options
            root.update_idletasks()
            win.place(x=0, y=0, relwidth=1, relheight=1)
            footer.configure(height=card.winfo_reqheight()+22)
            win.lift()
            root.update_idletasks()
            start = source.master.winfo_y()-116 if index == 1 else timing.winfo_y()-8
            view.yview_moveto(max(0,start) / max(1,block.winfo_height()))
        else:
            if preview:
                preview[0].destroy()
                preview = None
            target = {0:add, 3:backup, 4:restore, 5:library}[index]
        top = index == 4
        card.place(relx=.5, rely=0 if top else 1, y=10 if top else -10,
                   anchor='n' if top else 's', width=700)
        card.lift()
        highlight(target)
        if index == 2:
            highlight(timing)
        root.update_idletasks()
        forward.focus_set()

    def highlight(target):
        for x,y,horizontal in ((0,0,True),(0,1,True),(0,0,False),(1,0,False)):
            edge = tk.Frame(root, bg=arcade.GOLD)
            edge.place(in_=target, relx=x, rely=y, x=-3 if not x else 0, y=-3 if not y else 0,
                       relwidth=int(horizontal), relheight=int(not horizontal),
                       width=6 if horizontal else 3, height=3 if horizontal else 6)
            outline.append(edge)

    skip = ttk.Button(nav, name='skip', text=tr('Omitir'), command=lambda:finish('skip'))
    skip.pack(side='left')
    forward = ttk.Button(nav, name='next', command=lambda:move(1), style='Action.TButton')
    forward.pack(side='right')
    back = ttk.Button(nav, name='back', text=tr('Atrás'), command=lambda:move(-1))
    back.pack(side='right', padx=8)

    def cycle(event, direction):
        buttons = [w for w in (entry, skip, back, forward) if w.winfo_ismapped() and not w.instate(['disabled'])]
        buttons[(buttons.index(event.widget)+direction) % len(buttons)].focus_set()
        return 'break'

    for widget in (entry, skip, back, forward):
        widget.bind('<Tab>', lambda e:cycle(e,1))
        widget.bind('<Shift-Tab>', lambda e:cycle(e,-1))
        widget.bind('<ISO_Left_Tab>', lambda e:cycle(e,-1))
        widget.bind('<Escape>', lambda e:(finish('skip'),'break')[1])
        widget.bind('<Return>', lambda e:((forward if e.widget is entry else e.widget).invoke(),'break')[1])
    closed = False
    def close_window():
        nonlocal closed
        closed = True
        card.destroy()

    root.protocol('WM_DELETE_WINDOW', card.register(close_window))
    try:
        move(0)
        card.grab_set()
        root.wait_window(card)
    finally:
        root.protocol('WM_DELETE_WINDOW', protocol)
        for edge in outline:
            edge.destroy()
        if preview:
            preview[0].destroy()
        if card.winfo_exists():
            card.destroy()
        if empty:
            ui.book.pack_forget()
            ui.intro.pack(fill='both', expand=True)
        ui.book.select(previous)
    return closed
