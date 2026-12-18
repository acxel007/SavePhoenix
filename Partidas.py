import idiomas
from idiomas import tr
import hashlib,json,os,re,shutil,subprocess,tempfile,uuid,zipfile,datetime,sys,time,queue,threading
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

from ubicaciones import (check, roots, layout, source_files, fingerprints, validate_roots,
                         recover_set, restore_set, hash_file)

def scan(folder):
    return fingerprints([(folder,'folder')])

def local_files(g):
    return fingerprints(roots(g))

def restore_marker(s):
    key=digest(os.fsencode(os.path.normcase(str(s))))[:24]
    return s.parent/('.savephoenix-restore-'+key+'.json')

def fsync_directory(p):
    # Windows does not expose portable directory fsync through os.open.
    if os.name!='nt':
        try:
            fd=os.open(p,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
            try: os.fsync(fd)
            finally: os.close(fd)
        except OSError:
            pass

def write_restore_marker(s,old):
    marker=restore_marker(s)
    fd,name=tempfile.mkstemp(prefix='.savephoenix-journal-',dir=s.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump({'previous':old.name},f)
            f.flush()
            os.fsync(f.fileno())
        # Never silently replace an outstanding record.
        if os.path.lexists(marker):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        tmp.replace(marker)
        fsync_directory(s.parent)
        return marker
    finally:
        tmp.unlink(missing_ok=True)

def recover_interrupted_restore(s):
    marker=restore_marker(s)
    if not os.path.lexists(marker): return False
    check(marker)
    try:
        name=json.loads(marker.read_text(encoding='utf-8'))['previous']
        if not isinstance(name,str) or not re.fullmatch(re.escape(s.name)+r'\.previa-[a-f0-9]{8}',name):
            raise ValueError()
    except (OSError,KeyError,TypeError,ValueError) as exc:
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.')) from exc
    old=s.with_name(name)
    if not os.path.lexists(s):
        if not os.path.lexists(old):
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        check(old)
        if not old.is_dir():
            raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
        # Restore the known previous directory; do not promote an incomplete staging directory.
        old.rename(s)
        fsync_directory(s.parent)
        marker.unlink()
        return True
    check(s)
    if not s.is_dir():
        raise ValueError(tr('Hay una restauración pendiente. Revisá la carpeta de partidas.'))
    # The first rename never happened, or the replacement already completed.
    # Keep an existing save and any previous copy exactly as they are.
    marker.unlink()
    return False

def paths(g):
    validate_roots(g)
    s,b=Path(g['save']),Path(g['cloud'])
    items=roots(g)
    if layout(g)==['/']:
        recover_interrupted_restore(s)
    else:
        recover_set(items)
    if not b.is_dir() or any(not (p if k=='folder' else p.parent).is_dir() for p,k in items):
        raise ValueError(tr('Elegí carpetas específicas disponibles.'))
    return s,b

def history(g):
    copies=list(paths(g)[1].glob('PG-*.zip'))
    for p in copies: check(p)
    return sorted(copies,reverse=True)

def backup(g, merge=None, guard=None):
    s,b=paths(g)
    if guard: guard()
    sources=dict(source_files(roots(g)))
    files={name:hash_file(p) for name,p in sources.items()}
    if not files: raise ValueError(tr('No hay partidas para respaldar.'))
    if merge is None and files==g.get('base') and any(p.name==g.get('id') for p in history(g)):
        return False
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
    target=b/('PG-'+stamp+'-'+uuid.uuid4().hex[:10]+'.zip')
    tmp=target.with_suffix('.partial')
    try:
        with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED) as z:
            index=dict(files=files,parent=g.get('id'),created=datetime.datetime.now(datetime.timezone.utc).isoformat())
            index.update(device=g.get('device') or 'PC',layout=layout(g))
            if merge is not None: index['parents']=merge
            z.writestr('index.json',json.dumps(index))
            for name,source in sources.items():
                if guard: guard()
                z.write(source,'data/'+name)
        with zipfile.ZipFile(tmp) as z:
            for name,expected in files.items():
                with z.open('data/'+name) as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:
                        raise ValueError(tr('Falló la verificación.'))
            if guard: guard()
            if local_files(g)!=files:
                raise ValueError(tr('La partida cambió durante la copia. Reintentá.'))
        with tmp.open('rb+') as stream: os.fsync(stream.fileno())
        tmp.rename(target)
        g.update(base=files,id=target.name)
        g.pop('manual_restore',None)
        if 'account' in g or g.get('mirror'): g['pending_upload']=True
        return True
    finally: tmp.unlink(missing_ok=True)

def info(p):
    with zipfile.ZipFile(p) as z: return json.loads(z.read('index.json'))

def graph(g):
    # Los ZIP antiguos registran un solo padre.
    nodes={}
    for p in history(g):
        data=info(p)
        parents=data.get('parents') if 'parents' in data else ([data['parent']] if data['parent'] else [])
        if not isinstance(parents,list) or any(not isinstance(n,str) for n in parents):
            raise ValueError(tr('Historial inválido.'))
        nodes[p.name]=set(parents)
    used=set().union(*nodes.values())
    if used-nodes.keys():
        raise ValueError(tr('Historial incompleto. Sincronizá las copias faltantes.'))
    heads=sorted(nodes.keys()-used)
    pending={n:0 for n in nodes}
    for parents in nodes.values():
        for name in parents: pending[name]+=1
    queue=heads.copy()
    while queue:
        for name in nodes[queue.pop()]:
            pending[name]-=1
            if not pending[name]: queue.append(name)
    if any(pending.values()): raise ValueError(tr('Historial circular. Revisá las copias.'))
    return heads,nodes

def candidate(g):
    if g.get('trial'): raise ValueError(tr('Prueba activa.'))
    if g.get('manual_restore'): return
    heads,nodes=graph(g)
    if not heads: return
    if len(heads)!=1: raise ValueError(tr('Hay versiones en conflicto. Revisá el historial y elegí cuál seguir.'))
    s,b=paths(g)
    if heads[0]==g.get('id'): return
    local=local_files(g)
    if local and (local!=g.get('base') or g.get('id') not in nodes):
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    if not local and g.get('base'):
        raise ValueError(tr('La carpeta quedó vacía. Restaurá manualmente.'))
    p=b/heads[0]
    check_layout(g,info(p))
    return p

def check_layout(g,index):
    if index.get('layout',['/'])!=layout(g):
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))

