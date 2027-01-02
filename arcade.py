"""Tk UI. All geometry uses device pixels so it also fits a short handheld screen."""
import hashlib
import secrets
from threading import Event
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as msg, simpledialog
from pathlib import Path
from types import SimpleNamespace

import catalogo_local
from idiomas import tr
from version_savephoenix import VERSION
from ubicaciones import layout, location_rows, location_label

BG, PANEL, EDGE = '#0d1023', '#171c36', '#323957'
TEXT, SOFT, AQUA, GOLD = '#f4f5ff', '#b5bfdf', '#56f0d6', '#ffbd65'
FONT = ('Segoe UI', -14)
HEAVY = ('Segoe UI', -14, 'bold')


def brand(parent,compact=False):
    art = tk.Canvas(parent, width=238, height=90 if compact else 139, bg='#191939', highlightthickness=0)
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
    if compact:return
    art.create_text(120,107,text='SAVE PHOENIX',font=('Consolas',-24,'bold'),fill=TEXT)
    art.create_text(119,128,text=VERSION,font=('Consolas',-11,'bold'),fill=AQUA)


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
    style.map('Action.TButton',background=[('disabled','#262e50'),('active','#98ffec')],foreground=[('disabled','#939ab8')])
    style.configure('Ready.TButton',background='#ffc96c',foreground=BG)
    style.map('Ready.TButton',background=[('disabled','#262e50'),('active','#ffe2aa')],foreground=[('disabled','#939ab8')])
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
        sky=max(36,int(h*.24))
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
        horizon=int(h*.31)
        panel.create_rectangle(0,sky,w,horizon,fill='#181332',outline='')
        for i in range(-14,15):
            panel.create_line(mid+20*i,sky,mid+w*i/6,horizon,fill='#633f98')
        for t in (0,.09,.22,.42,.68,1):
            y=sky+int(t*(horizon-sky))
            panel.create_line(0,y,w,y,fill='#8658c4')
        invite=tr('¿Querés buscar juegos compatibles instalados y recuperar partidas anteriores?')
        instructions=tr('En «{add}», elegí «{find}» o agregá la carpeta manualmente.').format(
            add=tr('Agregar juego'),find=tr('Buscar partidas conocidas'))
        panel.create_text(mid,h*.76,text=invite+'\n'+instructions,tags='invite',
                          font=FONT,fill=TEXT,width=w-52,justify='center')
    panel.bind('<Configure>',draw)
    panel.redraw=draw
    return panel


def profile_menu(root, top):
    # Pixel art drawn once by Tk, independent of installed fonts.
    sprites = {
        'phoenix': ('R          R','RO    OO  OR',' RY  OYO YO ',' ROY O Y OY ','  ROYOOOYR  ',
                    '   RROOOR   ','  RROYYORR  ','    OYRO    ','   OR R O   ','  R   R  R  '),
        'ghost': ('    VVVV    ','  VVWWVVVV  ',' VVWWVVVVVV ',' VVVVVVVVVV ',' VVNAVVNAVV ',
                  ' VVNAVVNAVV ',' VPPVVVVPPV ',' VVVVNNVVVV ',' VVVVVVVVVV ',' VV  VV  VV '),
        'robot': ('     YY     ','     AA     ','  AAAAAAAA  ',' AWAAAAAAAB ',' ABNANNANBB ',
                  'YABNANNANBBY','YABNNNNNNBBY',' AAAAAAAAAB ','  BBBBBBBB  ','   A    A   '),
        'pad': ('            ','  AA    AA  ',' BBBBBBBBBB ','BWWWBBBBBYPB','WWNWWBBBPBPB',
                'BWWWBBBBBPBB','BBBBBBBBBBBB','BBB      BBB','BB        BB','            '),
    }
    colors=dict(R='#ff525e',O='#ff923b',Y='#ffe777',A=AQUA,B='#658aff',
                W=TEXT,N=BG,V='#b693ff',P='#ff79ab')
    images={}
    for name,rows in sprites.items():
        art=tk.PhotoImage(master=root,width=12,height=10)
        for y,row in enumerate(rows):
            for x,pixel in enumerate(row):
                if pixel!=' ':art.put(colors[pixel],(x,y))
        images[name]=art.zoom(3,3)
    ttk.Style(root).configure('Avatar.TButton',background='#514388',foreground=TEXT,
                              bordercolor=AQUA,lightcolor=AQUA,darkcolor=AQUA)
    panel=ttk.Frame(root,padding=12,relief='solid',borderwidth=1)
    def toggle():
        if panel.winfo_ismapped():
            panel.place_forget()
        else:
            panel.place(in_=top,relx=1,rely=1,y=4,anchor='ne')
            panel.lift()
            buttons['phoenix'].focus_set()
    trigger=ttk.Button(top,image=images['phoenix'],compound='left',width=0,style='Toolbar.TButton',
                       command=toggle,cursor='hand2',takefocus=True)
    trigger.pack(side='right',padx=(8,0))
    def dismiss(event):
        widget=event.widget
        while widget is not None:
            if widget in (trigger,panel):return
            widget=getattr(widget,'master',None)
        panel.place_forget()
    root.bind('<Button-1>',dismiss,add='+')
    root.bind('<Escape>',lambda e:panel.place_forget(),add='+')
    row=ttk.Frame(panel)
    row.pack(side='bottom',pady=(8,0))
    menu=SimpleNamespace(panel=panel)
    buttons={}
    for name,image in images.items():
        button=ttk.Button(row,image=image,compound='top',width=9,
                          command=lambda key=name:menu.choose(key))
        button.pack(side='left',padx=2)
        buttons[name]=button
    def render(selected):
        trigger.config(image=images.get(selected,images['phoenix']),text=tr('Usuario actual'))
        names=(tr('Fénix'),tr('Fantasma'),tr('Robot'),tr('Control'))
        for (name,button),caption in zip(buttons.items(),names):
            button.config(text=caption,
                          style='Avatar.TButton' if name==selected else 'TButton')
    menu.render=render
    return menu


