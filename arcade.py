"""Tk UI. All geometry uses device pixels so it also fits a short handheld screen."""
import hashlib
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as msg
from pathlib import Path
from types import SimpleNamespace

from idiomas import tr
from ubicaciones import roots, layout

BG, PANEL, EDGE = '#0d1023', '#171c36', '#323957'
TEXT, SOFT, AQUA, GOLD = '#f4f5ff', '#b5bfdf', '#56f0d6', '#ffbd65'
FONT = ('Segoe UI', -14)
HEAVY = ('Segoe UI', -14, 'bold')


def brand(parent):
    art = tk.Canvas(parent, width=238, height=139, bg='#191939', highlightthickness=0)
    art.pack(fill='x')
    for y in range(0, 140, 3):
        art.create_line(0, y, 500, y, fill='#242047')
    for x,y in [(12,34),(67,15),(179,21),(213,63),(70,81),(161,70),(28,70)]:
        art.create_line(x-3,y,x+4,y,fill='#ab8fff')
        art.create_line(x,y-3,x,y+4,fill=AQUA)
    # Original 23-pixel phoenix sprite.
    bird = [
        '1                     1',
        '11          3        11',
        '121        2333     121',
        ' 1211     231     1121 ',
        ' 122211   232   112221 ',
        '  1122211223211222111  ',
        '   11222223332222211   ',
        '  1121112233322111211  ',
        '      11223332211      ',
        '        1223221        ',
        '       112232211       ',
        '      11  232  11      ',
        '         12321         ',
        '        12 2 21        ',
        '       1   1   1       ']
    for y,row in enumerate(bird):
        for x,c in enumerate(row):
            if c!=' ':
                a,b=62+5*x,10+5*y
                art.create_rectangle(a,b,a+5,b+5,outline='',fill=['','#ff4673','#ff863f','#fff1a1'][int(c)])
    art.create_text(120,107,text='SAVE PHOENIX',font=('Consolas',-24,'bold'),fill=TEXT)
    art.create_text(119,128,text='—   B E T A   0 7   —',font=('Consolas',-11,'bold'),fill=AQUA)


def theme(root):
    style = ttk.Style(root)
    style.theme_use('clam')
    root.configure(bg=BG)
    root.option_add('*TCombobox*Listbox.background', PANEL)
    root.option_add('*TCombobox*Listbox.foreground', TEXT)
    root.option_add('*TCombobox*Listbox.selectBackground', '#5e4abb')
    style.configure('.', background=BG, foreground=TEXT, font=FONT, bordercolor=EDGE,
                    lightcolor=EDGE, darkcolor=EDGE, focuscolor=AQUA, relief='flat')
    style.configure('TLabel', foreground=SOFT)
    style.configure('TButton',background='#262e50', foreground=TEXT,padding=(8,7),font=HEAVY)
    style.map('TButton',background=[('active','#474688'),('pressed','#543ca1')],
              foreground=[('disabled','#8289a7')])
    style.configure('Action.TButton',background=AQUA,foreground='#10202b')
    style.map('Action.TButton',background=[('active','#98ffec')],foreground=[('disabled','#536167')])
    style.configure('Ready.TButton',background='#ffc96c',foreground=BG)
    style.map('Ready.TButton',background=[('active','#ffe2aa')],foreground=[('disabled','#536167')])
    style.configure('TCheckbutton',indicatorbackground=EDGE, indicatormargin=6)
    style.map('TCheckbutton',background=[('active',PANEL)],indicatorbackground=[('selected',AQUA)])
    style.configure('TNotebook',borderwidth=0,tabmargins=0)
    style.configure('TNotebook.Tab',padding=(16,8),font=HEAVY,background=PANEL)
    style.map('TNotebook.Tab',background=[('selected','#54449b')],foreground=[('selected','white')])
    for name in ('TCombobox','TEntry'):
        style.configure(name,padding=6,fieldbackground=PANEL,background=PANEL,arrowcolor=AQUA,
                        insertcolor=TEXT)
        style.map(name,fieldbackground=[('readonly',PANEL)], foreground=[('readonly',TEXT)],
                  selectbackground=[('readonly',PANEL)],selectforeground=[('readonly',TEXT)])
    style.configure('Treeview',rowheight=38,background=PANEL,fieldbackground=PANEL,
                    foreground=TEXT,borderwidth=0,font=('Segoe UI',-13))
    style.map('Treeview',background=[('selected','#534298')],foreground=[('selected','white')])
    style.configure('Treeview.Heading',background='#292f53',foreground=SOFT,
                    font=('Segoe UI',-13,'bold'),padding=(6,7),relief='flat')
    style.map('Treeview.Heading',background=[('active','#333b68')])
    style.configure('Vertical.TScrollbar',troughcolor=BG,background=EDGE,arrowcolor=AQUA)