def apply_ready(g,expected,guard):
    guard()
    p=candidate(g)
    if not p or p.name!=expected: raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
    return restore(g,p,require_closed=guard,clean=True)

def preview(g,p):
    index=info(p)
    check_layout(g,index)
    before=local_files(g)
    files=index['files']
    return tr('Dispositivo {device} · {add} nuevos · {change} cambios · {remove} retirados').format(
        device=index.get('device','—'),add=len(files.keys()-before.keys()),
        change=sum(files[k]!=before[k] for k in files.keys()&before.keys()),
        remove=len(before.keys()-files.keys()))

def resolve(g,p,require_closed=None):
    if g.get('trial'): raise ValueError(tr('Terminá la prueba primero.'))
    heads,_=graph(g)
    if len(heads)<2 or p.name not in heads or p.parent!=paths(g)[1]:
        raise ValueError(tr('Seleccioná una de las versiones en conflicto.'))
    old=restore(g,p,require_closed=require_closed)
    backup(g,merge=heads)
    return old

def validate_profile(name,g,games):
    s,b=paths(g)
    for title,other in games.items():
        if title.strip().casefold()==name.strip().casefold():
            raise ValueError(tr('Ya existe un juego con ese nombre.'))
        for x in validate_roots(g):
            for y in [p.resolve() for p,_ in roots(other)]+[Path(other[k]).resolve() for k in ('cloud','mirror') if other.get(k)]:
                if x==y or x in y.parents or y in x.parents:
                    raise ValueError(tr('Esa carpeta se cruza con otra de {title}. Elegí carpetas independientes.').format(title=title))