class GameLibrary:
    """One selection, independent of search text and the visible row order."""
    def __init__(self,parent,games):
        self.games=games
        self.pending_restore=lambda g:False
        self.name=next(iter(games),'')
        self.state='normal'
        self.changed=None
        self.panel=ttk.Frame(parent,height=1)
        self.panel.pack(fill='both',expand=True,pady=4)
        self.panel.pack_propagate(False)
        self.search=ttk.Frame(self.panel)
        self.caption=ttk.Label(self.search)
        self.caption.pack(side='left',padx=(0,4))
        self.query=tk.StringVar(parent)
        self.entry=ttk.Entry(self.search,textvariable=self.query,width=6)
        self.entry.pack(side='left',fill='x',expand=True)
        self.clear=ttk.Button(self.search,text='×',width=2,command=self.reset)
        self.clear.pack(side='right')
        style=ttk.Style(parent)
        style.configure('Games.Treeview',background=PANEL,fieldbackground=PANEL,rowheight=34,font=FONT)
        style.map('Games.Treeview',background=[('selected','#54449b')],foreground=[('selected','white')])
        self.tree=tree=ttk.Treeview(self.panel,show='',columns=('game','mode'),selectmode='browse',
                                    style='Games.Treeview',height=1,takefocus=True)
        tree.column('game',width=120,minwidth=60)
        tree.column('mode',width=82,stretch=False,anchor='center')
        scroll=ttk.Scrollbar(self.panel,command=tree.yview)
        scroll.pack(side='right',fill='y')
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill='both',expand=True)
        # Treeview's default double click expands a branch, even when filtering
        # has put a different game under the pointer. Every tap selects its row.
        tree.bind('<Double-Button-1>',self.tap)
        tree.bind('<<TreeviewSelect>>',self.select)
        self.entry.bind('<Escape>',self.reset)
        self.entry.bind('<Down>',self.enter)
        self.query.trace_add('write',self.filter)
        from tkinter.font import Font
        self.font=Font(root=parent,font=FONT)
        self.rows={}
        self.hint=ttk.Label(self.panel,foreground=GOLD,wraplength=208)
        self.matches=None
        self.last_modes={}
        self.update()

    def tap(self,event):
        row=self.tree.identify_row(event.y)
        if row and self.state!='disabled':
            self.tree.focus_set()
            self.tree.focus(row)
            self.tree.selection_set(row)
        return 'break'

    def reset(self,event=None):
        if self.state=='disabled':return 'break'
        self.query.set('')
        self.entry.focus_set()
        return 'break'

    def enter(self,event):
        self.tree.focus_set()
        return 'break'

    def get(self):
        return self.name if self.name in self.games else ''

    def cget(self,key):
        return self.state

    def config(self,state):
        self.state=state
        for w in (self.entry,self.clear,self.tree):
            w.state(['disabled' if state=='disabled' else '!disabled'])

    def choose(self,name):
        self.name=name
        self.query.set('')
        self.update()

    def update(self):
        lost=bool(self.name and self.name not in self.games)
        if lost:self.name=''
        self.show_matches()
        if len(self.games)>4 and not self.search.winfo_manager():
            self.search.pack(side='top',fill='x',before=self.tree,pady=(0,4))
        elif len(self.games)<=4:
            self.search.pack_forget()
            if self.query.get():self.query.set('')
        if list(self.rows.values())!=list(self.games):
            for row in self.rows:self.tree.delete(row)
            self.rows={self.tree.insert('','end'):name for name in self.games}
            self.titles=self.distinct_titles()
            self.last_modes.clear()
            self.filter()
        for row,name in self.rows.items():
            g=self.games[name]
            pending=any(g.get(k) for k in ('pending_backup','pending_upload','folder_pending')) or (g.get('external') or {}).get('pending')
            if pending or (name==self.name and self.pending_restore(g)):mode=tr('Pendiente')
            elif g.get('account'):mode='Drive'
            elif g.get('mirror'):mode=tr('Espejo')
            else:mode=tr('Local')
            if self.last_modes.get(row)!=mode:
                self.tree.item(row,values=(self.titles[name],mode))
                self.last_modes[row]=mode

        if lost and self.changed:self.changed()

    def distinct_titles(self):
        from collections import Counter
        from unicodedata import normalize
        def key(text):
            return ' '.join(normalize('NFKC',text).casefold().split())
        titles={name:self.short_title(' '.join(name.split())) for name in self.games}
        counts=Counter(map(key,titles.values()))
        # Reserve even natural titles that look like generated labels. Allocate
        # over the full library, never just the current search results.
        used=set(counts)
        number=0
        for name,label in titles.items():
            if label and counts[key(label)]==1:continue
            while True:
                number+=1
                prefix=f'{number} · '
                candidate=prefix+self.short_title(label,122-self.font.measure(prefix))
                if key(candidate) not in used:break
            titles[name]=candidate
            used.add(key(candidate))
        return titles

    def short_title(self,name,width=122):
        # Keep edition suffixes visible. Never use this label to identify a game.
        if self.font.measure(name)<=width:return name
        n=min(len(name)//2,14)
        while n and self.font.measure(name[:n]+'…'+name[-n:])>width:n-=1
        return name[:n]+'…'+name[-n:] if n else '…'

    def show_matches(self):
        suffix='' if self.matches is None else f' · {self.matches}'
        self.caption.config(text=tr('Buscar')+suffix,foreground=GOLD if self.matches==0 else SOFT)

        if self.matches==0 and self.name:
            self.hint.config(text=tr('Sin coincidencias. Se mantiene el juego activo.'))
            if not self.hint.winfo_manager():self.hint.pack(before=self.tree,fill='x')
        else:self.hint.pack_forget()

    def filter(self,*args):
        text=self.query.get().strip().casefold()
        visible=[r for r,n in self.rows.items() if text in n.casefold()]
        active=next((r for r,n in self.rows.items() if n==self.name),None)
        self.matches=len(visible) if text else None
        self.show_matches()
        # Pin the active game even if the filter matches nothing.
        if active and active not in visible:visible.insert(0,active)
        self.tree.set_children('',*visible)
        if active:
            self.tree.focus(active)
            if self.tree.selection()!=(active,):self.tree.selection_set(active)
            self.tree.see(active)
        else:
            self.tree.focus('')
            selected=self.tree.selection()
            if selected:self.tree.selection_remove(*selected)

    def select(self,event):
        selected=self.tree.selection()
        if not selected or self.state=='disabled':
            self.filter()
            return
        name=self.rows[selected[0]]
        if name!=self.name:
            self.name=name
            self.filter()
            if self.changed:self.changed()


def shell(root):
    theme(root)
    available_w=max(1,root.winfo_screenwidth()-28)
    available_h=max(1,root.winfo_screenheight()-88)
    compact=available_h<600
    root.minsize(min(895,available_w),min(600,available_h))
    def medium(event=None):
        root.attributes('-fullscreen',False)
        root.state('normal')
        w,h=min(1080,available_w),min(690,available_h)
        root.geometry(f'{w}x{h}+{(root.winfo_screenwidth()-w)//2}+{max(0,(root.winfo_screenheight()-h)//2-25)}')
    def toggle(event=None):
        if root.attributes('-fullscreen'): medium()
        else: root.attributes('-fullscreen',True)
    ttk.Style(root).configure('Toolbar.TButton',padding=(4,3) if compact else (8,7),
                              font=('Segoe UI',-12,'bold') if compact else HEAVY)
    medium()
    root.bind('<F11>',toggle)
    root.bind('<Escape>',lambda e: medium() if root.attributes('-fullscreen') else None)
    side=ttk.Frame(root,width=240)
    side.pack(side='left',fill='y',padx=(18,0),pady=16)
    side.pack_propagate(False)
    brand(side,compact)
    right=ttk.Frame(root,padding=(10,6) if compact else (20,15))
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
    if compact:
        # Allow taller system fonts (including CJK) without clipping restore actions.
        style = ttk.Style(root)
        style.configure('TButton', padding=(8, 2))
        style.configure('TNotebook.Tab', padding=(16, 3))
        log.configure(padding=(12, 4))
    book.add(log,text=tr('Historial'))
    book.add(settings,text=tr('Automatización'))
    transfers=ttk.Frame(book,padding=(12,4 if compact else 12))
    book.add(transfers,text=tr('Recuperación y USB'))
    if compact:settings.configure(padding=(12,4))
    intro=welcome(right)
    return SimpleNamespace(side=side, top=top, profile=profile_menu(root,top), log=log, settings=settings, transfers=transfers, banner=banner,
                           book=book, intro=intro, foot=foot, toggle=toggle, medium=medium)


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


def _catalog_choices(parent, rows, finish, *, by_name=False, matched=False):
    """One explicit selection. The list never starts a search on its own."""
    listing=ttk.Frame(parent)
    listing.pack(fill='x')
    names=tk.Listbox(listing,height=6,width=48,exportselection=False,selectmode='browse')
    if len(rows)>6:
        bar=ttk.Scrollbar(listing,command=names.yview)
        bar.pack(side='right',fill='y')
        names.configure(yscrollcommand=bar.set)
    names.pack(fill='x',expand=True)
    for _,title,_ in rows:
        names.insert('end',title)
    details=ttk.Frame(parent)
    details.pack(fill='x',pady=5)
    text=tk.Text(details,height=5,width=62,wrap='char',state='disabled')
    scroll=ttk.Scrollbar(details,command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    text.pack(fill='x',expand=True)
    warning=ttk.Label(parent,wraplength=490)
    warning.pack(anchor='w')

    def selected():
        indices=names.curselection()
        if len(indices)!=1:return
        row=rows[indices[0]]
        entries=[e for e in catalogo_local.CATALOG if (e['appid'],e['title'])==row[:2]]
        if len(entries)==1:return row,entries[0]['source']

    def display(event=None):
        choice=selected()
        use.config(state='normal' if choice else 'disabled')
        text.config(state='normal')
        text.delete('1.0','end')
        warning.config(text='')
        if choice:
            (key,_,path),source=choice
            if path is not None:text.insert('end',str(path)+'\n')
            text.insert('end',tr('Fuente oficial')+' · '+source)
            if key in ('1145350','1145360','237930'):
                warning.config(text=tr('Esta carpeta también puede incluir ajustes y registros. Para guardar solo el progreso, cancelá y usá «+ Archivos».'))
        text.config(state='disabled')

    def choose():
        choice=selected()
        if choice:
            use.config(state='disabled')
            finish(choice[0])

    use=ttk.Button(parent,text=tr('Buscar carpeta') if by_name else tr('Revisar carpeta'),
                   command=choose,state='disabled')
    use.pack(pady=3)
    names.bind('<<ListboxSelect>>',display)
    if matched:
        names.selection_set(0)  # The user already chose this exact title.
        display()
    names.focus_set()


def editor(parent, original, profile, connection, accept, background, search_guard, *, preview=False):
    if preview:
        win=tk.Frame(parent,bg=BG)
    else:
        win=tk.Toplevel(parent)
        win.transient(parent)
        win.configure(bg=BG)
        win.title(tr('Configurar juego'))
        win.resizable(True,True)
    footer=ttk.Frame(win,padding=(16,6))
    footer.pack(side='bottom',fill='x')
    scroll=ttk.Scrollbar(win)
    scroll.pack(side='right',fill='y')
    view=tk.Canvas(win,bg=BG,highlightthickness=0,yscrollcommand=scroll.set)
    view.pack(fill='both',expand=True)
    scroll.config(command=view.yview)
    block=ttk.Frame(view,padding=(16,8))
    window=view.create_window(0,0,window=block,anchor='nw')
    view.bind('<Configure>',lambda e:view.itemconfigure(window,width=e.width))
    block.bind('<Configure>',lambda e:view.config(scrollregion=view.bbox('all')))
    def wheel(event):
        if event.widget is not box:view.yview_scroll(-1 if event.delta>0 else 1,'units')
    win.bind('<MouseWheel>',wheel)
    block.columnconfigure(1,weight=1)
    def field(row,title,initial='',values=None,browse=None):
        label=ttk.Label(block,textvariable=title) if isinstance(title,tk.StringVar) else ttk.Label(block,text=title)
        label.grid(row=row,column=0,sticky='w',padx=(0,10),pady=6)
        var=tk.StringVar(win,value=initial)
        if values:
            widget=ttk.Combobox(block,textvariable=var,values=values,state='readonly',width=40,font=FONT)
        else:
            widget=ttk.Entry(block,textvariable=var,width=48,font=FONT)
        widget.grid(row=row,column=1,sticky='ew',pady=4)
        if browse:
            def choose():
                value=browse()
                if value: var.set(value)
            ttk.Button(block,text='...',width=3,command=choose).grid(row=row,column=2,padx=(6,0))
        return var,widget
    new_drive_key=secrets.token_hex(32)
    linking=not original and bool(profile.get('drive_folder'))
    name,title=field(1,tr('Nombre del juego'),original or profile.get('game_name',''))
    if original: title.configure(state='readonly')
    device,_=field(2,tr('Alias del dispositivo'),profile.get('device','PC'))
    exe_label=tk.StringVar(win)
    exe,_=field(3,exe_label,profile.get('exe',''),
                browse=lambda:fd.askopenfilename(parent=win,filetypes=[(tr('Juego'),'*.exe')]))
    policies=('manual','auto','off','launcher')
    modes=[tr('Al pulsar Respaldar ahora'),tr('Automático al cerrar'),tr('Desactivado'),
           tr('Al cerrar si inicio desde SavePhoenix')]
    previous=profile.get('mode') or ('auto' if profile.get('observe') else
                                    'launcher' if profile.get('on_exit') else 'manual')
    if previous not in policies:previous='auto' if profile.get('observe') else 'manual'
    mode,mode_choice=field(4,tr('Cuándo crear una copia'),modes[policies.index(previous)],modes)
    if linking:mode_choice.configure(state='disabled')
    guidance=ttk.Label(block,wraplength=660)
    guidance.grid(row=5,columnspan=3,sticky='w')
    ttk.Label(block,text=tr('Elegí los datos de progreso. Evitá la instalación del juego y la carpeta de los ZIP.'),
              wraplength=640).grid(row=8,columnspan=3,sticky='w',pady=(0,4))
    header=ttk.Frame(block)
    header.grid(row=7,columnspan=3,sticky='ew',pady=5)
    ttk.Label(header,text=tr('1. Dónde guarda el juego sus partidas'),foreground=AQUA,font=HEAVY).pack(side='left')
    items=[dict(row) for row in location_rows(profile)] if original else []
    box=tk.Listbox(block,font=FONT,height=3,width=65,background=PANEL,foreground=TEXT,selectbackground='#504c9e',
                   highlightthickness=0,borderwidth=0,exportselection=False)
    box.grid(row=9,columnspan=3,sticky='ew')
    missing=tr('Falta la partida. Agregá su carpeta con + Carpeta o sus archivos con + Archivos.')
    source_note=ttk.Label(block,wraplength=650)
    source_note.grid(row=11,columnspan=3,sticky='w')
    def redraw():
        source_note.config(text=tr('Usá los mismos ID de ubicación en ambos equipos.') if items else missing,
                           foreground=SOFT if items else GOLD)
        box.delete(0,'end')
        for item in items:
            label=item.get('label') or Path(item['path']).name
            box.insert('end',f"{label}   ·   {item['path']}")
    redraw()
    def append(kind):
        values=[fd.askdirectory(parent=win)] if kind=='folder' else fd.askopenfilenames(parent=win)
        items.extend(dict(path=str(Path(v)),kind=kind) for v in values if v)
        redraw()
    def change_id():
        selection=box.curselection()
        if not selection:return
        item=items[selection[0]]
        title=tr('Cambiar ID')
        label=simpledialog.askstring(
            title,tr('Usá el mismo identificador en ambos equipos. No incluyas rutas ni datos privados.'),
            initialvalue=item.get('label') or Path(item['path']).name,parent=win)
        if label is not None:
            try: location_label(dict(item,label=label.strip()))
            except ValueError as exc:
                msg.showerror('SavePhoenix',str(exc),parent=win)
                return
            item['label']=label.strip()
            redraw()
            box.selection_set(selection[0])
    def remove():
        if box.curselection():
            removed=items.pop(box.curselection()[0])
            if suggested.pop(Path(removed['path']),None):known_button.configure(state='normal')
            redraw()
    bar=ttk.Frame(block)
    bar.grid(row=10,columnspan=3,sticky='ew',pady=6)
    for caption,action in [(tr('+ Carpeta'),lambda:append('folder')),(tr('+ Archivos'),lambda:append('file')),
                           (tr('Cambiar ID'),change_id),(tr('Quitar selección'),remove)]:
        ttk.Button(bar,text=caption,command=action).pack(side='left',padx=(0,5))
    def suggest():
        results=suggestions()
        if not results:
            msg.showinfo('SavePhoenix',tr('Sin sugerencias. Elegí las rutas manualmente.'),parent=win)
            return
        popup=tk.Toplevel(win)
        popup.transient(win)
        popup.title(tr('Explorar carpetas locales y Steam (avanzado)'))
        names=ttk.Combobox(popup,values=sorted(results),state='readonly',width=45)
        names.pack(padx=16,pady=15)
        names.current(0)
        def select():
            path,image=results[names.get()]
            if not name.get().strip():name.set(names.get())
            if image and not exe.get().strip():exe.set(image)
            if path and not items:items.append(dict(path=str(Path(path)),kind='folder'))
            redraw()
            popup.destroy()
        ttk.Button(popup,text=tr('Usar sugerencia'),command=select).pack(pady=10)
        popup.grab_set()
        win.wait_window(popup)
        win.grab_set()
    suggested={}
    def search(appid=None,advanced=False,verify=None,*,by_name=False):
        cancelled=Event()
        def guard():
            if cancelled.is_set():raise InterruptedError()
            search_guard()
        pane=tk.Toplevel(win)
        pane.title(tr('Buscar partidas conocidas'))
        pane.transient(win)
        note=ttk.Label(pane,text=tr('Buscando partidas…'),wraplength=510)
        note.pack(padx=16,pady=10)
        choices=ttk.Frame(pane)
        choices.pack(fill='x',padx=12)
        result=[]
        def finish(value):
            result.append(value)
            pane.destroy()
        def approve(row):
            _,game,path=row
            if any(Path(item['path'])==path for item in items):
                finish(None)
                return
            question=tr('¿Agregar esta carpeta al perfil? Revisá la ruta antes de guardar.')
            ok=msg.askyesno(pane.title(),game+'\n'+str(path)+'\n\n'+question,parent=pane,default=msg.NO)
            finish(row if ok is True else None)
        def done(rows):
            if not pane.winfo_exists():return
            if isinstance(rows,Exception):
                note.config(text=tr('Cerrá el juego y volvé a intentar.') if advanced else
                            tr('Cerrá el juego y verificá que Steam esté disponible.'))
                return
            if verify is not None:
                finish(rows==[verify])
                return
            if not rows or (advanced and (len(rows)!=1 or rows[0][0]!=appid)):
                note.config(text=tr('Sin sugerencias. Elegí las rutas manualmente.'))
                return
            note.config(text=tr('Carpeta encontrada por nombre. No se comprobó la instalación.') if advanced
                        else tr('Instalados en Steam. Elegí un juego y revisá la ruta.'))
            _catalog_choices(choices,rows,approve,matched=advanced)
        if not advanced and verify is None and not by_name:
            ttk.Button(pane,text=tr('Elegir por nombre sin Steam'),command=lambda:finish('manual')).pack(pady=4)
        ttk.Button(pane,text=tr('Cancelar'),command=pane.destroy).pack(pady=8)
        pane.bind('<Escape>',lambda event:pane.destroy())
        pane.grab_set()
        pane.focus_set()
        try:
            if by_name:
                note.config(text=tr('Elegí un título. Solo se buscará su carpeta estándar, sin comprobar la instalación.'))
                titles=[(r['appid'],r['title'],None) for r in catalogo_local.CATALOG]
                _catalog_choices(choices,titles,finish,by_name=True)
            else:
                background(lambda:catalogo_local.candidates(guard,appid=appid,advanced=advanced),done)
            win.wait_window(pane)
        finally:
            cancelled.set()
            if pane.winfo_exists():pane.destroy()
            if win.winfo_exists():win.grab_set()
        return result[0] if result else None
    def known():
        pane=tk.Toplevel(win)
        pane.title(tr('Buscar partidas conocidas'))
        pane.transient(win)
        panel=ttk.Frame(pane,padding=16)
        panel.pack(fill='both',expand=True)
        ttk.Label(panel,wraplength=430,text=tr('Recomendamos elegir por nombre. También podés cancelar y usar + Carpeta o + Archivos.')).pack(pady=(0,8))
        mode=[]
        def choose(value):
            mode.append(value)
            pane.destroy()
        first=ttk.Button(panel,text=tr('Elegir por nombre sin Steam'),style='Action.TButton',
                         command=lambda:choose('manual'))
        first.pack(fill='x',pady=3)
        ttk.Button(panel,text=tr('Buscar juegos instalados en Steam (opcional)'),
                   command=lambda:choose('steam')).pack(fill='x',pady=3)
        ttk.Button(panel,text=tr('Explorar carpetas locales y Steam (avanzado)'),
                   command=lambda:choose('legacy')).pack(fill='x',pady=3)
        ttk.Button(panel,text=tr('Cancelar'),command=pane.destroy).pack(pady=(10,0))
        pane.bind('<Escape>',lambda event:pane.destroy())
        pane.grab_set()
        first.focus_set()
        try:win.wait_window(pane)
        finally:
            if win.winfo_exists():win.grab_set()
        if not mode:return
        if mode[0]=='legacy':
            suggest()
            return
        row=search() if mode[0]=='steam' else 'manual'
        advanced=row=='manual'
        if advanced:
            title=search(by_name=True)
            if not title:return
            row=search(title[0],True)
        if not row:return
        _,game,path=row
        if not name.get().strip():name.set(game)
        suggested[path]=(row,advanced)
        known_button.configure(state='disabled')
        items.append(dict(path=str(path),kind='folder'))
        redraw()
    if not original and not linking:
        discovery=ttk.Frame(block)
        discovery.grid(row=0,columnspan=3,sticky='ew',pady=(0,6))
        known_button=ttk.Button(discovery,text=tr('Buscar partidas conocidas'),command=known)
        known_button.pack(side='left',padx=(0,10))
        ttk.Label(discovery,wraplength=370,text=tr('Opcional: detectá juegos compatibles de Steam o elegí por nombre sin Steam.')).pack(side='left')
    ttk.Label(block,text=tr('2. Dónde guarda SavePhoenix las copias'),foreground=AQUA,
              font=HEAVY).grid(row=12,columnspan=3,sticky='w',pady=(12,4))
    target=tk.StringVar(win,value='drive' if 'account' in profile else 'mirror' if profile.get('mirror') else 'pc')
    destination=tk.StringVar(win,value='mirror' if profile.get('mirror') else 'drive')
    options=ttk.Frame(block)
    options.grid(row=13,columnspan=3,sticky='w')
    providers=ttk.Frame(block)
    providers.grid(row=14,columnspan=3,sticky='w')
    detail=ttk.Label(block,wraplength=660)
    detail.grid(row=15,columnspan=3,sticky='w',pady=4)
    advanced=tk.BooleanVar(win,value=False)
    mirror,_=field(16,tr('Carpeta sincronizada'),profile.get('mirror',''),browse=lambda:fd.askdirectory(parent=win))
    local,_=field(18,tr('Historial local'),profile.get('cloud','') if not profile.get('account') else '',
                  browse=lambda:fd.askdirectory(parent=win))
    fields={i:block.grid_slaves(row=i) for i in (16,18)}
    offline=tr('Drive sin conectar. Conectá Google desde la ventana principal o elegí «Solo en esta PC».')
    def display_target(reveal=True):
        policy=policies[mode_choice.current()]
        required=linking or policy in ('auto','launcher')
        exe_label.set(tr('Ejecutable directo del juego')+' · '+(tr('Requerido') if required else tr('Opcional')))
        help_text=tr('Con el juego cerrado, podés usar Respaldar ahora.')
        if policy=='off':help_text=tr('Perfil desactivado. Editalo para continuar.')
        elif policy in ('auto','launcher'):
            help_text+=' '+tr('Automático al cerrar requiere el .exe del juego. Funciona también sin Drive.')
        guidance.config(text=help_text)
        if target.get()=='pc':providers.grid_remove()
        else:providers.grid()
        direct=target.get()=='drive'
        synced=target.get()=='mirror'
        for row,visible in [(16,synced),(18,advanced.get() and not direct)]:
            for widget in fields[row]:
                if visible:widget.grid()
                else:widget.grid_remove()
        if direct:
            toggle.grid_remove()
            hint=tr('Historial en esta PC. Drive usa la carpeta de la cuenta sin escribir una ruta.') if connection else offline
        else:
            toggle.grid()
            if synced:hint=tr('Elegí una carpeta exclusiva de OneDrive o Drive para escritorio. El proveedor sincroniza los ZIP.')
            elif local.get().strip():hint=tr('Historial local configurado. Revisá la ruta en Opciones avanzadas.')
            else:hint=tr('SavePhoenix crea el historial local automáticamente. No hace falta indicar una ruta.')
        explanation=(tr('Sin sincronizar.') if target.get()=='pc' else
                     tr('Sincronizar no activa el respaldo al cerrar. Elegilo en «Cuándo crear una copia».'))
        detail.config(text=explanation+' '+hint)
        if reveal:
            win.update_idletasks()
            view.yview_moveto(1)
    state='disabled' if linking else 'normal'
    local_choice=ttk.Radiobutton(options,text=tr('Solo en esta PC'),variable=target,value='pc',command=display_target,state=state)
    local_choice.pack(side='left',padx=(0,16))
    def sync_target():
        target.set(destination.get())
        display_target()
    # The provider is remembered while switching back and forth in this dialog.
    sync_choice=ttk.Radiobutton(options,text=tr('Sincronizar copias'),variable=target,
                                value=destination.get(),command=sync_target,state=state)
    sync_choice.pack(side='left')
    def provider_changed():
        sync_choice.configure(value=destination.get())
        sync_target()
    for value,caption in [('drive',tr('En esta PC + Google Drive')),('mirror',tr('Carpeta sincronizada (avanzado)'))]:
        ttk.Radiobutton(providers,text=caption,value=value,variable=destination,command=provider_changed,
                        state=state).pack(side='left',padx=(0,14))
    mode_choice.bind('<<ComboboxSelected>>',lambda event:display_target(False))
    toggle=ttk.Checkbutton(block,text=tr('Opciones avanzadas'),variable=advanced,command=display_target)
    toggle.grid(row=17,columnspan=3,sticky='w')
    trace=local.trace_add('write',lambda *_:display_target(False))
    display_target(False)
    if preview:
        # Same fields and layout, without saving, browsing or invoking commands.
        def freeze(parent):
            for child in parent.winfo_children():
                if 'command' in child.keys():child.configure(command='')
                if type(child) in (ttk.Entry,tk.Listbox):child.configure(state='disabled')
                freeze(child)
        freeze(block)
        # Keep Tk variables alive after the editor factory returns.
        win.preview_values=(mode, target, destination, advanced, exe_label)
        source_note.grid_remove()
        toggle.grid_remove()
        local.trace_remove('write',trace)
        return win,view,block,bar.winfo_children()[0],options,mode_choice,footer
    def commit():
        try:
            n=name.get().strip()
            if not n:raise ValueError(tr('Escribí el nombre del juego.'))
            if not items:
                view.yview_moveto(0)
                raise ValueError(missing)
            direct=target.get()=='drive'
            if direct and not connection and 'account' not in profile:raise ValueError(offline)
            if target.get()=='mirror' and not mirror.get().strip():
                raise ValueError(tr('Elegí la carpeta sincronizada o seleccioná «Solo en esta PC».'))
            for item in items:
                path=Path(item['path'])
                if path in suggested:
                    row,advanced=suggested[path]
                    valid=search(row[0],advanced,verify=row)
                    if valid is None:return
                    if not valid:
                        raise ValueError(tr('Sin sugerencias. Elegí las rutas manualmente.'))
            policy=policies[modes.index(mode.get())]
            image=exe.get().strip().strip('"')
            if image or policy in ('auto','launcher') or linking:
                if not Path(image).is_file() or Path(image).suffix.lower()!='.exe':
                    raise ValueError(tr('Elegí el archivo .exe del juego, no el lanzador de la tienda.'))
                image=str(Path(image).resolve())
            key=hashlib.sha256(n.casefold().encode()).hexdigest()
            if direct:key=profile.get('game_key') or new_drive_key
            default=Path.home()/'.partidas-cache'
            g=dict(profile,save=items[0]['path'],locations=[dict(item) for item in items],
                   mode=policy,observe=policy=='auto',on_exit=policy in ('auto','launcher'),
                   exe=image,device=device.get().strip()[:32] or 'PC')
            if original and policy==previous:
                for flag in ('observe','on_exit'):
                    if flag in profile:g[flag]=profile[flag]
            elif policy!='auto':g['auto']=False
            for k in ('mirror','account','key'):
                g.pop(k,None)
            if direct:
                uid=profile.get('account') or connection[1]['permissionId']
                g.update(account=uid,key=key)
                dest=default/uid/key
                if profile.get('drive_folder') and profile.get('drive_linked',True):
                    dest=default/uid/('linked-'+hashlib.sha256(profile['drive_folder'].encode()).hexdigest())
                if original and 'account' in profile:dest=Path(profile['cloud'])
            else:
                dest=Path(local.get().strip()) if local.get().strip() else default/'local'/key
                if target.get()=='mirror':g['mirror']=mirror.get().strip()
            g['cloud']=str(dest)
            changed=any(g.get(k)!=profile.get(k) for k in ('account','mirror'))
            if original and ((profile.get('pending_upload') and
                              (changed or g['cloud']!=profile['cloud'] or layout(g)!=layout(profile)))
                             or (profile.get('pending_backup') and not g.get('observe'))
                             or (profile.get('external',{}).get('pending') and policy=='manual' and (changed or previous!='manual'))):
                raise ValueError(tr('Completá las copias pendientes antes de cambiar el destino o el modo.'))
            if original and changed and not msg.askyesno('SavePhoenix',
                    tr('¿Cambiar la sincronización? Los historiales anteriores se conservan en sus destinos.'),parent=win):
                return
            if changed:
                g.pop('synced_id',None)
                g['auto']=False
            if original and (dest!=Path(profile['cloud']) or layout(g)!=layout(profile)):
                if not msg.askyesno('SavePhoenix',tr('Se iniciará otra base local. Las copias anteriores se conservan. ¿Continuar?'),parent=win):return
                for k in ('id','base','manual_restore','synced_id'):
                    g.pop(k,None)
            from ubicaciones import validate_roots
            validate_roots(g)
            if linking:
                if dest.exists() and any(dest.iterdir()):
                    raise ValueError(tr('El historial local ya contiene datos. Revisá el destino.'))
                ids='\n'.join(location_label(item) for item in items)
                if not msg.askyesno('SavePhoenix',tr('¿Confirmás que los ID de las ubicaciones coinciden con los del otro equipo?')+'\n'+ids,parent=win):
                    return
            if not local.get().strip() or direct:
                dest.mkdir(parents=True,exist_ok=True)
            accept(n,g)
            win.destroy()
        except (OSError,ValueError) as exc:
            msg.showerror('SavePhoenix',str(exc),parent=win)
    ttk.Button(footer,text=tr('Cancelar'),command=win.destroy).pack(side='right',padx=(8,0))
    ttk.Button(footer,text=tr('Guardar configuración'),command=commit,style='Action.TButton').pack(fill='x')
    win.update_idletasks()
    width=max(690,block.winfo_reqwidth())+scroll.winfo_reqwidth()
    height=min(win.winfo_screenheight()-95,block.winfo_reqheight()+footer.winfo_reqheight()+8)
    win.minsize(width,320)
    def reveal_field(event):
        widget=event.widget
        if widget.master is not block:return
        top=widget.winfo_y()
        if top<view.canvasy(0) or top+widget.winfo_height()>view.canvasy(view.winfo_height()):
            view.yview_moveto(max(0,top-40)/max(1,block.winfo_height()))
    win.bind('<FocusIn>',reveal_field)
    x=max(0,min(win.winfo_screenwidth()-width,parent.winfo_rootx()+(parent.winfo_width()-width)//2))
    y=max(28,min(win.winfo_screenheight()-height-50,parent.winfo_rooty()+(parent.winfo_height()-height)//2))
    win.geometry(f'{width}x{height}+{x}+{y}')
    win.grab_set()
    try:parent.wait_window(win)
    finally:local.trace_remove('write',trace)
