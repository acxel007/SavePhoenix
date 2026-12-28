"""Run on a real Tk display at both 1024x576 and 1280x800."""
from contextlib import contextmanager
import gc
import sqlite3
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import idiomas
import Partidas
from perfil_db import ProfileDB


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def wait_backup(root):
    deadline=time.perf_counter()+5
    add=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==idiomas.tr('Agregar'))
    while add.instate(['disabled']):
        if time.perf_counter()>deadline:raise AssertionError('backup timed out')
        root.update()
        time.sleep(.005)


def wait_history(root):
    root.update()
    deadline=time.monotonic()+4
    while any(getattr(w,'loading',False) for w in descendants(root) if isinstance(w,tk.Listbox)):
        if time.monotonic()>deadline:raise AssertionError('inventory timed out')
        time.sleep(.005)
        root.update()


class MainWindow(unittest.TestCase):
    @contextmanager
    def monitor_window(self,pending=True,setup=None):
        import diagnostico
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        ticks=[]
        after=root.after
        def schedule(ms,fn,*args):
            if getattr(fn,'__name__','')=='watch_tick':
                ticks.append(fn)
                return
            return after(ms,fn,*args)

        with (tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp,HOME=tmp),
              patch.object(Path,'home',return_value=Path(tmp)),patch.object(idiomas,'current','es'),
              patch.object(idiomas,'settings',Path(tmp)/'language'),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(root,'after',side_effect=schedule),
              patch('nube.credentials_path',return_value=Path(tmp)/'absent'),
              patch.object(Partidas,'monitor_supported',return_value=True),
              patch('vigilancia.snapshot') as snapshot,patch.dict(diagnostico._counts,clear=True),
              patch.object(Partidas,'backup_on_close',wraps=Partidas.backup_on_close) as backup):
            save,cache,exe=(Path(tmp)/n for n in ('save','history','private.exe'))
            save.mkdir()
            cache.mkdir()
            exe.touch()
            (save/'level').write_text('1')
            key=str(exe)
            ProfileDB().save_games({'PrivateGame':dict(save=str(save),cloud=str(cache),exe=key,
                mode='manual',observe=True,**({'pending_backup':True} if pending else {}))})
            if setup:setup(Path(tmp),ProfileDB())
            snapshot.return_value={key:False}
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            root.update_idletasks()
            def labels():
                return [w.cget('text') for w in descendants(root) if isinstance(w,ttk.Label)]
            def report():
                return diagnostico.report_text('Test')
            def tick(wait=True):
                ticks.pop()()
                if wait:wait_backup(root)
                root.update_idletasks()
            with patch.object(Partidas,'time') as clock:
                clock.monotonic.return_value=time.monotonic()+10
                yield snapshot,backup,clock,tick,report,labels,key,cache,tmp

    def test_worker_responsive_exclusive_and_close(self):
        import threading
        for auto in (False,True):
            with self.subTest(auto=auto),self.monitor_window() as window:
                _,backup,_,tick,_,labels,key,cache,tmp=window
                root=tk.Tk()
                btn=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Respaldar ahora')
                release=threading.Event()
                threads=[]
                original=Partidas.hash_file
                def slow(p):
                    threads.append(threading.get_ident())
                    if not release.wait(3):raise TimeoutError()
                    return original(p)
                with patch.object(Partidas,'hash_file',slow),patch('tkinter.messagebox.showinfo') as info:
                    root.after(50,release.set)
                    if auto:tick(False)
                    else:btn.invoke()
                    self.assertTrue(btn.instate(['disabled']))
                    btn.invoke()
                    tick(False)
                    root.tk.call(root.protocol('WM_DELETE_WINDOW'))
                    info.assert_called_once()
                    wait_backup(root)
                self.assertTrue(release.is_set())
                self.assertTrue(threads)
                self.assertNotIn(threading.get_ident(),threads)
                self.assertEqual(backup.call_count,int(auto))
                self.assertEqual([p.name for p in cache.iterdir()],[ProfileDB().load_games()['PrivateGame']['id']])

    def test_worker_rechecks_before_publication(self):
        for change in ('profile','account','route','reopened'):
            with self.subTest(change=change),self.monitor_window() as window:
                snapshot,_,_,tick,_,labels,key,cache,tmp=window
                db=ProfileDB()
                def intervene(fd):
                    if change=='profile':
                        profiles=db.load_games()
                        profiles['PrivateGame']['save']=str(Path(tmp)/'new')
                        db.save_games(profiles)
                    elif change=='account':db.remember_account('other')
                    elif change=='route':
                        save=Path(tmp)/'save'
                        save.rename(save.with_name('original'))
                        save.mkdir()
                        (save/'level').write_text('1')
                    else:snapshot.return_value={key:True}
                with patch('Partidas.os.fsync',side_effect=intervene) as event:
                    tick()
                event.assert_called_once()
                self.assertFalse(list(cache.iterdir()))
                stored=db.load_games()['PrivateGame']
                self.assertTrue(stored['pending_backup'])
                if change=='profile':self.assertEqual(stored['save'],str(Path(tmp)/'new'))
                if change=='account':self.assertEqual(db.last_account(),'other')
                self.assertNotIn('Respaldo automático listo: PrivateGame',labels())

    def test_worker_commit_race(self):
        with self.monitor_window() as window:
            _,_,_,tick,_,labels,key,cache,tmp=window
            db=ProfileDB()
            original=ProfileDB.save_games
            changed=db.load_games()
            changed['PrivateGame']['observe']=False
            def race(instance,games,**kw):
                # The public editor now rejects this race. Inject the same
                # competing write directly so the worker CAS still gets tested.
                import json
                with db._connect() as conn:
                    conn.execute('UPDATE games SET profile=? WHERE name=?',
                                 (json.dumps(changed['PrivateGame']),'PrivateGame'))
                original(instance,games,**kw)
            with patch.object(ProfileDB,'save_games',race):tick()
            self.assertEqual(db.load_games(),changed)
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
            self.assertNotIn('Respaldo automático listo: PrivateGame',labels())

    def test_observation_logout_other_game(self):
        from unittest.mock import MagicMock
        def setup(home,db):
            db.remember_account('A')
            for account in ('A','B'):
                db.profile_name(account,'Demo')
                db.save_root(account,'root'+account,'Demo')
            profiles=db.load_games()
            for folder in ('saveB','historyB'):(home/folder).mkdir()
            (home/'saveB'/'level').write_text('B')
            (home/'other.exe').touch()
            profiles['Other']=dict(save=str(home/'saveB'),cloud=str(home/'historyB'),
                exe=str(home/'other.exe'),mode='manual',observe=True,pending_backup=True,account='B')
            db.save_games(profiles)
        with self.monitor_window(pending=False,setup=setup) as window:
            snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
            root=tk.Tk()
            wait_history(root)
            db=ProfileDB()
            buttons={w['text']:w for w in descendants(root) if isinstance(w,ttk.Button)}
            def login(owner):
                with patch('nube.credentials_path',return_value=Path(key)),patch('nube.connect',return_value=(MagicMock(),{'permissionId':owner})),patch('drive_folders.verify_root') as verified:
                    buttons['Conectar con Google'].invoke()
                    deadline=time.perf_counter()+3
                    while not verified.called:
                        root.update()
                        self.assertLess(time.perf_counter(),deadline)
                    time.sleep(.14)
                    root.update()
                self.assertEqual(db.last_account(),owner)
            def states(opened):
                snapshot.return_value={key:opened,str(Path(tmp)/'other.exe'):False}
            states(True)
            blocker=sqlite3.connect(db.path)
            try:
                blocker.execute('BEGIN EXCLUSIVE')
                tick()
            finally:blocker.close()
            states(False)
            with patch('nube.forget_account'),patch('tkinter.messagebox.askyesno',return_value=True):
                buttons['Cerrar sesión'].invoke()
                self.assertIsNone(db.last_account())
                login('B')
                with patch('vigilancia.time') as sampled:
                    sampled.monotonic.return_value=1
                    tick()
                    sampled.monotonic.return_value=10
                    tick()
                self.assertEqual(len(list((Path(tmp)/'historyB').glob('PG-*.zip'))),1)
                self.assertFalse(list(cache.iterdir()))
                self.assertTrue(any('PrivateGame · Respaldo en pausa' in x for x in labels()))
                # A's conflict must not suppress the upload or its completion for B.
                with patch('intercambio.exchange',return_value=None) as exchange:
                    deadline=time.perf_counter()+2
                    while db.load_games()['Other'].get('pending_upload'):
                        self.assertLess(time.perf_counter(),deadline)
                        tick()
                        time.sleep(.01)
                    exchange.assert_called_once()
                    self.assertEqual(exchange.call_args.args[0]['account'],'B')
                prior=db.load_games()['Other']
                self.assertEqual(prior['synced_id'],prior['id'])
                buttons['Cerrar sesión'].invoke()
                login('A')
                with patch('tkinter.messagebox.askyesno',return_value=False) as decline:
                    buttons['Configurar juego'].invoke()
                    self.assertEqual(decline.call_args.kwargs['default'],'no')
                tick()
                self.assertFalse(list(cache.iterdir()))
                buttons['Configurar juego'].invoke()
                tick()
                tick()
                self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
                self.assertEqual(db.load_games()['Other'],prior)

    def test_orphan_settings(self):
        from perfil_db import Observation
        def setup(home,db):
            previous={'game_key':'gone','save':'removed'}
            request=Observation.capture(db.device,'Removed',previous,None)
            db.mark_observed('Removed',request,previous,None)
        with self.monitor_window(pending=False,setup=setup):
            root=tk.Tk()
            wait_history(root)
            db=ProfileDB()
            before=db.load_games()
            def click(text):
                next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==text).invoke()
            def act():
                try:click('Aviso sin juego: Removed')
                finally:
                    if root.grab_current():root.grab_current().destroy()
            for answer in (False,True):
                with patch('tkinter.messagebox.askyesno',return_value=answer) as ask:
                    root.after(80,act)
                    click('Configuración')
                    self.assertEqual(ask.call_args.kwargs['default'],'no')
                self.assertEqual('Removed' in db.observations(),not answer)
                self.assertEqual(db.load_games(),before)

    def test_parallel_editor(self):
        from perfil_db import Observation
        with self.monitor_window(pending=False) as window:
            snapshot,_,_,tick,_,labels,key,cache,tmp=window
            root=tk.Tk()
            wait_history(root)
            other=ProfileDB()
            profiles=other.load_games()
            profiles['Unrelated']={'save':'new'}
            other.save_games(profiles)
            old=profiles['PrivateGame']
            folder=Path(tmp)/'different'
            folder.mkdir()
            seen=[]
            def editor(parent,name,profile,session,accept,*args):
                seen.append(profile['save'])
                task=Observation.capture(other.device,name,old,None)
                other.mark_observed(name,task,old,None)
                try:accept(name,dict(profile,save=str(folder)))
                except ValueError:pass
            with patch('arcade.editor',side_effect=editor),patch('tkinter.messagebox.showerror'):
                next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Configurar juego').invoke()
            self.assertEqual(seen,[old['save']])
            self.assertNotIn('Configuración guardada.',labels())
            with patch('tkinter.messagebox.showinfo') as info:
                next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Ver rutas').invoke()
                self.assertIn(old['save'],info.call_args.args[1])
            self.assertEqual(other.load_games(),dict(profiles,PrivateGame=dict(old,pending_backup=True)))

    def test_edit_during_observation_lock(self):
        with self.monitor_window(pending=False) as window:
            snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
            root=tk.Tk()
            wait_history(root)
            db=ProfileDB()
            blocker=sqlite3.connect(db.path)
            snapshot.return_value={key:True}
            try:
                blocker.execute('BEGIN EXCLUSIVE')
                tick()
                snapshot.return_value={key:False}
                tick()
            finally:blocker.close()
            snapshot.return_value={key:False}
            new=Path(tmp)/'replacement'
            new.mkdir()
            def editor(parent,name,profile,session,accept,*args):
                accept(name,dict(profile,save=str(new)))
            with patch('arcade.editor',side_effect=editor),patch('tkinter.messagebox.askyesno',return_value=False),patch('tkinter.messagebox.showerror'):
                next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Configurar juego').invoke()
            self.assertEqual(db.load_games()['PrivateGame']['save'],str(Path(tmp)/'save'))
            tick()
            self.assertTrue(db.load_games()['PrivateGame']['pending_backup'])
            self.assertFalse(list(new.iterdir()))

    def test_exit_cannot_silently_drop_locked_observation(self):
        with self.monitor_window(pending=False) as window:
            snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
            root=tk.Tk()
            wait_history(root)
            db=ProfileDB()
            blocker=sqlite3.connect(db.path)
            try:
                blocker.execute('BEGIN EXCLUSIVE')
                snapshot.return_value={key:True}
                tick()
                with patch('tkinter.messagebox.askyesno',return_value=False) as decline:
                    root.tk.call(root.protocol('WM_DELETE_WINDOW'))
                    self.assertEqual(decline.call_args.kwargs['default'],'no')
                    self.assertTrue(root.winfo_exists())
            finally:blocker.close()
            with patch('tkinter.messagebox.askyesnocancel',return_value=False),patch.object(root,'destroy') as exit_app:
                root.tk.call(root.protocol('WM_DELETE_WINDOW'))
                exit_app.assert_called_once()
            reopened=ProfileDB()
            self.assertTrue(reopened.load_games()['PrivateGame']['pending_backup'])
            self.assertIn('PrivateGame',reopened.observations())
            backup.assert_not_called()

    def test_many_observations_heartbeat(self):
        def setup(home,db):
            profiles=db.load_games()
            for n in range(12):
                profiles[str(n)]=dict(profiles['PrivateGame'],save=str(home/str(n)))
            db.save_games(profiles)
        with self.monitor_window(pending=False,setup=setup) as window:
            snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
            root=tk.Tk()
            wait_history(root)
            db=ProfileDB()
            snapshot.return_value={key:True}
            blocker=sqlite3.connect(db.path)
            try:
                blocker.execute('BEGIN EXCLUSIVE')
                pulse=[]
                start=time.perf_counter()
                root.after(50,lambda:pulse.append(time.perf_counter()-start))
                tick()
                while not pulse:root.update()
                print('13 observations ms',round(pulse[0]*1000),flush=True)
                self.assertLess(pulse[0],.75)
            finally:blocker.close()
            tick()
            self.assertEqual(len(db.observations()),13)
            backup.assert_not_called()

    def test_first_observation_locked(self):
        for closes in (False,True):
            with self.subTest(closes=closes),self.monitor_window(pending=False) as window:
                snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
                root=tk.Tk()
                wait_history(root)
                db=ProfileDB()
                blocker=sqlite3.connect(db.path)
                try:
                    blocker.execute('BEGIN EXCLUSIVE')
                    snapshot.return_value={key:True}
                    start=time.perf_counter()
                    pulse=[]
                    root.after(50,lambda:pulse.append(time.perf_counter()-start))
                    tick()
                    while not pulse:root.update()
                    print('first observation ms',round(pulse[0]*1000),flush=True)
                    self.assertLess(pulse[0],.75)
                    if closes:
                        snapshot.return_value={key:False}
                        with patch('vigilancia.time') as timer:
                            timer.monotonic.return_value=1
                            tick()
                            timer.monotonic.return_value=10
                            tick()
                    backup.assert_not_called()
                finally:blocker.close()
                tick()
                if not closes:
                    self.assertTrue(ProfileDB().load_games()['PrivateGame']['pending_backup'])
                    snapshot.return_value={key:False}
                    with patch('vigilancia.time') as timer:
                        timer.monotonic.return_value=10
                        tick()
                        timer.monotonic.return_value=18
                        tick()
                clock.monotonic.return_value+=31
                tick()
                backup.assert_called_once()
                self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
                self.assertFalse(db.load_games()['PrivateGame'].get('pending_backup'))

    def test_observation_cas_and_normal_close(self):
        for changed in (False,True):
            with self.subTest(changed=changed),self.monitor_window(pending=False) as window:
                snapshot,backup,clock,tick,_,labels,key,cache,tmp=window
                root=tk.Tk()
                wait_history(root)
                db=ProfileDB()
                data=db.load_games()
                data['Other']={'save':'untouched'}
                if changed:data['PrivateGame']['save']=str(Path(tmp)/'other')
                db.save_games(data)
                blocker=sqlite3.connect(db.path)
                try:
                    blocker.execute('BEGIN EXCLUSIVE')
                    snapshot.return_value={key:True}
                    tick()
                finally:blocker.close()
                with patch('tkinter.messagebox.askyesno',return_value=False),patch('tkinter.messagebox.askyesnocancel',return_value=None):
                    root.tk.call(root.protocol('WM_DELETE_WINDOW'))
                actual=ProfileDB().load_games()
                if not changed:data['PrivateGame']['pending_backup']=True
                self.assertEqual(actual,data)
                backup.assert_not_called()

    def test_retry_inventory_under_lock(self):
        with self.monitor_window() as window:
            root=tk.Tk()
            wait_history(root)
            versions=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and hasattr(w,'loading'))
            buttons={w['text']:w for w in descendants(root) if isinstance(w,ttk.Button)}
            retry=buttons['Reintentar lectura']
            blocker=sqlite3.connect(ProfileDB().path)
            try:
                blocker.execute('BEGIN EXCLUSIVE')
                with patch('tkinter.messagebox.showerror'):
                    buttons['Respaldar ahora'].invoke()
                    for _ in range(2):
                        self.assertTrue(retry.winfo_manager())
                        retry.invoke()
                        root.update()
                        self.assertFalse(versions.loading)
                        self.assertTrue(retry.winfo_manager())
                        self.assertTrue(buttons['Restaurar versión seleccionada'].instate(['disabled']))
            finally:blocker.close()
            retry.invoke()
            wait_history(root)
            self.assertFalse(retry.winfo_manager())
            buttons['Respaldar ahora'].invoke()
            wait_backup(root)
            wait_history(root)
            self.assertEqual(versions.size(),1)

    def test_exclusive_at_stable_close(self):
        with self.monitor_window() as (snapshot,backup,clock,tick,_,labels,key,cache,tmp):
            root=tk.Tk()
            db=ProfileDB()
            with patch('vigilancia.time') as sampled:
                sampled.monotonic.return_value=1
                snapshot.return_value={key:True}
                tick()
                sampled.monotonic.return_value=2
                snapshot.return_value={key:False}
                tick()
                wait_history(root)
                blocker=sqlite3.connect(db.path)
                try:
                    blocker.execute('BEGIN EXCLUSIVE')
                    sampled.monotonic.return_value=10
                    start=time.perf_counter()
                    elapsed=[]
                    root.after(50,lambda:elapsed.append(time.perf_counter()-start))
                    tick()
                    while not elapsed:root.update()
                    print('stable close 50ms timer',round(elapsed[0]*1000),'ms',flush=True)
                    self.assertLess(elapsed[0],.75)
                    self.assertFalse(list(cache.iterdir()))
                finally:blocker.close()
            clock.monotonic.return_value+=31
            tick()
            backup.assert_called_once()
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)

    def test_monitor_skips_pending_restore(self):
        with self.monitor_window() as (snapshot,backup,clock,tick,report,labels,key,cache,tmp):
            save=Path(tmp)/'save'
            old=save.with_name('save.previa-12345678')
            marker=Partidas.write_restore_marker(save,old)
            save.rename(old)
            with patch.object(ProfileDB,'save_games') as write,patch('intercambio.exchange') as sync:
                for state in (True,False,False):
                    snapshot.return_value={key:state}
                    clock.monotonic.return_value+=15
                    tick()
                write.assert_not_called()
                sync.assert_not_called()
            backup.assert_not_called()
            self.assertTrue(marker.is_file())
            self.assertFalse(save.exists())
            self.assertFalse(list(cache.iterdir()))

    def test_marker_before_automatic_persistence(self):
        with self.monitor_window() as (_,backup,clock,tick,report,labels,key,cache,tmp):
            def interrupted(g,guard):
                Partidas.backup(g,guard=guard)
                Partidas.restore_marker(Path(g['save'])).write_text('{}')
            backup.side_effect=interrupted
            with patch.object(ProfileDB,'save_games') as write:
                tick()
                clock.monotonic.return_value+=31
                tick()
                write.assert_not_called()
            backup.assert_called_once()
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
            self.assertTrue(ProfileDB().load_games()['PrivateGame']['pending_backup'])
            self.assertNotIn('Respaldo automático listo: PrivateGame',labels())

    def test_monitor_persistence_retry(self):
        for error in (OSError,sqlite3.OperationalError):
            with self.subTest(error=error), self.monitor_window() as window:
                _,backup,clock,tick,report,labels,key,cache,tmp=window
                with patch.object(ProfileDB,'save_games',side_effect=error(key)) as persist:
                    tick()
                    profile=backup.call_args.args[0]
                    version,base=profile['id'],profile['base'].copy()
                    archive=cache/version
                    original=archive.read_bytes()
                    self.assertNotIn('Respaldo automático listo: PrivateGame',labels())
                    tick()
                    persist.assert_called_once()
                    self.assertTrue(ProfileDB().load_games()['PrivateGame']['pending_backup'])
                clock.monotonic.return_value+=31
                tick()
                stored=ProfileDB().load_games()['PrivateGame']
                self.assertFalse(stored.get('pending_backup'))
                self.assertEqual((stored['id'],stored['base']),(version,base))
                self.assertEqual(list(cache.glob('PG-*.zip')),[archive])
                self.assertEqual(archive.read_bytes(),original)
                self.assertIn('Respaldo automático listo: PrivateGame',labels())
                self.assertIn('error_respaldo_automatico: 1',report())
                self.assertNotIn(tmp,report())
                self.assertNotIn('PrivateGame',report())

    def test_monitor_diagnostic_episodes(self):
        import errno
        with self.monitor_window() as window:
            snapshot,backup,clock,tick,report,labels,key,cache,tmp=window
            snapshot.side_effect=RuntimeError('PrivateGame '+key)
            tick()
            tick()
            backup.assert_not_called()
            self.assertIn('Error del monitor. Se reintentará.',labels())
            self.assertIn('Aún no pude confirmar el estado del juego.',labels())
            self.assertIn('error_monitor: 1',report())
            snapshot.side_effect=None
            snapshot.return_value={key:None}
            tick()
            backup.assert_not_called()
            snapshot.return_value={key:False}
            backup.side_effect=OSError(errno.ENOSPC,'PrivateGame',key)
            tick()
            tick()
            self.assertEqual(backup.call_count,1)
            self.assertTrue(any(t.startswith('Respaldo pendiente para') for t in labels()))
            self.assertNotIn('Respaldo automático listo: PrivateGame',labels())
            clock.monotonic.return_value+=31
            tick()
            self.assertEqual(backup.call_count,2)
            self.assertIn('error_respaldo_automatico: 1',report())
            self.assertFalse(list(cache.glob('PG-*.zip')))
            backup.side_effect=None
            clock.monotonic.return_value+=31
            tick()
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
            snapshot.side_effect=RuntimeError(key)
            tick()
            self.assertIn('error_monitor: 2',report())
            snapshot.side_effect=None
            backup.side_effect=OSError(errno.ENOSPC,'PrivateGame',key)
            with patch('vigilancia.time') as timer:
                timer.monotonic.return_value=100
                snapshot.return_value={key:True}
                tick()
                snapshot.return_value={key:False}
                tick()
                timer.monotonic.return_value+=6
                snapshot.side_effect=RuntimeError(key)
                tick()
                snapshot.side_effect=None
                timer.monotonic.return_value+=2
                tick()
                self.assertEqual(backup.call_count,3)
                timer.monotonic.return_value+=8
                tick()
            self.assertIn('error_respaldo_automatico: 2',report())
            for private in ('PrivateGame',tmp,'private.exe','Traceback'):
                self.assertNotIn(private,report())
    def test_backup_footer_and_window_modes(self):
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        save,cache=home/'demo',home/'history'
        save.mkdir()
        cache.mkdir()
        (save/'level.txt').write_text('level 1')
        width,height=root.winfo_screenwidth(),root.winfo_screenheight()

        def settle():
            end=time.monotonic()+.18
            while time.monotonic()<end:
                root.update()
                time.sleep(.01)

        def visible(w):
            self.assertTrue(w.winfo_viewable(),str(w))
            x,y=w.winfo_rootx(),w.winfo_rooty()
            self.assertGreaterEqual(min(x,y),0)
            self.assertLessEqual(x+w.winfo_width(),width)
            self.assertLessEqual(y+w.winfo_height(),height)
            self.assertGreaterEqual(w.winfo_height(),w.winfo_reqheight())
            self.assertEqual(root.winfo_containing(x+w.winfo_width()//2,y+w.winfo_height()//2),w)

        with (patch.dict(os.environ,LOCALAPPDATA=tmp.name,HOME=tmp.name),
              patch.object(Path,'home',return_value=home),
              patch.object(idiomas,'current','es'),patch.object(idiomas,'settings',home/'language'),
              patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=home/'absent'),
              patch.object(Partidas,'monitor_supported',return_value=False),
              patch('tkinter.messagebox.askokcancel',return_value=True),
              patch('tkinter.messagebox.showerror') as error):
            ProfileDB().save_games({'Demo':dict(save=str(save),cloud=str(cache),mode='manual',on_exit=False)})
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            settle()
            controls={w.cget('text'):w for w in descendants(root) if isinstance(w,ttk.Button)}
            language=next(w for w in descendants(root) if isinstance(w,ttk.Combobox)
                          and tuple(w.cget('values'))==tuple(idiomas.names.values()))
            for index,code in enumerate(idiomas.names):
                language.current(index)
                language.event_generate('<<ComboboxSelected>>')
                settle()
                self.assertEqual(idiomas.current,code)
                controls['Respaldar ahora'].invoke()
                wait_backup(root)
                status=next(w for w in descendants(root) if isinstance(w,ttk.Label)
                            and w.cget('text')==idiomas.tr('Copia local verificada o sin cambios. '))
                for action in (None,'Pantalla completa · F11','Ventana media'):
                    if action:controls[action].invoke()
                    settle()
                    if action=='Pantalla completa · F11':
                        self.assertTrue(root.attributes('-fullscreen'))
                        self.assertEqual((root.winfo_width(),root.winfo_height()),(width,height))
                    else:
                        self.assertEqual(root.winfo_height(),min(690,height-88))
                        self.assertLessEqual(root.winfo_rooty()+root.winfo_height(),height)
                    for label in ('Agregar','Configuración','Respaldar ahora','Restaurar versión seleccionada'):
                        visible(controls[label])
                        self.assertGreaterEqual(controls[label].winfo_width(),controls[label].winfo_reqwidth())
                    history=next(w for w in descendants(root) if isinstance(w,tk.Listbox))
                    self.assertTrue(history.winfo_viewable())
                    self.assertGreaterEqual(history.winfo_height(),40)
                    visible(status)
                    book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
                    for tab,labels in [(2,('Importar partida existente','Restaurar importada',
                                            'Importar ZIP de SavePhoenix','Exportar respaldo')),
                                       (1,('Ver rutas','Copia externa al cerrar','Elegir ejecutable del juego',
                                            'Crear respaldo e iniciar modo de prueba','Jugar sin respaldo al salir'))]:
                        book.select(tab)
                        root.update()
                        for label in labels:
                            w=controls[label]
                            visible(w)
                            self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth(),(code,label))
                        for w in descendants(book.nametowidget(book.select())):
                            if isinstance(w,(ttk.Label,ttk.Checkbutton)) and w.winfo_manager():
                                visible(w)
                                self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth(),(code,w['text']))
                    book.select(0)
                    root.update()
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
            for code,label,closed in [('fr','Sauvegarder','jeu est fermé'),('de','Jetzt sichern','Spiel beendet'),('zh-CN','立即备份','游戏已退出'),('ja','今すぐバックアップ','ゲームは終了')]:
                language.current(list(idiomas.names).index(code))
                language.event_generate('<<ComboboxSelected>>')
                settle()
                self.assertEqual(idiomas.detect(),code)
                self.assertEqual(controls['Respaldar ahora']['text'],label)
                if code in ('zh-CN','ja'):
                    visible(controls['Restaurar versión seleccionada'])
                    self.assertGreaterEqual(history.winfo_height(),40)
                slot=save/'level.txt'
                slot.write_text('niveau 2')
                with patch('tkinter.messagebox.askyesno',side_effect=[False,True]) as confirm:
                    for expected in ('niveau 2','level 1'):
                        history.selection_set(0)
                        history.event_generate('<<ListboxSelect>>')
                        controls['Restaurar versión seleccionada'].invoke()
                        self.assertEqual(slot.read_text(),expected)
                        self.assertEqual(confirm.call_args.kwargs['default'],'no')
                        self.assertIn(closed,confirm.call_args.args[1])
            error.assert_not_called()