def welcome(parent):
    """A static start screen. Repaint only on resize or language change."""
    import math
    import random
    panel=tk.Canvas(parent,background='#15182e',highlightthickness=0)
    def draw(event=None):
        w,h=panel.winfo_width(),panel.winfo_height()
        if w<40 or h<40:return
        panel.delete('all')
        rand=random.Random(7)
        mid=w//2
        sky=max(106,int(h*.48))
        for y in range(0,sky,3):
            t=y/sky
            color='#%02x%02x%02x'%(int(23+89*t*t),int(19+29*t),int(58+78*t))
            panel.create_rectangle(0,y,w,y+3,fill=color,outline='')
        for i in range(w//8):
            x,y=rand.randrange(w),rand.randrange(sky)
            panel.create_rectangle(x,y,x+2,y+2,fill='#d3caff',outline='')
            if i%9==0:
                panel.create_line(x-3,y+1,x+5,y+1,fill='#aeedff')
                panel.create_line(x+1,y-3,x+1,y+5,fill='#aeedff')
        r=int(sky*.39)
        for j in range(-r,r,3):
            if j>0 and (j+r)%15<4:continue
            dx=round(math.sqrt(r*r-j*j))
            y=int(sky*.55)+j
            color='#ff%02x%02x'%(int(214-76*(j/r+1)),int(112+17*j/r))
            panel.create_rectangle(mid-dx,y,mid+dx,y+3,fill=color,outline='')
        for i,color in enumerate(('#422673','#281e53','#131630')):
            for x in range(0,w,6):
                t=abs(x-mid)/mid
                height=sky*(.06+(.4-i*.09)*t+(.18-i*.025)*math.sin(x/57+i*2)**2)
                panel.create_rectangle(x,sky-int(height//5)*5,x+6,sky+1,fill=color,outline='')
        horizon=int(h*.63)
        panel.create_rectangle(0,sky,w,horizon,fill='#181332',outline='')
        for i in range(-14,15):
            panel.create_line(mid+20*i,sky,mid+w*i/6,horizon,fill='#633f98')
        for t in (0,.09,.22,.42,.68,1):
            y=sky+int(t*(horizon-sky))
            panel.create_line(0,y,w,y,fill='#8658c4')
        panel.create_text(mid,sky-13,text='S A V E   P H O E N I X',font=('Consolas',-25,'bold'),fill='white')
        panel.create_text(mid,(sky+horizon)//2,text=tr('Empezá con Agregar juego'),fill=AQUA,
                          font=('Consolas',-18,'bold'))
        for i,caption in enumerate((tr('01   Elegí el ejecutable real y las partidas.'),
                                    tr('02   Configurá el destino y el modo de respaldo.'),
                                    tr('03   Abrí el juego desde tu acceso habitual.'))):
            y=horizon+(i+1)*(h-horizon)//4
            panel.create_text(mid-207,y,text=caption[:2],font=('Consolas',-17,'bold'),fill=GOLD,anchor='w')
            panel.create_text(mid-168,y,text=caption[5:],font=('Segoe UI',-16),fill=TEXT,anchor='w')
    panel.bind('<Configure>',draw)
    panel.redraw=draw
    return panel


class History(ttk.Treeview):
    """Keep selection tied to the snapshot ID when a newer version arrives."""
    def __init__(self,parent):
        super().__init__(parent,columns=('date','device','size','state'),show='headings',
                         selectmode='browse',height=4)
        for key,width,minimum in [('date',175,142),('device',124,84),('size',80,68),('state',180,150)]:
            self.column(key,width=width,minwidth=minimum,anchor='w')
        self.tag_configure('odd',background='#1d2341')
        self.tag_configure('base',foreground=AQUA)
        self.tag_configure('branch',foreground=GOLD)
        self.tag_configure('broken',foreground='#ff8da3')
        self.tag_configure('incoming',foreground='#bdaaff')
        self.translate()

    def translate(self):
        for key,name in zip(self['columns'],(tr('Fecha local'),tr('Dispositivo'),tr('Tamaño'),tr('Versión'))):
            self.heading(key,text=name,anchor='w')

    def curselection(self):
        return tuple(self.index(i) for i in self.selection())

    def reset(self):
        selected=self.selection()
        self.delete(*self.get_children())
        return selected

    def populate(self,records,selected):
        for i,(name,values,tag) in enumerate(records):
            tags=[tag] if tag else []
            if i%2:tags.append('odd')
            self.insert('','end',iid=name,values=values,tags=tags)
        if selected and self.exists(selected[0]):
            self.selection_set(selected[0])
            self.see(selected[0])


def shell(root):
    theme(root)
    def medium(event=None):
        root.attributes('-fullscreen',False)
        root.state('normal')
        w,h=min(1080,root.winfo_screenwidth()-28),min(690,root.winfo_screenheight()-88)
        root.geometry(f'{w}x{h}+{(root.winfo_screenwidth()-w)//2}+{max(0,(root.winfo_screenheight()-h)//2-25)}')
    def toggle(event=None):
        if root.attributes('-fullscreen'): medium()
        else: root.attributes('-fullscreen',True)
    medium()
    root.minsize(895,600)
    root.bind('<F11>',toggle)
    root.bind('<Escape>',lambda e: medium() if root.attributes('-fullscreen') else None)
    side=ttk.Frame(root,width=240)
    side.pack(side='left',fill='y',padx=(18,0),pady=16)
    side.pack_propagate(False)
    brand(side)
    right=ttk.Frame(root,padding=(20,15))
    right.pack(side='left',fill='both',expand=True)
    top=ttk.Frame(right)
    top.pack(fill='x')
    foot=ttk.Frame(right)
    foot.pack(side='bottom',fill='x',pady=(8,0))
    banner=ttk.Frame(right)
    banner.pack(fill='x',pady=(6,8))
    book=ttk.Notebook(right)
    book.pack(fill='both',expand=True)
    log,settings=[ttk.Frame(book,padding=12) for i in range(2)]
    book.add(log,text=tr('Historial'))
    book.add(settings,text=tr('Automatización'))
    intro=welcome(right)
    return SimpleNamespace(side=side, top=top, log=log, settings=settings, banner=banner,
                           book=book, intro=intro, foot=foot, toggle=toggle, medium=medium)


def quick_help(parent):
    win=tk.Toplevel(parent)
    win.title(tr('Guía rápida'))
    win.transient(parent)
    content=ttk.Frame(win,padding=20)
    content.pack(fill='both',expand=True)
    for caption,body in (
        (tr('1   Crear una copia'),tr('Cerrá el juego y pulsá Respaldar ahora. Si activaste Automático al cerrar, dejá SavePhoenix minimizado y jugá como siempre.')),
        (tr('2   Cambiar de equipo'),tr('Esperá la subida. En el otro equipo, sincronizá y pulsá Aplicar versión nueva antes de abrir el juego. Sincronizar solo intercambia copias.')),
        (tr('3   Volver atrás'),tr('Elegí una fila del historial y pulsá Restaurar versión seleccionada. Revisá los archivos antes de aceptar. La copia anterior queda al lado de la partida.')),
        (tr('Si avanzaste en los dos equipos'),tr('Respaldá y sincronizá ambos. Elegí una de las versiones marcadas como Rama y pulsá Continuar desde esta rama en un solo equipo. Ambas copias se conservan.')),
        (tr('Antes de experimentar'),tr('En Automatización, iniciá una prueba. Podrás volver al inicio de la prueba o conservar los cambios. Pausá por separado Steam Cloud y servicios similares.'))
    ):
        ttk.Label(content,text=caption,font=HEAVY,foreground=AQUA).pack(anchor='w',pady=(7,3))
        ttk.Label(content,text=body,wraplength=560).pack(anchor='w',pady=(0,6))
    ttk.Button(content,text=tr('Entendido'),command=win.destroy,style='Action.TButton').pack(fill='x',pady=(10,0))
    win.bind('<Escape>',lambda e:win.destroy())
    win.grab_set()


def suggestions():
    # User-triggered, bounded discovery. Never crawl an entire game or system drive.
    home=Path.home()
    found={}
    for base in [home/'Saved Games',home/'Documents'/'My Games']:
        try:
            for path in base.iterdir():
                if path.is_dir() and not path.name.startswith('.'):
                    found[path.name]=(str(path),'')
        except OSError:
            pass
    steam=Path(os.getenv('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'Steam'/'steamapps'
    for p in steam.glob('appmanifest_*.acf'):
        try:
            data=p.read_text(encoding='utf-8')
            title=re.search(r'"name"\s+"([^"]+)"',data)[1]
            folder=steam/'common'/re.search(r'"installdir"\s+"([^"]+)"',data)[1]
            exes=list(folder.glob('*.exe'))
            found[title]=(found.get(title,('',''))[0],str(exes[0]) if len(exes)==1 else '')
        except (OSError,UnicodeError,TypeError):
            continue
    return found


def editor(parent, original, profile, connection, accept):
    win=tk.Toplevel(parent)
    win.transient(parent)
    win.configure(bg=BG)
    win.title(tr('Configurar juego'))
    win.resizable(True,True)
    outer=ttk.Frame(win,padding=18)
    outer.pack(fill='both',expand=True)
    steps=ttk.Notebook(outer)
    steps.pack(fill='both',expand=True)
    basic,saves,destination=[ttk.Frame(steps,padding=14) for _ in range(3)]
    for page,heading in zip((basic,saves,destination),
                            (tr('1   Juego'),tr('2   Partidas'),tr('3   Destino'))):
        steps.add(page,text=heading)
        page.columnconfigure(1,weight=1)

    def note(page,row,text='',heading=False):
        w=ttk.Label(page,text=text,wraplength=620,font=HEAVY if heading else FONT,
                    foreground=AQUA if heading else SOFT,justify='left')
        w.grid(row=row,column=0,columnspan=3,sticky='w',pady=(7,6))
        return w

    def field(page,row,caption,initial='',values=None,browse=None):
        label=ttk.Label(page,text=caption)
        label.grid(row=row,column=0,sticky='w',padx=(0,12),pady=6)
        var=tk.StringVar(win,value=initial)
        if values:
            widget=ttk.Combobox(page,textvariable=var,values=values,state='readonly',width=33,font=FONT)
        else:
            widget=ttk.Entry(page,textvariable=var,width=36,font=FONT)
        widget.grid(row=row,column=1,sticky='ew',pady=5)
        if browse:
            def choose():
                value=browse()
                if value: var.set(value)
            ttk.Button(page,text=tr('Buscar…'),command=choose).grid(row=row,column=2,padx=(8,0))
        return var,widget

    note(basic,0,tr('¿Qué juego querés proteger?'),True)
    name,title=field(basic,1,tr('Nombre del juego'),original)
    if original: title.configure(state='readonly')
    device,_=field(basic,2,tr('Este equipo'),profile.get('device','PC'))
    note(basic,3,tr('Usá el mismo nombre de juego en ambos equipos. Para distinguir las copias, llamá a uno «PC» y al otro «Legion Go».'))
    modes=[tr('Automático al cerrar'),tr('Solo manual'),tr('Desactivado')]
    mode,_=field(basic,4,tr('Respaldo'),modes[{'auto':0,'manual':1,'off':2}.get(profile.get('mode'),0 if profile.get('observe') else 1)],modes)
    exe,_=field(basic,5,tr('Archivo del juego (.exe)'),profile.get('exe',''),
                browse=lambda:fd.askopenfilename(parent=win,filetypes=[(tr('Juego'),'*.exe')]))
    advice=note(basic,6)
    def explain(*_):
        advice.config(text={
            modes[0]:tr('Elegí el .exe del juego, no el de la tienda. Dejá SavePhoenix minimizado. Al salir del juego se crea la copia.'),
            modes[1]:tr('Pulsá Respaldar ahora cada vez que quieras guardar. El .exe es opcional y permite avisarte si el juego está abierto.'),
            modes[2]:tr('Pausa las copias y la sincronización de este juego. El historial se conserva.')}[mode.get()])
    mode.trace_add('write',explain)
    explain()

    note(saves,0,tr('¿Dónde guarda el juego tu progreso?'),True)
    note(saves,1,tr('Buscá la carpeta del juego en Documentos, My Games o Juegos guardados. Si solo necesitás algunos archivos, elegilos por separado.'))
    items=roots(profile) if original else []
    box=tk.Listbox(saves,font=FONT,height=5,width=65,background=PANEL,foreground=TEXT,
                   selectbackground='#504c9e',highlightthickness=0,borderwidth=0,exportselection=False)
    box.grid(row=2,columnspan=3,sticky='ew')
    scroll=ttk.Scrollbar(saves,orient='horizontal',command=box.xview)
    scroll.grid(row=3,columnspan=3,sticky='ew')
    box.configure(xscrollcommand=scroll.set)
    def redraw():
        box.delete(0,'end')
        for i,(p,k) in enumerate(items):
            box.insert('end',f'{i+1:02}   {p}')
    redraw()
    def append(kind):
        values=[fd.askdirectory(parent=win)] if kind=='folder' else fd.askopenfilenames(parent=win)
        for value in values:
            if value and (Path(value),kind) not in items:
                items.append((Path(value),kind))
        redraw()
        box.see('end')
    def remove():
        if box.curselection():
            items.pop(box.curselection()[0])
            redraw()
    bar=ttk.Frame(saves)
    bar.grid(row=4,columnspan=3,sticky='ew',pady=6)
    for caption,action in [(tr('+ Carpeta'),lambda:append('folder')),(tr('+ Archivos'),lambda:append('file')),(tr('Quitar de la lista'),remove)]:
        ttk.Button(bar,text=caption,command=action).pack(side='left',padx=(0,5))
    note(saves,5,tr('Al restaurar, se reemplaza cada carpeta completa. Elegí solo las partidas y usá el mismo orden en ambos equipos. Quitar de la lista no borra archivos.'))

    note(destination,0,tr('¿Dónde querés guardar tus copias?'),True)
    choices=[tr('Solo en este equipo'),tr('Carpeta sincronizada'),tr('Google Drive directo')]
    choice,_=field(destination,1,tr('Guardar en'),choices[2 if profile.get('account') else 1 if profile.get('mirror') else 0],choices)
    guide=note(destination,2)
    mirror,_=field(destination,3,tr('Carpeta compartida'),profile.get('mirror',''),browse=lambda:fd.askdirectory(parent=win))
    local,_=field(destination,4,tr('Historial local'),profile.get('cloud','') if not profile.get('account') else '',
                  browse=lambda:fd.askdirectory(parent=win))
    note(destination,5,tr('Podés dejar vacío el historial local. SavePhoenix creará una carpeta privada para las copias de este juego.'))
    def show_destination(*_):
        idx=choices.index(choice.get())
        for row,visible in [(3,idx==1),(4,idx!=2),(5,idx!=2)]:
            for widget in destination.winfo_children():
                if getattr(widget,'_sp_row',None)==row:
                    if visible: widget.grid()
                    else: widget.grid_remove()
        guide.config(text=[
            tr('Tus partidas quedan en esta PC. Podés sumar una nube después en Configurar juego.'),
            tr('Elegí una carpeta de Google Drive para escritorio u otro proveedor. Usá una por juego y mantenela disponible sin conexión.'),
            tr('Requiere tu propio cliente de Google. Cerrá este editor y usá Vincular Google Drive antes de elegir esta opción.') if not connection and 'account' not in profile else
            tr('Se crea una copia local primero y se envía a tu cuenta de Google cuando hay conexión.')
        ][idx])
    for widget in destination.winfo_children():
        widget._sp_row=int(widget.grid_info()['row'])
    choice.trace_add('write',show_destination)
    show_destination()
    def suggest():
        results=suggestions()
        if not results:
            msg.showinfo('SavePhoenix',tr('Sin sugerencias. Elegí las rutas manualmente.'),parent=win)
            return
        popup=tk.Toplevel(win)
        popup.transient(win)
        popup.title(tr('Sugerir juegos'))
        names=ttk.Combobox(popup,values=sorted(results),state='readonly',width=45)
        names.pack(padx=16,pady=15)
        names.current(0)
        def select():
            path,image=results[names.get()]
            name.set(names.get())
            if image:exe.set(image)
            if path and not items:items.append((Path(path),'folder'))
            redraw()
            popup.destroy()
        ttk.Button(popup,text=tr('Usar sugerencia'),command=select).pack(pady=10)
        popup.grab_set()
        win.wait_window(popup)
        win.grab_set()
    if not original:
        ttk.Button(basic,text=tr('Sugerir juegos'),command=suggest).grid(row=7,column=0,sticky='w')
    def commit():
        try:
            n=name.get().strip()
            if not n:raise ValueError(tr('Escribí el nombre del juego.'))
            if not items:raise ValueError(tr('Revisá las ubicaciones y su orden.'))
            policy=('auto','manual','off')[modes.index(mode.get())]
            image=exe.get().strip().strip('"')
            if image or policy=='auto':
                if not Path(image).is_file() or Path(image).suffix.lower()!='.exe':
                    raise ValueError(tr('Elegí el archivo .exe del juego, no el lanzador de la tienda.'))
                image=str(Path(image).resolve())
            key=hashlib.sha256(n.casefold().encode()).hexdigest()
            default=Path.home()/'.partidas-cache'
            g=dict(profile,save=str(items[0][0]),locations=[dict(path=str(p),kind=k) for p,k in items],
                   mode=policy,observe=policy=='auto',on_exit=policy=='auto',
                   exe=image,device=device.get().strip()[:32] or 'PC')
            if policy!='auto':g['auto']=False
            for k in ('mirror','account','key'):
                g.pop(k,None)
            if choice.get()==choices[2]:
                if not connection and 'account' not in profile:raise ValueError(tr('Conectá la cuenta de Google original.'))
                uid=profile.get('account') or connection[1]['permissionId']

                g.update(account=uid,key=key)
                dest=default/uid/key
            else:
                dest=Path(local.get().strip()) if local.get().strip() else default/'local'/key
                if choice.get()==choices[1]:
                    if not Path(mirror.get().strip()).is_absolute() or not Path(mirror.get().strip()).is_dir():
                        raise ValueError(tr('Elegí una carpeta compartida disponible.'))
                    g['mirror']=mirror.get().strip()
            g['cloud']=str(dest)
            if profile and profile.get('pending_upload') and any(g.get(k)!=profile.get(k) for k in ('account','cloud','mirror')):
                raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            if original and (dest!=Path(profile['cloud']) or layout(g)!=layout(profile)):
                if not msg.askyesno('SavePhoenix',tr('Se iniciará otra base local. Las copias anteriores se conservan. ¿Continuar?'),parent=win):return
                for k in ('id','base','manual_restore','synced_id'):
                    g.pop(k,None)
            from ubicaciones import validate_roots
            validate_roots(g)
            if not local.get().strip() or choice.get()==choices[2]:
                dest.mkdir(parents=True,exist_ok=True)
            accept(n,g)
            win.destroy()
        except (OSError,ValueError) as exc:
            msg.showerror('SavePhoenix',str(exc),parent=win)
    nav=ttk.Frame(outer)
    nav.pack(fill='x',pady=(12,0))
    def advance():
        current=steps.index('current')
        if current==0 and not name.get().strip():
            msg.showinfo('SavePhoenix',tr('Escribí el nombre del juego.'),parent=win)
            title.focus_set()
        elif current==0 and mode.get()==modes[0] and not Path(exe.get().strip()).is_file():
            msg.showinfo('SavePhoenix',tr('Elegí el archivo .exe del juego, no el lanzador de la tienda.'),parent=win)
        elif current==1 and not items:
            msg.showinfo('SavePhoenix',tr('Agregá una carpeta o un archivo para continuar.'),parent=win)
        elif current<2:
            steps.select(current+1)
        else:
            commit()
    back=ttk.Button(nav,text=tr('Atrás'),command=lambda:steps.select(steps.index('current')-1))
    back.pack(side='left')
    forward=ttk.Button(nav,command=advance,style='Action.TButton')
    forward.pack(side='right')
    def update_nav(event=None):
        current=steps.index('current')
        forward.config(text=tr('Guardar configuración') if current==2 else tr('Siguiente'))
        back.config(state='disabled' if current==0 else 'normal')
    steps.bind('<<NotebookTabChanged>>',update_nav)
    update_nav()
    win.update_idletasks()
    x=max(0,parent.winfo_rootx()+(parent.winfo_width()-win.winfo_reqwidth())//2)
    y=max(0,parent.winfo_rooty()+(parent.winfo_height()-win.winfo_reqheight())//2)
    win.geometry(f'+{x}+{y}')
    win.grab_set()
    parent.wait_window(win)