def persist(cfg,games):
    tmp=cfg.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(games,f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(cfg)

def restore(g,p,manual=False,require_closed=None,clean=False):
    if require_closed: require_closed()
    s,b=paths(g)
    check(p)
    before=local_files(g)
    if clean and before!=g.get('base',{}):
        raise ValueError(tr('Hay cambios locales. Revisá las versiones antes de jugar.'))
    with zipfile.ZipFile(p) as archive:
        index=json.loads(archive.read('index.json'))
        check_layout(g,index)
        files=index['files']
        if not files: raise ValueError(tr('Respaldo vacío'))
        names=archive.namelist()
        if len(set(names))!=len(names) or set(names)!={'index.json',*('data/'+n for n in files)}:
            raise ValueError(tr('Falló la verificación.'))
        for n in files:
            if (any(x in ('','.','..') or x.endswith((' ','.')) or x.split('.')[0].upper() in
                    ['CON','AUX','PRN','NUL']+['COM'+str(i) for i in range(10)]+['LPT'+str(i) for i in range(10)]
                    for x in n.split('/')) or any(c in n for c in ':\\')):
                raise ValueError(tr('Ruta no válida'))
        if layout(g)!=['/']:
            old=restore_set(roots(g),archive,files,before,require_closed)
            g.update(base=files,id=p.name)
            if manual:g['manual_restore']=True
            else:g.pop('manual_restore',None)
            return old
    stage=Path(tempfile.mkdtemp(prefix='.savephoenix-stage-',dir=s.parent))
    old=s.with_name(s.name+'.previa-'+uuid.uuid4().hex[:8])
    try:
        with zipfile.ZipFile(p) as z:
            for n,h in files.items():
                dest=stage/n
                if stage not in dest.resolve().parents: raise ValueError(n)
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open('data/'+n) as src,dest.open('xb') as out:
                    shutil.copyfileobj(src,out)
                    out.flush()
                    os.fsync(out.fileno())
        if scan(stage)!=files or scan(s)!=before: raise ValueError(tr('Falló la verificación.'))
        if require_closed: require_closed()
        marker=write_restore_marker(s,old)
        try:
            s.rename(old)
            fsync_directory(s.parent)
            stage.rename(s)
            fsync_directory(s.parent)
        except Exception:
            recover_interrupted_restore(s)
            raise
        g.update(base=files,id=p.name)
        if manual:
            g['manual_restore']=True
        else:
            g.pop('manual_restore',None)
        marker.unlink()
        return old
    finally:
        if stage.exists(): shutil.rmtree(stage)

def begin_trial(g):
    if g.get('trial'): raise ValueError(tr('Ya hay una prueba activa.'))
    folder=paths(g)[1]/'Pruebas'
    folder.mkdir(exist_ok=True)
    check(folder)
    copy={k:g[k] for k in ('save','locations','device') if k in g}
    copy['cloud']=str(folder)
    backup(copy)
    g['trial']=copy['id']

def rollback(g,require_closed=None):
    folder=paths(g)[1]/'Pruebas'
    check(folder)
    p=next((p for p in folder.glob('PG-*.zip') if p.name==g['trial']),None)
    if not p: raise ValueError(tr('Falta la copia de prueba.'))
    old=restore(g.copy(),p,require_closed=require_closed)
    del g['trial']
    return old

def prepare_to_play(g,connection,sync,confirm_offline,require_closed=None):
    """Return local/online mode, or None if the user declines offline play."""
    s,_=paths(g)
    if not g.get('auto') or g.get('trial') or g.get('manual_restore'):
        return 'normal'
    available=True
    if 'account' in g and connection is None:
        available=False
    elif 'account' in g:
        from requests.exceptions import ConnectionError,Timeout
        try: sync()
        except (ConnectionError,Timeout): available=False
    else:
        sync()
    if available:
        p=candidate(g)
        if p:restore(g,p,require_closed=require_closed,clean=True)
        return 'normal'
    if not local_files(g):
        raise ValueError(tr('No hay una partida local y Google Drive no está disponible.'))
    return 'offline' if confirm_offline() else None

def monitor_supported():
    return sys.platform=='win32'

def main():
    import tkinter as tk
    from tkinter import ttk,filedialog as fd,messagebox as msg,simpledialog
    root=tk.Tk()
    root.title('SavePhoenix  •  Beta 06')
    cfg=Path.home()/'.partidas-pg.json'
    if os.name=='nt':
        import msvcrt
        lock=cfg.with_suffix('.lock').open('a+b')
        lock.seek(0)
        try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            msg.showwarning('SavePhoenix',tr('Ya hay una ventana de SavePhoenix abierta.'))
            return
    games=json.loads(cfg.read_text(encoding='utf-8')) if cfg.exists() else {}
    frame=ttk.Frame(root,padding=14)
    frame.pack(fill='both',expand=True)
    fixed=[]
    def label(t,size=11):
        w=ttk.Label(frame,text=tr(t),font=('Segoe UI',size),wraplength=560)
        if t: fixed.append((w,t))
        w.pack(anchor='w',pady=3)
        return w
    language=ttk.Combobox(frame,state='readonly',values=list(idiomas.names.values()),width=19)
    language.current(list(idiomas.names).index(idiomas.current))
    language.pack(anchor='e')
    label('Mis partidas',18)
    pick=ttk.Combobox(frame,state='readonly',width=55,values=list(games))
    pick.pack(fill='x')
    details=label('')
    auto=tk.BooleanVar()
    on_exit=tk.BooleanVar(value=True)
    observe=tk.BooleanVar()
    rows=[]
    active=False
    supported=monitor_supported()
    watcher=None
    monitor_states={}
    retry_backup={}
    retry_upload={}
    monitor_timer=None
    upload_job=None
    upload_outcomes=queue.SimpleQueue()
    last_monitor_note=None
    if supported:
        import vigilancia
        watcher=vigilancia.Watcher(quiet_seconds=7)
    def game():
        if pick.get() not in games: raise ValueError(tr('Agregá un juego primero.'))
        return games[pick.get()]
    def refresh(*args):
        if pick.get():
            g=game()
            auto.set(g.get('auto',False))
            trial_button.config(text=tr('Terminar prueba · volver o conservar') if g.get('trial') else tr('Crear respaldo e iniciar modo de prueba'))
            details.config(text=tr('Local   {save}\nCopias   {cloud}').format(**g)+(('\n'+tr('Restauración manual activa: al jugar se conserva tu elección.')) if g.get('manual_restore') else ''))
            on_exit.set(g.get('on_exit',True))
            observe.set(g.get('observe',False))
            show_monitor()
            launch.config(text=tr('Jugar en modo de prueba') if g.get('trial') else (tr('Jugar y respaldar al salir') if on_exit.get() else tr('Jugar sin respaldo al salir')))
            versions.delete(0,'end')
            rows.clear()
            resolve_btn.config(state='disabled')
            copies=history(g)
            try:
                heads,_=graph(g)
                summary.config(text=tr('Elegí una rama para continuar') if len(heads)>1 else tr('Historial · hora local'))
            except Exception:
                heads=[]
                summary.config(text=tr('Historial incompleto o dañado · revisá las copias'))
            def date(p):
                try: return datetime.datetime.fromisoformat(info(p)['created']).timestamp()
                except Exception:
                    try: return datetime.datetime.strptime(p.name[3:18],'%Y%m%d-%H%M%S').replace(tzinfo=datetime.timezone.utc).timestamp()
                    except ValueError: return p.stat().st_mtime
            rows.extend(sorted(copies,key=date,reverse=True))
            for p in rows:
                stamp=datetime.datetime.fromtimestamp(date(p)).strftime('%d/%m/%Y   %H:%M:%S')
                tag=tr('   • Rama') if len(heads)>1 and p.name in heads else ''
                if p.name==g.get('id'): tag+=tr('   • Base local')
                versions.insert('end',f'{stamp}     {p.stat().st_size/1024:.1f} KB     {p.stem[-6:]}{tag}')
            if len(heads)>1 and not g.get('trial') and not active: resolve_btn.config(state='normal')
    def run(fn):
        try:
            try: fn()
            finally: persist(cfg,games)
        except Exception as e:
            status.config(text=tr('Operación interrumpida. Revisá el historial antes de jugar.'))
            msg.showerror('SavePhoenix',str(e))
        try: refresh()
        except Exception as e: status.config(text=str(e))
    connection=None
    account=label('Modo local')
    def login(interactive=True):
        nonlocal connection
        if upload_job is not None:
            raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
        import nube
        connection=nube.connect(interactive)
        if connection:account.config(text='Google Drive  ·  '+connection[1]['emailAddress'])
    def choose_executable(g):
        selected=fd.askopenfilename(title=tr('Ejecutable directo del juego'),filetypes=[(tr('Juego'),'*.exe')])
        if not selected:return False
        p=Path(selected)
        if not p.is_file() or p.suffix.casefold()!='.exe':
            raise ValueError(tr('Elegí el archivo .exe del juego, no el lanzador de la tienda.'))
        g['exe']=str(p.resolve())
        g.pop('pending_backup',None)
        return True
    def configure_exe():
        g=game()
        if choose_executable(g):
            status.config(text=tr('Ejecutable guardado. Activá la detección si querés abrir el juego desde fuera.'))
    def guard_closed(g):
        if not supported or not g.get('exe'): return
        exe=g['exe']
        try: seen=vigilancia.snapshot([exe]).get(exe)
        except OSError: seen=None
        if seen is not False:
            raise ValueError(tr('El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.'))
    def startup():
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run',0,winreg.KEY_SET_VALUE|winreg.KEY_QUERY_VALUE) as k:
            try:winreg.QueryValueEx(k,'PartidasPG')
            except FileNotFoundError:
                portable=os.environ.get('SAVEPHOENIX_PORTABLE_HOME')
                launcher=Path(portable)/'SavePhoenix.exe' if portable else None
                if launcher and launcher.is_file():
                    args=[str(launcher),'--minimized']
                elif getattr(sys,'frozen',False):
                    args=[sys.executable,'--minimized']
                else:
                    args=[str(Path(sys.executable).with_name('pythonw.exe')),str(Path(__file__).resolve()),'--minimized']
                cmd=subprocess.list2cmdline(args)
                winreg.SetValueEx(k,'PartidasPG',0,winreg.REG_SZ,cmd)
                status.config(text=tr('Inicio con Windows activado.'))
            else:
                winreg.DeleteValue(k,'PartidasPG')
                status.config(text=tr('Inicio con Windows desactivado.'))
    def trial():
        g=game()
        guard_closed(g)
        if not g.get('trial'):
            if msg.askokcancel(tr('Modo de prueba'),tr('Cerrá el juego y pausá otras nubes como Steam Cloud. SavePhoenix pausará su sincronización. ¿Respaldar la partida local actual?')):
                begin_trial(g)
                status.config(text=tr('Prueba activa. Jugá y luego elegí Terminar prueba.'))
            return
        answer=msg.askyesnocancel(tr('Terminar prueba'),tr('Con el juego cerrado, ¿volver al respaldo anterior?\nSí · Restaurar la carpeta completa y guardar aparte el progreso de prueba.\nNo · Conservar los cambios y crear un respaldo local.\nCancelar · Seguir en prueba.'))
        if answer is True:
            status.config(text=tr('Restaurada. Progreso de prueba en ')+str(rollback(g,require_closed=lambda:guard_closed(g))))
        elif answer is False:
            backup(g)
            del g['trial']
            status.config(text=tr('Cambios conservados. Sincronizá para subirlos a Drive.'))
    def sync():
        if game().get('trial'): raise ValueError(tr('Sincronización pausada durante la prueba.'))
        g=game()
        if 'account' in g:
            if upload_job is not None:
                raise ValueError(tr('Hay una transferencia en curso. Esperá un momento y volvé a intentar.'))
            paths(g)
            import nube
            nube.sync(connection,g)
            g.pop('pending_upload',None)
            status.config(text=tr('Copias sincronizadas con Google Drive.'))
        else:status.config(text=tr('Historial local actualizado.'))
    def add():
        name=simpledialog.askstring(tr('Perfil'),tr('Nombre del juego'))
        if not name:return
        if name in games:raise ValueError(tr('Ese nombre ya existe.'))
        s=fd.askdirectory(title=tr('Solo la carpeta de partidas del juego'))
        if not s:return
        if connection and msg.askyesno('Drive',tr('¿Vincular este juego directamente a Google Drive?')):
            uid=connection[1]['permissionId']
            key=digest(name.strip().casefold().encode())
            b=Path.home()/'.partidas-cache'/uid/key
            b.mkdir(parents=True,exist_ok=True)
            g=dict(save=s,cloud=str(b),account=uid,key=key)
        else:
            b=fd.askdirectory(title=tr('Carpeta sincronizada exclusiva de este juego'))
            if not b:return
            g=dict(save=s,cloud=b)
        name=name.strip()
        if not name: raise ValueError(tr('Escribí el nombre del juego.'))
        validate_profile(name,g,games)
        games[name]=g
        status.config(text=tr('Juego agregado. Ya podés hacer el primer respaldo.'))
        pick.config(values=list(games))
        pick.set(name)
    def save():
        if game().get('trial'):
            status.config(text=tr('Prueba activa. El respaldo inicial sigue protegido. Terminá la prueba para guardar los cambios.'))
            return
        g=game()
        backup(g)
        g.pop('pending_backup',None)
        if 'account' in g:g['pending_upload']=True
        persist(cfg,games)
        if 'account' in g:return sync()
        status.config(text=tr('Copia local verificada o sin cambios. '))
    def recover():
        if game().get("trial"): raise ValueError(tr("Terminá la prueba primero."))
        g=game()
        p=rows[versions.curselection()[0]] if versions.curselection() else None
        if not p:raise ValueError(tr('Seleccioná una versión.'))
        if msg.askyesno(tr('Restaurar'),tr('¿Juego cerrado? Se reemplazará toda la carpeta {folder} por {copy}. Se conservará la anterior.').format(folder=g['save'],copy=p.name)):
            status.config(text=tr('Carpeta anterior en ')+str(restore(g,p,manual=True,require_closed=lambda:guard_closed(g))))
    def choose():
        g=game()
        if not versions.curselection(): raise ValueError(tr('Seleccioná una fila marcada como Rama.'))
        p=rows[versions.curselection()[0]]
        if not msg.askyesno(tr('Resolver conflicto'),tr('¿Cerraste el juego y sincronizaste ambos equipos? Se reemplazará toda la carpeta {folder} con {copy}. La carpeta actual quedará aparte. Se conservarán las dos ramas y se creará una copia para continuar.').format(folder=g['save'],copy=p.name)): return
        original=graph(g)[0]
        if 'account' in g: sync()
        if graph(g)[0]!=original: raise ValueError(tr('Llegaron nuevas versiones. Volvé a elegir.'))
        old=resolve(g,p,require_closed=lambda:guard_closed(g))
        persist(cfg,games)
        if 'account' in g: sync()
        status.config(text=tr('Conflicto resuelto. Carpeta anterior en ')+str(old))
    def play():
        nonlocal active
        g=game()
        if not g.get('exe') or not Path(g['exe']).is_file():
            if not choose_executable(g):return
        guard_closed(g)
        mode=prepare_to_play(
            g,connection,sync,
            lambda:msg.askyesno(tr('Jugar sin sincronizar'),tr('Google Drive no está disponible. ¿Jugar con la copia local sin descargar otras versiones?')),
            require_closed=lambda:guard_closed(g))
        if mode is None:return
        persist(cfg,games)
        proc=subprocess.Popen([g['exe']],cwd=Path(g['exe']).parent)
        active=True
        if watcher and g.get('observe') and not g.get('trial'):
            # Popen has already confirmed a launch, even if this process is very short-lived.
            states={p['exe']:monitor_states.get(p['exe']) for p in games.values()
                    if p.get('exe') and p.get('observe') and not p.get('trial')}
            states[g['exe']]=True
            watcher.update(states)
        status.config(text=tr('Esperando el cierre del juego…'))
        for w in controls:w.config(state='disabled')
        def poll():
            nonlocal active
            if proc.poll() is None:root.after(2000,poll)
            else:
                active=False
                for w in controls:w.config(state='normal')
                pick.config(state='readonly')
                language.config(state='readonly')
                if watcher and g.get('observe') and not g.get('trial'):
                    # The external watcher waits for all matching instances and owns this backup.
                    run(lambda:None)
                elif g.get('on_exit',True) and mode=='offline':
                    def save_offline():
                        backup(g)
                        if 'account' in g:g['pending_upload']=True
                        status.config(text=tr('Respaldo local listo. Sincronizá cuando vuelva Google Drive.'))
                    run(save_offline)
                elif g.get('on_exit',True): run(save)
                else:
                    status.config(text=tr('Juego cerrado. Respaldo manual seleccionado.'))
                    run(lambda:None)
        root.after(3000,poll)
    controls=[pick,language]
    def line():
        bar=ttk.Frame(frame)
        bar.pack(fill='x')
        return bar
    def button(t,f,bar=frame):
        w=ttk.Button(bar,text=tr(t),command=lambda:run(f))
        w.pack(side='left' if bar!=frame else 'top',fill='x',expand=True,pady=3,padx=2)
        fixed.append((w,t))
        controls.append(w)
        return w
    bar=line()
    button('Vincular Google Drive',login,bar)
    button('Alternar inicio con Windows',startup,bar)
    button('Agregar juego',add,bar)
    bar=line()
    button('Respaldar ahora',save,bar)
    button('Sincronizar y actualizar historial',sync,bar)
    setup=line()
    button('Elegir ejecutable del juego',configure_exe,setup)
    button('Minimizar',root.iconify,setup)
    trial_button=button('Crear respaldo e iniciar modo de prueba',trial)
    def option(title,key,var):
        def update():
            g=game()
            if key=='observe' and var.get():
                if not supported:
                    raise ValueError(tr('La detección de juegos está disponible en Windows.'))
                if not g.get('exe') or not Path(g['exe']).is_file():
                    if not choose_executable(g):
                        var.set(False)
                        return
            g[key]=var.get()
            if key=='observe' and not var.get():
                g.pop('pending_backup',None)
            if key=='auto' and var.get():
                # Explicitly re-enabling automatic restore resumes syncing before playing.
                g.pop('manual_restore',None)
        cb=ttk.Checkbutton(frame,text=tr(title),variable=var,command=lambda:run(update))
        cb.pack(anchor='w',pady=3)
        fixed.append((cb,title))
        controls.append(cb)
    option('Respaldar al cerrar, incluso desde Steam u otro acceso','observe',observe)
    monitor_note=label('')
    option('Restaurar antes de jugar desde aquí si no hay conflicto','auto',auto)
    option('Respaldar al cerrar si inicio desde aquí sin detección','on_exit',on_exit)
    launch=button('Jugar y respaldar al salir',play)
    summary=label('Historial · hora local',13)
    bar=line()
    versions=tk.Listbox(bar,height=5,width=64,exportselection=False)
    scroll=ttk.Scrollbar(bar,orient='vertical',command=versions.yview)
    scroll.pack(side='right',fill='y')
    versions.config(yscrollcommand=scroll.set)
    versions.pack(fill='both',expand=True)
    bar=line()
    button('Restaurar versión seleccionada',recover,bar)
    resolve_btn=button('Continuar desde esta rama',choose,bar)
    resolve_btn.config(state='disabled')
    status=label('Elegí una carpeta exclusiva de copias para cada juego.')
    def switch(event):
        code=list(idiomas.names)[language.current()]
        try:
            idiomas.select(code)
        except OSError as e:
            language.current(list(idiomas.names).index(idiomas.current))
            msg.showerror('SavePhoenix',str(e))
            return
        for widget,key in fixed:
            if widget is account and connection: continue
            widget.config(text=tr(key))
        try: refresh()
        except Exception as e: status.config(text=str(e))
    language.bind('<<ComboboxSelected>>',switch)
    def show_monitor():
        nonlocal last_monitor_note
        g=games.get(pick.get(),{})
        exe=g.get('exe')
        notes=[]
        if exe:
            notes.append(tr('Ejecutable: {name}').format(name=Path(exe).name))
        if g.get('observe'):
            notes.append(tr('Dejá SavePhoenix abierto o minimizado para detectar el juego.'))
            if g.get('trial'):
                notes.append(tr('Detección pausada durante la prueba.'))
            elif not exe or not Path(exe).is_file():
                notes.append(tr('No encuentro el ejecutable. Elegilo de nuevo.'))
            elif monitor_states.get(exe) is True:
                notes.append(tr('Juego detectado. El respaldo se hará al cerrar.'))
            elif monitor_states.get(exe) is None:
                notes.append(tr('Aún no pude confirmar el estado del juego.'))
        if g.get('pending_upload'):
            notes.append(tr('Hay copias locales pendientes de subir a Drive.'))
        note='\n'.join(notes)
        if note!=last_monitor_note:
            monitor_note.config(text=note)
            last_monitor_note=note
    def upload_in_background(name,g):
        nonlocal upload_job
        profile=g.copy()
        session=connection
        upload_job=name
        def upload():
            try:
                nube.sync(session,profile)
            except Exception:
                upload_outcomes.put((name,profile.get('id'),False))
            else:
                upload_outcomes.put((name,profile.get('id'),True))
        threading.Thread(target=upload,daemon=True,name='SavePhoenix-Drive').start()
    def monitor_frame_tick():
        nonlocal upload_job
        try: finished,version,uploaded=upload_outcomes.get_nowait()
        except queue.Empty:pass
        else:
            upload_job=None
            finished_profile=games.get(finished)
            if uploaded:
                # A newer local save might have arrived while the upload was in progress.
                if finished_profile and finished_profile.get('id')==version:
                    finished_profile.pop('pending_upload',None)
                    persist(cfg,games)
                status.config(text=tr('Respaldo subido a Google Drive: {name}').format(name=finished))
            else:
                status.config(text=tr('Respaldo local listo. La subida a Drive sigue pendiente.'))
        snapshot_games=[(name,g) for name,g in games.items()
                        if g.get('observe') and g.get('exe') and not g.get('trial')]
        exes={g['exe'] for _,g in snapshot_games if Path(g['exe']).is_file()}
        try: states=vigilancia.snapshot(exes) if exes else {}
        except OSError: states={exe:None for exe in exes}
        monitor_states.clear()
        monitor_states.update(states)
        closed=set(watcher.update(states))
        busy_playing=active or any(state is True for state in states.values())
        now=time.monotonic()
        for name,g in snapshot_games:
            exe=g['exe']
            if exe in closed:
                g['pending_backup']=True
                retry_backup.pop(name,None)
                persist(cfg,games)
            if busy_playing:
                # While any watched game is open, poll only. Defer disk and network work until idle.
                continue
            if g.get('pending_backup') and states.get(exe) is False and now>=retry_backup.get(name,0):
                try:
                    guard_closed(g)
                    backup(g)
                    g.pop('pending_backup',None)
                    if 'account' in g:g['pending_upload']=True
                    persist(cfg,games)
                    status.config(text=tr('Respaldo automático listo: {name}').format(name=name))
                    if pick.get()==name:refresh()
                except (OSError,ValueError,RuntimeError,zipfile.BadZipFile):
                    retry_backup[name]=now+30
                    status.config(text=tr('Respaldo pendiente para {name}. Se reintentará al cerrar el juego.').format(name=name))
            if (upload_job is None and g.get('pending_upload') and not g.get('pending_backup')
                and states.get(exe) is False and connection and now>=retry_upload.get(name,0)):
                retry_upload[name]=now+60
                upload_in_background(name,g)
        show_monitor()
    def watch_tick():
        nonlocal monitor_timer
        try: monitor_frame_tick()
        finally: monitor_timer=root.after(3500,watch_tick)
    def close():
        if active and not msg.askyesno(tr('Juego abierto'),tr('Si salís ahora no se hará el respaldo al cierre. ¿Salir igualmente?')): return
        if watcher and any(g.get('observe') for g in games.values()):
            answer=msg.askyesnocancel(tr('Detección en segundo plano'),tr('¿Minimizar para seguir detectando juegos?\nSí · Minimizar. No · Salir y detener la detección.'))
            if answer is None:return
            if answer:
                root.iconify()
                return
        if monitor_timer is not None:root.after_cancel(monitor_timer)
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    pick.bind('<<ComboboxSelected>>',lambda e:run(lambda:status.config(text=tr('Perfil seleccionado.'))))
    if games:pick.current(0);run(lambda:None)
    import nube
    if nube.credentials_path().is_file():root.after(300,lambda:run(lambda:login(False)))
    if watcher:monitor_timer=root.after(500,watch_tick)
    if '--minimized' in sys.argv[1:]:root.after(150,root.iconify)
    root.mainloop()
if __name__=='__main__':main()
