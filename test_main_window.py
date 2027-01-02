"""Run on a real Tk display at both 1024x576 and 1280x800."""
from contextlib import contextmanager, nullcontext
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


def wait_history(root):
    root.update()
    deadline=time.monotonic()+4
    while any(getattr(w,'loading',False) for w in descendants(root) if isinstance(w,tk.Listbox)):
        if time.monotonic()>deadline:raise AssertionError('inventory timed out')
        time.sleep(.005)
        root.update()


class MainWindow(unittest.TestCase):
    def test_visible_user_menu(self):
        with self.monitor_window(False,True) as data:
            root=self.editor_root
            def button(text):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w.winfo_viewable() and w['text']==text)
            user=button('Usuario actual')
            self.assertEqual(str(user['compound']),'left')
            for w in user.master.winfo_children():
                self.assertTrue(w.winfo_viewable())
                self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth())
            user.invoke()
            root.update_idletasks()
            self.assertLessEqual(button('Conectar con Google').winfo_rooty()+40,root.winfo_screenheight())
            with patch('tkinter.simpledialog.askstring',return_value='Luna'):
                button('Editar nombre').invoke()
            self.assertEqual(ProfileDB().profile_name(None),'Luna')
            self.assertIn('Luna',data[5]())

    @contextmanager
    def monitor_window(self,pending=True,pair=False,both=False,exact=False,history=False,interruption=None,empty=False,connected=None,library=False,home=None):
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

        with ((nullcontext(home) if home else tempfile.TemporaryDirectory()) as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp,HOME=tmp),
              patch.object(Path,'home',return_value=Path(tmp)),patch.object(idiomas,'current','es'),
              patch.object(idiomas,'settings',Path(tmp)/'language'),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(root,'after',side_effect=schedule),
              patch('nube.credentials_path',return_value=Path(tmp)/'absent'),
              patch.object(Partidas,'monitor_supported',return_value=True),
              patch('vigilancia.snapshot') as snapshot,patch.dict(diagnostico._counts,clear=True),
              patch.object(Partidas,'backup_on_close',wraps=Partidas.backup_on_close) as backup):
            save,cache,exe=(Path(tmp)/n for n in ('save','history','private.exe'))
            restart=save.exists()
            save.mkdir(exist_ok=True)
            cache.mkdir(exist_ok=True)
            if not restart:
                exe.touch()
                (save/'level').write_text('1')
            key=str(exe)
            games={'PrivateGame':dict(save=str(save),cloud=str(cache),exe=key,
                mode='manual',observe=True,pending_backup=pending)}
            if pair:
                self.editor_root=root
                games['PrivateGame']['device']='Initial'
                games['Second']=dict(save=str(Path(tmp)/'other'),cloud=str(Path(tmp)/'second-cache'),mode='manual')
                for path in ('other','second-cache'):(Path(tmp)/path).mkdir(exist_ok=True)
            if exact:games['PrivateGame']['game_key']='a'*64
            if both:
                second=Path(tmp)/'second.exe'
                second.touch()
                games['Second'].update(observe=True,exe=str(second))
            if history:
                if history=='multi':
                    extra=Path(tmp)/'extra'
                    games['PrivateGame']['locations']=[dict(path=str(save),kind='folder'),dict(path=str(extra),kind='file')]
                for level in ('old','current'):
                    (save/'level').write_text(level)
                    if history=='multi':extra.write_text(level)
                    Partidas.backup(games['PrivateGame'])
                (save/'level').write_text('later')
                if history=='multi':extra.write_text('later')
                if history=='conflict':
                    g=games['PrivateGame']
                    old=next(p.name for p in cache.glob('PG-*.zip') if p.name!=g['id'])
                    Partidas.backup(dict(g,id=old))
            if history=='legacy_usb':
                import json
                games['PrivateGame'].pop('device')
                (Path(tmp)/'.partidas-pg.json').write_text(json.dumps(games))
            elif not empty and not restart:ProfileDB().save_games(games)
            if interruption:
                from recovery_protocol import local_backup as b
                peer=ProfileDB()
                def cut(*args):
                    if interruption=='partial':args[1].write_bytes(b'not a backup')
                    raise OSError()
                fault=(b,'_write') if interruption in ('reserved','partial') else (b.archive,'_move')
                if interruption=='published':
                    fault=(b.archive,'_sync')
                    sync=b.archive._sync
                    def cut(folder):
                        if list(folder.glob('PG-*.zip')):raise OSError()
                        sync(folder)
                with patch.object(*fault,side_effect=cut),self.assertRaises(OSError):
                    b.backup(peer,'PrivateGame',expected=peer.restore_context('PrivateGame'),
                             observed=pending,guard=lambda:True)
                (save/'level').write_text('advanced')
            if history in ('restart','committed','interrupted','archived'):
                from recovery_protocol import registry, staging
                db=ProfileDB()
                registry.install_schema(db)
                staging.stage(db,staging.review(db,'PrivateGame',games['PrivateGame']['id']),
                              guard=lambda:True,confirm=lambda _:True)
                if history!='restart':
                    from recovery_protocol import continuation,prepared,retirement,archive
                    args=dict(guard=lambda:True,confirm=lambda _:True)
                    name='PrivateGame'
                    continuation.resume(db,name,prepared.plan(db,name),**args)
                    if history!='committed':
                        retirement.install_schema(db)
                        retirement.begin(db,name,retirement.plan(db,name),**args)
                        plan=archive.plan(db,name)
                        if history=='archived':archive.archive(db,name,plan,**args)
                        else:archive._move(*plan.objects[0][:2])
            snapshot.return_value={key:False}
            window=Partidas._window
            if connected and not restart:ProfileDB().remember_account(connected[1]['permissionId'])
            if library and not restart:ProfileDB().save_root('owner','root1','SavePhoenix')
            with patch.object(Partidas,'_window',side_effect=lambda *a:window(*a,connection=connected)), \
                    patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            root.update_idletasks()
            def labels():
                return [w.cget('text') for w in descendants(root) if isinstance(w,ttk.Label)]
            def report():
                return diagnostico.report_text('Test')
            def tick():
                ticks.pop()()
                root.update_idletasks()
            with patch.object(Partidas,'time') as clock:
                clock.monotonic.return_value=time.monotonic()+10
                yield snapshot,backup,clock,tick,report,labels,key,cache,tmp

    def restore_stage_case(self,case):
        from recovery_protocol import prepared, pending, staging
        with self.monitor_window(False,True,exact=True,history=case) as data:
            snapshot,_,_,tick,_,labels,key,cache,tmp=data
            root=self.editor_root
            wait_history(root)
            name='PrivateGame'
            peer=ProfileDB()
            rows=peer.load_games()
            rows['Second']['device']='peer'
            peer.save_games(rows)
            original={p:p.read_bytes() for p in cache.iterdir()}
            current=rows[name]['id']
            chosen=current if case=='current' else next(p.name for p in original if p.name!=current)
            listing=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==2)
            button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                        and w.cget('text')=='Restaurar versión seleccionada')
            def select(index):
                listing.selection_clear(0,'end')
                listing.selection_set(index)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
            select(0 if chosen==current else 1)
            save=Path(tmp)/'save'
            def answer(title,text,**opts):
                if case=='peer':
                    rows[name]['device']='changed'
                    peer_write(rows)
                if case=='selection':
                    listing.config(state='normal')
                    select(0)
                if case=='open':snapshot.return_value={key:True}
                if case=='active':(save/'level').write_text('advanced')
                if case=='owner':peer.remember_account('changed')
                if case=='replace':
                    replacement=cache/'replacement'
                    replacement.write_bytes(original[cache/chosen])
                    replacement.replace(cache/chosen)
                tick()
                return case!='cancel'
            peer_write=peer.save_games
            if case=='reserved':
                from recovery_protocol import local_backup
                with patch.object(local_backup,'_write',side_effect=OSError),self.assertRaises(OSError):
                    local_backup.backup(peer,name,expected=peer.restore_context(name),guard=lambda:True)
            if case=='prepared':
                staging.stage(peer,staging.review(peer,name,chosen),guard=lambda:True,confirm=lambda _:True)
            db_before=peer.path.read_bytes()
            review=staging.review
            def preview(db,n,v):
                return review(db,n,current if case=='wrong' else v)
            real=staging.stage
            def stage(*args,**kwargs):
                result=real(*args,**kwargs)
                if case=='ack':raise OSError('lost ack')
                return result
            with (patch('tkinter.messagebox.askyesno',side_effect=answer) as confirm,
                  patch('tkinter.messagebox.showerror') as error,patch.object(Partidas,'restore') as legacy,
                  patch.object(staging,'review',side_effect=preview),
                  patch.object(ProfileDB,'save_games') as write,patch.object(staging,'stage',side_effect=stage)):
                button.invoke()
                end=time.monotonic()+5
                while time.monotonic()<end:
                    root.update()
                    if not any('Verificando respaldos' in t for t in labels()):break
                    time.sleep(.01)
                if case in ('reserved','prepared','wrong'):
                    confirm.assert_not_called()
                    legacy.assert_not_called()
                    write.assert_not_called()
                    self.assertEqual(db_before,peer.path.read_bytes())
                    self.assertEqual((save/'level').read_text(),'later')
                    return
                if case=='cancel':self.assertEqual(db_before,peer.path.read_bytes())
                self.assertEqual(confirm.call_count,1,(labels(),error.call_args))
                self.assertEqual(confirm.call_args.kwargs['default'],'no')
                self.assertIn(str(save),confirm.call_args.args[1])
                self.assertIn(chosen,confirm.call_args.args[1])
                legacy.assert_not_called()
                write.assert_not_called()
            self.assertEqual(peer.load_games(),rows)
            self.assertEqual({p:p.read_bytes() for p in cache.iterdir()},original)
            self.assertEqual((save/'level').read_text(),'advanced' if case=='active' else 'later')
            index=pending.inspect(peer)
            self.assertFalse(index.blocked('Second'))
            success=case in ('old','current','multi')
            self.assertEqual(any('Restauración preparada' in t for t in labels()),success,labels())
            if success or case=='ack':
                plan=prepared.plan(peer,name)
                self.assertEqual(plan.version,chosen)
                self.assertEqual(plan.notice,'temporary')
                stages={slot[0]:slot[2] for slot in plan.slots}
                self.assertEqual((stages[save]/'level').read_text(),'current' if case=='current' else 'old')
                if case=='multi':
                    extra=Path(tmp)/'extra'
                    self.assertIn(str(extra),confirm.call_args.args[1])
                    self.assertEqual(extra.read_text(),'later')
                    self.assertEqual(stages[extra].read_text(),'old')
            else:self.assertFalse(index.blocked(name))

    def test_apply_prepared(self):
        from recovery_protocol import archive, classifier as c, continuation, pending
        for case in ('old','restart','cancel','changed','open','partial','ack','owner','peer','r2','v2'):
            with self.subTest(case=case),self.monitor_window(False,True,exact=True,history=case) as data:
                snapshot,_,_,tick,_,labels,key,cache,tmp=data
                root=self.editor_root
                wait_history(root)
                if case=='restart':
                    button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                                and w.cget('text')=='Aplicar versión preparada')
                    with patch('vigilancia.time') as clock:
                        for now,state in ((1,True),(2,False),(100,False)):
                            clock.monotonic.return_value=now
                            snapshot.return_value={key:state}
                            tick()
                            wait_history(root)
                            self.assertEqual(button.instate(['disabled']),state)
                db=ProfileDB()
                games=db.load_games()
                name='PrivateGame'
                games['Second']['device']='peer'
                db.save_games(games)
                live=Path(tmp)/'save'/'level'
                previous=c.paths(c.roots(games[name]))[1][0]/'level'
                copies={p:p.read_bytes() for p in cache.iterdir()}
                current=games[name]['id']
                version=current if case=='restart' else next(p.name for p in copies if p.name!=current)
                listing=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==2)
                listing.selection_set(0 if case=='restart' else 1)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                def click(label):
                    button=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==label)
                    button.invoke()
                    end=time.monotonic()+8
                    while time.monotonic()<end:
                        root.update()
                        if not any('Verificando respaldos' in t for t in labels()):break
                        time.sleep(.01)
                if case=='r2':
                    from recovery_protocol import local_backup as b
                    with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
                        b.backup(db,name,expected=db.restore_context(name),guard=lambda:True)
                    with sqlite3.connect(db.path) as conn:
                        intent=conn.execute('SELECT * FROM meta WHERE key GLOB ?',(b.PREFIX+'*',)).fetchone()
                        conn.execute('DELETE FROM meta WHERE key=?',(intent[0],))
                write=db.save_games
                def consent(title,text,**kw):
                    if case in ('r2','v2'):
                        with sqlite3.connect(db.path) as conn:
                            if case=='r2':conn.execute('INSERT INTO meta VALUES (?,?)',intent)
                            else:conn.execute("UPDATE recovery_v2 SET seal='bad'")
                    if case=='changed':live.write_text('changed')
                    if case=='open':snapshot.return_value={key:True}
                    if case=='owner':db.remember_account('other')
                    if case=='peer':
                        games[name]['device']='changed'
                        write(games)
                    return case!='cancel'
                move,resume=archive._move,continuation.resume
                def rename(src,dst):
                    if case=='partial' and dst==live.parent:raise OSError()
                    move(src,dst)
                def apply(*args,**kwargs):
                    value=resume(*args,**kwargs)
                    if case=='ack':raise OSError()
                    return value
                with (patch.object(ProfileDB,'save_games') as global_write,patch.object(Partidas,'restore') as legacy,
                      patch('tkinter.messagebox.askyesno',return_value=True) as confirm,
                      patch('tkinter.messagebox.showerror'),patch.object(archive,'_move',rename),
                      patch.object(continuation,'resume',apply)):
                    if case!='restart':click('Restaurar versión seleccionada')
                    confirm.reset_mock()
                    confirm.side_effect=consent
                    click('Aplicar versión preparada')
                    self.assertEqual(confirm.call_count,1,labels())
                    self.assertEqual(confirm.call_args.kwargs['default'],'no')
                    for item in (name,version,str(live.parent)):self.assertIn(item,confirm.call_args.args[1])
                    global_write.assert_not_called()
                    legacy.assert_not_called()
                success=case in ('old','restart')
                self.assertEqual(any('Versión aplicada' in t for t in labels()),success,labels())
                self.assertEqual(copies,{p:p.read_bytes() for p in cache.iterdir()})
                self.assertEqual(db.load_games()['Second'],games['Second'])
                self.assertTrue(pending.inspect(db).blocked(name))
                if success or case=='ack':
                    self.assertEqual(c.classify(db,name),c.COMMITTED)
                    self.assertEqual(db.load_games()[name]['id'],version)
                    self.assertEqual(live.read_text(),'current' if case=='restart' else 'old')
                    self.assertEqual(previous.read_text(),'later')
                    if case=='old':
                        wait_history(root)
                        with (patch('tkinter.messagebox.askyesno',return_value=True),
                              patch.object(ProfileDB,'save_games') as writes):
                            click('Finalizar restauración')
                            writes.assert_not_called()
                        self.assertTrue(any('Restauración finalizada' in t for t in labels()),labels())
                        self.assertFalse(pending.inspect(db).blocked(name))
                        def check_branch():
                            wait_history(root)
                            self.assertIn('Base activa · otras copias conservadas',labels())
                            items=listing.get(0,'end')
                            self.assertEqual(sum('Base activa' in t for t in items),1)
                            other=next(i for i,t in enumerate(items) if 'Conservada' in t)
                            listing.selection_clear(0,'end')
                            listing.selection_set(other)
                            listing.event_generate('<<ListboxSelect>>')
                            root.update()
                            self.assertEqual(listing.get(0,'end'),items)
                            self.assertFalse(any(w.winfo_manager() for w in descendants(root)
                                if isinstance(w,ttk.Button) and w.cget('text')=='Restaurar esta rama'))
                        parent=version
                        for progress in ('continued','later again'):
                            wait_history(root)
                            live.write_text(progress)
                            with patch.object(ProfileDB,'save_games') as writes:
                                click('Respaldar ahora')
                                writes.assert_not_called()
                            child=db.load_games()[name]['id']
                            self.assertEqual(Partidas.info(cache/child)['parent'],parent)
                            self.assertEqual(set(Partidas.graph(games[name])[0]),{current,child})
                            parent=child
                            check_branch()
                        for progress in ('auto one','auto two'):
                            live.write_text(progress)
                            with patch('vigilancia.time',data[2]),patch.object(ProfileDB,'save_games') as writes:
                                for state in (True,False,False,False):
                                    snapshot.return_value={key:state}
                                    data[2].monotonic.return_value+=10
                                    tick()
                                    end=time.monotonic()+5
                                    while time.monotonic()<end:
                                        root.update()
                                        if not any('Verificando respaldos' in t for t in labels()):break
                                        time.sleep(.01)
                                writes.assert_not_called()
                            row=db.load_games()[name]
                            self.assertIs(row['pending_backup'],False)
                            self.assertEqual(Partidas.info(cache/row['id'])['parent'],parent)
                            parent=row['id']
                            check_branch()
                        tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
                        tree.selection_set(tree.get_children()[1])
                        wait_history(root)
                        real=Partidas._branch_inventory
                        def changed(*args):
                            result=real(*args)
                            p=cache/current
                            st=p.stat()
                            os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns+1000000000))
                            return result
                        with patch.object(Partidas,'_branch_inventory',side_effect=changed) as drift:
                            tree.selection_set(tree.get_children()[0])
                            wait_history(root)
                            drift.assert_called_once()
                        self.assertIn('Historial incompleto o dañado · revisá las copias',labels())
                        for p,data in copies.items():self.assertEqual(p.read_bytes(),data)
                        self.assertEqual(db.load_games()['Second'],games['Second'])
                elif case=='partial':
                    self.assertFalse(live.exists())
                    self.assertEqual(previous.read_text(),'later')
                else:
                    self.assertEqual(live.read_text(),'changed' if case=='changed' else 'later')
                    self.assertEqual(db.load_games()[name],games[name])

    def test_unresolved_branches(self):
        with self.monitor_window(False,True,exact=True,history='conflict') as data:
            wait_history(self.editor_root)
            self.assertIn('Conflicto · elegí una rama',data[5]())

    def test_finish_restore(self):
        from recovery_protocol import archive,closure,classifier as c,pending
        for case in ('normal','interrupted','archived','cancel','owner','open','previous','v2','r2','stop','ack'):
            history=case if case in ('interrupted','archived') else 'committed'
            with self.subTest(case=case),self.monitor_window(False,True,exact=True,history=history) as data:
                snapshot,_,_,_,_,labels,key,cache,tmp=data
                root=self.editor_root
                wait_history(root)
                db=ProfileDB()
                games=db.load_games()
                games['Second']['device']='peer'
                db.save_games(games)
                name='PrivateGame'
                game=games[name]
                live=Path(game['save'])/'level'
                live.write_text('advanced')
                copies={p:p.read_bytes() for p in cache.iterdir()}
                previous=c.paths(c.roots(game))[1][0]/'level'
                op=c.read(db,name)[2][0][2]
                saved=previous.parent.with_name('.savephoenix-v2-archive-'+op+'-'+previous.parent.name.split('-')[-1])/'level'
                button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w.cget('text')=='Finalizar restauración')
                before=db.path.read_bytes()
                def consent(*args,**kw):
                    button.invoke()
                    if case=='owner':db.remember_account('other')
                    if case=='open':snapshot.return_value={key:True}
                    if case=='previous':previous.write_text('external')
                    if case in ('v2','r2'):
                        with sqlite3.connect(db.path) as conn:
                            if case=='v2':conn.execute("UPDATE recovery_v2 SET seal='bad'")
                            else:conn.execute("INSERT INTO meta VALUES ('local-backup/v1/unknown','bad')")
                    return case!='cancel'
                move,close=archive._move,closure.close
                def rename(src,dst):
                    if case=='stop' and saved.exists():raise OSError()
                    move(src,dst)
                def finish(*args,**kwargs):
                    result=close(*args,**kwargs)
                    if case=='ack':raise OSError()
                    return result
                with (patch('tkinter.messagebox.askyesno',side_effect=consent) as confirm,
                      patch('tkinter.messagebox.showerror'),patch.object(archive,'_move',rename),
                      patch.object(closure,'close',finish),patch.object(ProfileDB,'save_games') as write,
                      patch.object(Partidas,'restore') as legacy):
                    button.invoke()
                    end=time.monotonic()+8
                    while time.monotonic()<end:
                        root.update()
                        if not any('Verificando respaldos' in t for t in labels()):break
                        time.sleep(.01)
                    self.assertEqual(confirm.call_count,1,labels())
                    self.assertEqual(confirm.call_args.kwargs['default'],'no')
                    for item in (name,game['id'],str(live.parent),str(saved.parent)):
                        self.assertIn(item,confirm.call_args.args[1])
                    write.assert_not_called()
                    legacy.assert_not_called()
                ok=case in ('normal','interrupted','archived')
                self.assertEqual(any('Restauración finalizada' in t for t in labels()),ok,labels())
                self.assertEqual(db.load_games(),games)
                backup=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w.cget('text')=='Respaldar ahora')
                self.assertEqual(backup.instate(['disabled']),not ok)
                self.assertEqual(live.read_text(),'advanced')
                self.assertEqual(copies,{p:p.read_bytes() for p in cache.iterdir()})
                if case=='cancel':self.assertEqual(db.path.read_bytes(),before)
                if ok or case=='ack':
                    self.assertEqual(closure.outcome(db,op),'retired')
                    self.assertEqual(saved.read_text(),'later')
                else:
                    self.assertTrue(pending.inspect(db).blocked(name))
                    if case=='stop':self.assertEqual(closure.outcome(db,op),'open')
                    self.assertEqual((saved if case=='stop' else previous).read_text(),
                                     'external' if case=='previous' else 'later')

    def test_restore_stage(self):
        for case in ('old','current','cancel','peer','selection','active','open','ack','owner','replace','reserved','prepared','wrong','multi'):
            with self.subTest(case=case):self.restore_stage_case(case)

    def test_usb_detection(self):
        from unittest.mock import Mock
        api=Mock()
        api.GetLogicalDrives.return_value=0
        with self.assertRaises(OSError):Partidas._usb_drives(api)
        api.GetLogicalDrives.return_value=4
        api.GetDriveTypeW.return_value=3
        api.CreateFileW.return_value=123
        def descriptor(handle,code,query,size,out,capacity,count,overlap):
            self.assertEqual(code,0x2d1400)
            count._obj.value=36
            out[4]=36
            out[28]=bus
            return True
        bus=11  # SATA
        api.DeviceIoControl.side_effect=descriptor
        self.assertEqual(Partidas._usb_drives(api),([],False))
        api.GetLogicalDrives.return_value=28
        api.GetDriveTypeW.side_effect=[3,4,3]
        api.DeviceIoControl.side_effect=[False,False]
        self.assertEqual(Partidas._usb_drives(api)[1],True)
        api.GetDriveTypeW.side_effect=[4,2,3]
        api.DeviceIoControl.side_effect=descriptor
        bus=7
        def volume(path,buffer,*args):
            buffer.value='Travel'
            return 1
        api.GetVolumeInformationW.side_effect=volume
        with (patch.object(Partidas,'physical_path',return_value=((1,2),)),
              patch.object(Path,'is_dir',return_value=True),
              patch.object(Partidas.shutil,'disk_usage',side_effect=[Mock(free=120),OSError()])):
            drives,error=Partidas._usb_drives(api)
        self.assertFalse(error)
        self.assertEqual([(str(p),title,free) for p,_,title,free in drives],
                         [('D:\\','Travel',120),('E:\\','Travel',None)])

    def test_usb_picker(self):
        with self.monitor_window(False,True,exact=True,history='local') as data:
            root=self.editor_root
            drives=[]
            for label in ('Red','Blue'):
                drive=Path(data[-1])/label
                (drive/'copies').mkdir(parents=True)
                drives.append((drive,Partidas.physical_path(drive),label,2**30 if not drives else None))
            def pick(action,index=0):
                win=root.grab_current()
                for w in descendants(win):
                    if isinstance(w,ttk.Combobox):w.current(index)
                    if isinstance(w,ttk.Label):seen.append(w.cget('text'))
                    if isinstance(w,ttk.Button) and w.cget('text')==action:
                        w.invoke()
                        return
                win.destroy()
            for available,error,message in (([],None,'No se detectaron'),([],OSError(),'No se pudieron')):
                seen=[]
                with patch.object(Partidas,'_usb_drives',return_value=(available,False),side_effect=error),patch('tkinter.filedialog.askdirectory') as ask:
                    root.after(10,pick,'Cancelar')
                    self.assertIsNone(Partidas._history_folder(root))
                    self.assertTrue(seen[0].startswith(message))
                    ask.assert_not_called()
            drive=drives[1][0]
            folder=drive/'copies'
            with patch.object(Partidas,'_usb_drives',return_value=(drives,False)),patch('tkinter.filedialog.askdirectory',return_value=str(folder)) as ask,patch('tkinter.messagebox.askyesno',return_value=False) as yes:
                for consent in (False,True):
                    root.after(10,pick,'Elegir carpeta en la unidad',1)
                    yes.return_value=consent
                    result=Partidas._history_folder(root)
                    self.assertEqual(ask.call_args.kwargs['initialdir'],str(drive))
                    self.assertEqual(yes.call_args.kwargs['default'],'no')
                    self.assertEqual(result,(folder,Partidas.physical_path(folder)) if consent else None)
                def remove(*args,**kwargs):
                    drive.rename(drive.with_name('lost'))
                    folder.mkdir(parents=True)
                    return True
                yes.side_effect=remove
                root.after(10,pick,'Elegir carpeta en la unidad',1)
                with self.assertRaises(ValueError):Partidas._history_folder(root)

    def test_usb_migrated_without_device(self):
        with self.monitor_window(False,True,exact=True,history='legacy_usb') as data:
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            before=db.load_games()
            self.assertNotIn('device',before['PrivateGame'])
            self.assertIn('Second',before)
            cache,tmp=data[-2:]
            archives={p.name:p.read_bytes() for p in cache.glob('PG-*.zip')}
            self.assertEqual(len(archives),2)
            folder=Path(tmp)/'USB'
            folder.mkdir()
            book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
            book.select(next(t for t in book.tabs() if book.tab(t,'text')=='Recuperación y USB'))
            root.update()
            def button(parent,text):
                return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w['text']==text)
            copy=button(root,'Copiar historial')
            with (patch.object(Partidas,'_usb_drives',return_value=([],False)) as detect,
                  patch('tkinter.filedialog.askdirectory',return_value=str(folder)) as ask,
                  patch('tkinter.messagebox.askyesno',return_value=True) as confirm,
                  patch('tkinter.messagebox.showerror') as error,
                  patch.object(ProfileDB,'save_games',side_effect=AssertionError)):
                root.after(20,lambda:button(root.grab_current(),'Explorar otra carpeta').invoke())
                copy.invoke()
                detect.assert_called_once()
                ask.assert_called_once()
                confirm.assert_called_once()
                deadline=time.monotonic()+5
                while copy.instate(['disabled']) and time.monotonic()<deadline:
                    root.update()
                    time.sleep(.01)
                error.assert_not_called()
                self.assertTrue(any('Copias nuevas: 2' in t for t in data[5]()))
            self.assertEqual({p.name:p.read_bytes() for p in folder.rglob('*.zip')},archives)
            self.assertEqual({p.name:p.read_bytes() for p in cache.glob('PG-*.zip')},archives)
            self.assertEqual((Path(tmp)/'save'/'level').read_text(),'later')
            self.assertEqual(db.load_games(),before)

    def test_copy_history(self):
        with self.monitor_window(False,True,exact=True,history='local') as data:
            root=self.editor_root
            cache,tmp=data[-2:]
            wait_history(root)
            db=ProfileDB()
            games=db.load_games()
            games['Second']['device']='peer'
            db.save_games(games)
            folder=Path(tmp)/'USB'
            folder.mkdir()
            book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
            book.select(next(t for t in book.tabs() if book.tab(t,'text')=='Recuperación y USB'))
            root.update()
            button=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')=='Copiar historial')
            self.assertTrue(button.winfo_viewable())
            def choose(**kwargs):
                button.invoke()
                return str(folder)
            drive=folder
            def click(label):
                win=root.grab_current()
                next(w for w in descendants(win) if isinstance(w,ttk.Button) and w.cget('text')==label).invoke()
            with (patch('tkinter.filedialog.askdirectory',side_effect=choose) as ask,
                  patch.object(Partidas,'_usb_drives',side_effect=[([(drive,Partidas.physical_path(drive),'Test',2**30)],False),OSError()]),
                  patch('tkinter.messagebox.askyesno',return_value=True),
                  patch.object(ProfileDB,'save_games') as writes,
                  patch.object(Partidas,'local_files',side_effect=AssertionError('active save read'))):
                for added,kept in ((2,0),(0,2)):
                    root.after(10,click,'Usar esta unidad' if added else 'Explorar otra carpeta')
                    button.invoke()
                    end=time.monotonic()+5
                    while button.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertTrue(any(f'Copias nuevas: {added} · Ya verificadas: {kept}' in t for t in data[5]()),data[5]())
                self.assertEqual(ask.call_count,1)
                review=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')=='Revisar historial USB')
                source=next(folder.rglob('*.zip'))
                with patch('tkinter.filedialog.askopenfilename',return_value=str(source)),patch('tkinter.messagebox.askyesno',return_value=False) as info:
                    review.invoke()
                    end=time.monotonic()+4
                    while not info.called and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    info.assert_called_once()
                    self.assertIn('→ '+source.name,info.call_args.args[1])
                    self.assertIn(str(cache),info.call_args.args[1])
                    from recovery_protocol import portable
                    original=portable.review_history
                    sibling=next(p for p in folder.rglob('*.zip') if p!=source)
                    for target,remove in ((source,False),(sibling,False),(source.parent/'version.json',False),(sibling,True)):
                        with self.subTest(file=target.name,removed=remove):
                            raw=target.read_bytes()
                            info.reset_mock()
                            changed=[]
                            def drift(*args,**kwargs):
                                result=original(*args,**kwargs)
                                if remove:target.unlink()
                                else:target.write_bytes(bytes([raw[0]^1])+raw[1:])
                                changed.append(True)
                                return result
                            with patch.object(portable,'review_history',drift):
                                review.invoke()
                                end=time.monotonic()+4
                                while review.instate(['disabled']) and time.monotonic()<end:
                                    root.update()
                                    time.sleep(.01)
                            target.write_bytes(raw)
                            self.assertEqual(changed,[True])
                            info.assert_not_called()
                            self.assertIn('Falló la verificación.',data[5]())
                writes.assert_not_called()
            self.assertEqual(db.load_games(),games)
            self.assertEqual({p.name:p.read_bytes() for p in cache.iterdir()},
                             {p.name:p.read_bytes() for p in folder.rglob('*.zip')})
            self.assertEqual((Path(tmp)/'save'/'level').read_text(),'later')

    def test_import_finish(self):
        import sys
        from recovery_protocol import portable as p
        from test_portable_history import PortableHistory
        fixture=PortableHistory()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        source=next(fixture.export()[0].rglob('*.zip'))
        for phase,change in (('receipt','A'),('refresh','busy'),('refresh','owner'),
                             ('receipt','B'),('refresh','B'),('refresh','A'),('receipt','owner')):
            with self.subTest(phase=phase,change=change),self.monitor_window(False,True,exact=True) as data:
                root=self.editor_root
                wait_history(root)
                peer=ProfileDB()
                rows=peer.load_games()
                cache=data[-2]
                button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w.cget('text')=='Revisar historial USB')
                original=p.ImportReceipt.recheck
                account=ProfileDB.last_account
                fired=[]
                def inject(point):
                    if point!=phase or fired:return
                    fired.append(point)
                    if change=='busy':raise sqlite3.OperationalError('busy')
                    if change=='owner':peer.remember_account('other')
                    else:
                        if change=='A':
                            other=cache.with_name('other-history')
                            other.mkdir()
                            rows['PrivateGame']['cloud']=str(other)
                        else:rows['Second']['device']='changed'
                        peer.save_games(rows)
                def recheck(receipt):
                    inject('receipt')
                    original(receipt)
                def read(db):
                    if sys._getframe(1).f_code.co_name=='inventory_key':inject('refresh')
                    return account(db)
                with (patch.object(p.ImportReceipt,'recheck',recheck),patch.object(ProfileDB,'last_account',read),
                      patch('tkinter.filedialog.askopenfilename',return_value=str(source)),
                      patch('tkinter.messagebox.askyesno',return_value=True),
                      patch.object(root,'report_callback_exception') as error):
                    button.invoke()
                    end=time.monotonic()+5
                    while button.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertEqual(fired,[phase])
                    self.assertFalse(button.instate(['disabled']))
                    self.assertEqual({f.name:f.read_bytes() for f in cache.iterdir()},
                                     {f.name:f.read_bytes() for f in fixture.cache.iterdir()})
                    self.assertEqual(peer.load_games(),rows)
                    expected={'busy':'Importación confirmada','B':'Copias nuevas: 3'}.get(change,'Importación sin confirmar')
                    self.assertTrue(any(expected in t for t in data[5]()),data[5]())
                    error.assert_not_called()
                    if change=='busy':
                        retry=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')=='Reintentar lectura')
                        self.assertTrue(retry.winfo_viewable())
                        with patch.object(p,'import_history') as copy:
                            retry.invoke()
                            wait_history(root)
                            copy.assert_not_called()
                            self.assertTrue(any(isinstance(w,tk.Listbox) and w.size()==3 for w in descendants(root)))

    def private_folder(self,case):
        from test_drive_export import Service
        import drive_folders
        service=Service()
        link=service,dict(permissionId='owner')
        if case=='existing':drive_folders.create_root(link,'SavePhoenix',default=True)
        if case=='ack':service.lose=drive_folders.FILES
        with self.monitor_window(False,True,exact=True,empty=case=='empty',connected=link if case!='offline' else None) as data:
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            rows=db.load_games()
            if rows:rows['Second']['device']='peer'
            db.save_games(rows)
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def invoke(answer):
                button('Usuario actual').invoke()
                root.update()
                action=button('Configurar carpeta de Drive')
                self.assertTrue(action.winfo_viewable())
                def confirm(*args,**kw):
                    self.assertEqual(kw['default'],'no')
                    action.invoke()
                    if case=='drift':link[1]['permissionId']='other'
                    return answer
                with patch('tkinter.messagebox.askyesno',side_effect=confirm) as ask,patch.object(ProfileDB,'save_games') as writes:
                    action.invoke()
                    end=time.monotonic()+4
                    while action.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertFalse(action.instate(['disabled']))
                    writes.assert_not_called()
                    self.assertEqual(rows,db.load_games())
                    self.assertEqual((Path(data[-1])/'save'/'level').read_text(),'1')
                    return ask.call_count
            if case in ('foreign','invented','nonbool','hidden'):
                from recovery_protocol import drive_root
                if case!='invented':self.assertEqual(invoke(True),1)
                before=db.root_for('owner')
                review=drive_root.review
                def inconsistent(*args,**kwargs):
                    result=review(*args,**kwargs)
                    if case=='nonbool':return result._replace(configured=1)
                    if case=='hidden':return result._replace(configured=False)
                    return result._replace(configured=True,folder='foreign',name='Other')
                with patch.object(drive_root,'review',inconsistent),patch.object(service,'post') as post:
                    self.assertEqual(invoke(False),0)
                    post.assert_not_called()
                self.assertEqual(db.root_for('owner'),before)
                self.assertIn('No se pudo confirmar la carpeta. Volvé a revisarla en Usuario actual.',data[5]())
                return
            if case=='empty':
                self.assertEqual(invoke(True),0)
                self.assertIn('Agregá un juego primero.',data[5]())
                self.assertFalse(service.calls)
                return
            if case=='late':
                from recovery_protocol import drive_root
                bind=drive_root.bind
                def switched(*args,**kwargs):
                    result=bind(*args,**kwargs)
                    db.remember_account('other')
                    return result
                with patch.object(drive_root,'bind',switched):
                    self.assertEqual(invoke(True),1)
                self.assertIn('No se pudo confirmar la carpeta. Volvé a revisarla en Usuario actual.',data[5]())
                self.assertEqual(list(service.entries),[db.root_for('owner')['id']])
                self.assertIsNone(db.root_for('other'))
                return
            if case=='offline':
                self.assertEqual(invoke(True),0)
                self.assertIn('Se necesita una sesión de Google activa.',data[5]())
                return
            if case=='new':
                for answer in (False,1):
                    self.assertEqual(invoke(answer),1)
                    self.assertFalse(service.entries)
                    self.assertIsNone(db.root_for('owner'))
            self.assertEqual(invoke(True),1)
            if case in ('ack','drift'):
                self.assertIsNone(db.root_for('owner'))
                self.assertIn('No se pudo confirmar la carpeta. Volvé a revisarla en Usuario actual.',data[5]())
                if case=='drift':
                    self.assertFalse(service.entries)
                    return
                self.assertEqual(invoke(True),1)
            self.assertIn('Carpeta de Drive lista. SavePhoenix',data[5]())
            self.assertEqual(invoke(True),0)
            self.assertEqual(list(service.entries),[db.root_for('owner')['id']])

    def test_google_browser_injected(self):
        from unittest.mock import MagicMock
        from test_drive_export import Service
        import nube
        with self.monitor_window(False,True,exact=True) as data:
            root=self.editor_root
            wait_history(root)
            vault,flow,credentials=MagicMock(),MagicMock(),MagicMock()
            service=Service()
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            with (patch.object(nube,'credentials_path',return_value=Path(__file__)),
                  patch.object(nube,'_read_client',return_value=(b'synthetic',{})),
                  patch.object(nube,'_oauth_components',return_value=(vault,flow,lambda _:service,None,None)),
                  patch.object(nube,'_browser_login',return_value=credentials) as browser):
                button('Usuario actual').invoke()
                root.update()
                browser.assert_not_called()
                action=button('Conectar con Google')
                action.invoke()
                action.invoke()
                end=time.monotonic()+3
                while action.instate(['disabled']) and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                browser.assert_called_once()
                flow.from_client_config.assert_called_once_with({},['https://www.googleapis.com/auth/drive.file'],
                                                               autogenerate_code_verifier=True)
                self.assertFalse(vault.mock_calls)
                self.assertEqual(ProfileDB().last_account(),'owner')
                self.assertIsNone(ProfileDB().root_for('owner'))
                self.assertFalse(service.entries)

    def test_google_current_user(self):
        from test_drive_export import Service
        import nube
        with self.monitor_window(False,True,exact=True) as data:
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            rows=db.load_games()
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def click(title):
                button('Usuario actual').invoke()
                root.update()
                self.assertTrue(button(title).winfo_viewable())
                button(title).invoke()
            def attempt(result):
                with patch.object(nube,'connect',side_effect=lambda *a,**kw:result()) as oauth:
                    click('Conectar con Google')
                    end=time.monotonic()+3
                    while button('Conectar con Google').instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertFalse(button('Conectar con Google').instate(['disabled']))
                    oauth.assert_called_once_with(True,expected,allow_legacy=False,persist=False)
            def good():return Service(),dict(permissionId='owner',emailAddress='fake@example.invalid')
            def fail():raise OSError()
            expected=None
            with patch.object(ProfileDB,'save_games') as save:
                for result in (lambda:None,fail,lambda:(Service(),{}),lambda:(Service(),dict(permissionId='other'))):
                    attempt(result)
                    self.assertIsNone(db.last_account())
                attempt(good)
                self.assertEqual(db.last_account(),'owner')
                self.assertIsNone(db.root_for('owner'))
                self.assertIn('fake@example.invalid',data[5]())
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    click('Cerrar sesión')
                expected='owner'
                self.assertEqual(db.last_account(),expected)
                other=Service()
                other.account='other'
                attempt(lambda:(other,dict(permissionId='other')))
                self.assertNotIn('fake@example.invalid',data[5]())
                attempt(good)
                self.assertIn('fake@example.invalid',data[5]())
                self.assertEqual(db.load_games(),rows)
                save.assert_not_called()

    def test_google_handoff(self):
        import queue
        from unittest.mock import Mock
        from test_drive_export import Service
        for case in ('uid','email','foreign','refresh'):
            with self.subTest(case=case),self.monitor_window(False,True,exact=True) as data:
                root=self.editor_root
                wait_history(root)
                db=ProfileDB()
                rows=db.load_games()
                service=Service()
                service.close=Mock()
                changes=[]
                class Delivery(queue.SimpleQueue):
                    def put(self,value):
                        if case!='refresh':
                            if type(value) is tuple:
                                if case=='uid':value[1]['permissionId']='other'
                                elif case=='email':value[1]['emailAddress']=123
                                else:value=(Service(),dict(permissionId='owner'))
                            elif case=='uid':value=value._replace(uid='other')
                            elif case=='email':value=value._replace(email=123)
                            else:value=value._replace()
                            changes.append(case)
                        super().put(value)
                def button(title):
                    return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
                def attempt():
                    button('Usuario actual').invoke()
                    root.update()
                    action=button('Conectar con Google')
                    self.assertTrue(action.winfo_viewable())
                    action.invoke()
                    end=time.monotonic()+3
                    while action.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertFalse(action.instate(['disabled']))
                original=ProfileDB.root_for
                def read(db,uid):
                    if case=='refresh' and db.last_account()=='owner':raise OSError('busy')
                    return original(db,uid)
                with patch('nube.connect',return_value=(service,dict(permissionId='owner'))), \
                        patch.object(queue,'SimpleQueue',Delivery),patch.object(ProfileDB,'root_for',read):
                    attempt()
                self.assertEqual(db.last_account(),'owner' if case=='refresh' else None)
                self.assertEqual(changes,[] if case=='refresh' else [case])
                self.assertTrue(button('Cerrar sesión').instate(['disabled']))
                self.assertNotIn('Google Drive conectado.',data[5]())
                service.close.assert_called_once()
                with patch('nube.connect',return_value=(Service(),dict(permissionId='owner'))):
                    attempt()
                self.assertEqual(db.last_account(),'owner')
                self.assertIn('Google Drive conectado.',data[5]())
                self.assertEqual(db.load_games(),rows)

    def test_google_disconnect_panel_failure(self):
        from inspect import getclosurevars
        from unittest.mock import Mock
        from test_drive_export import Service
        for case in ('avatar','partial','expired'):
            service=Service()
            service.close=Mock()
            email='owner@example.invalid'
            link=service,dict(permissionId='owner',emailAddress=email)
            with self.subTest(case=case),self.monitor_window(False,True,exact=True,history='local',connected=link) as data:
                root=self.editor_root
                wait_history(root)
                db=ProfileDB()
                rows=db.load_games()
                def history():return {p.name:p.read_bytes() for p in data[-2].glob('PG-*.zip')}
                copies=history()
                self.assertTrue(copies)
                def button(title):
                    return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
                def click(title):
                    button('Usuario actual').invoke()
                    root.update()
                    button(title).invoke()
                for answer in (False,1):
                    with patch('tkinter.messagebox.askyesno',return_value=answer):
                        click('Cerrar sesión')
                    service.close.assert_not_called()
                    self.assertIn(email,data[5]())
                ticks=getclosurevars(data[3]).nonlocals['ticks']
                frame=getclosurevars(ticks[-1]).nonlocals['monitor_frame_tick']
                cells=getclosurevars(frame).nonlocals
                account=next(w for w in descendants(root) if isinstance(w,ttk.Label) and w.cget('text')==email)
                original=account.config
                def partial(**kw):
                    if account.cget('text')==email:
                        original(text='…')
                        raise OSError('busy')
                    original(**kw)
                fault=(patch.object(account,'config',side_effect=partial)
                       if case=='partial' else patch.object(ProfileDB,'avatar',side_effect=OSError('busy')))
                with patch('tkinter.messagebox.askyesno',return_value=True),patch('tkinter.messagebox.showerror') as error:
                    if case!='expired':
                        button('Usuario actual').invoke()
                        root.update()
                    with fault:
                        if case=='expired':cells['require_authorization']()
                        else:button('Cerrar sesión').invoke()
                service.close.assert_called_once()
                self.assertEqual(db.last_account(),'owner')
                self.assertTrue(button('Cerrar sesión').instate(['disabled']))
                self.assertEqual(account.cget('text'),'Volvé a autorizar Google Drive.' if case=='expired'
                                 else 'Google Drive pendiente de reconexión.')
                error.assert_not_called()
                button('Usuario actual').invoke()
                root.update()
                action=button('Conectar con Google')
                self.assertTrue(action.winfo_viewable())
                with patch('nube.connect',return_value=(Service(),dict(permissionId='owner',emailAddress=email))) as oauth:
                    action.invoke()
                    end=time.monotonic()+3
                    while action.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    oauth.assert_called_once_with(True,'owner',allow_legacy=False,persist=False)
                self.assertIn(email,data[5]())
                self.assertEqual(db.load_games(),rows)
                self.assertEqual(history(),copies)
                self.assertEqual((Path(data[-1])/'save'/'level').read_text(),'later')
                service.close.assert_called_once()

    def test_google_late_peer(self):
        from test_drive_export import Service
        with self.monitor_window(False,True,exact=True) as data:
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            rows=db.load_games()
            def authorize(*args,**kwargs):
                ProfileDB().remember_account('peer')
                return Service(),dict(permissionId='owner',emailAddress='fake@example.invalid')
            with patch('nube.connect',side_effect=authorize):
                def button(title):
                    return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
                button('Usuario actual').invoke()
                root.update()
                action=button('Conectar con Google')
                action.invoke()
                end=time.monotonic()+3
                while action.instate(['disabled']) and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                self.assertFalse(action.instate(['disabled']))
                self.assertEqual(db.last_account(),'peer')
                self.assertNotIn('fake@example.invalid',data[5]())
                self.assertEqual(db.load_games(),rows)

    def test_drive_cancel_languages(self):
        import json
        expected={'en':'Canceled','pt':'Cancelado','fr':'Annulé','de':'Abgebrochen',
                  'ja':'キャンセルしました','zh-CN':'已取消'}
        catalog=json.loads(Path(__file__).with_name('mensajes.json').read_text(encoding='utf8'))
        self.assertEqual(catalog['Cancelado'],expected)
        for code,text in expected.items():
            with self.subTest(code=code),patch.object(idiomas,'current',code):
                self.assertEqual(Partidas.tr('Cancelado'),text)

    def test_drive_library_requirements(self):
        for link,expected in [(None,'Conectar con Google'),((object(),dict(permissionId='owner')),'Configurar carpeta de Drive')]:
            with self.monitor_window(False,True,exact=True,connected=link) as data:
                root=self.editor_root
                wait_history(root)
                next(w for w in descendants(root) if isinstance(w,ttk.Button)
                     and w.cget('text')=='Copias en Drive').invoke()
                self.assertIn('Usuario actual → '+expected,data[5]())

    def test_drive_library(self):
        import test_drive_stage
        from recovery_protocol import drive_review
        fixture=test_drive_stage.Download()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with self.monitor_window(False,True,exact=True,connected=fixture.link,library=True) as data:
            root=self.editor_root
            wait_history(root)
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            action=button('Copias en Drive')
            def until(predicate):
                end=time.monotonic()+6
                while not predicate() and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                self.assertTrue(predicate(),data[5]())
            def idle():return action.instate(['!disabled'])
            self.assertTrue(action.winfo_viewable())
            self.assertLessEqual(action.winfo_rootx()+action.winfo_width(),root.winfo_screenwidth())
            db=ProfileDB()
            peer=db.load_games()
            peer['Second']['device']='peer'
            db.save_games(peer)
            with patch.object(ProfileDB,'save_games',side_effect=AssertionError):
                action.invoke()
                select=button('Descargar y revisar')
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                until(lambda:listing.winfo_exists() and listing.size()==3)
                self.assertTrue(select.instate(['disabled']))
                self.assertNotIn('PG-',listing.get(0))
                self.assertLessEqual(select.master.winfo_height(),root.winfo_screenheight())
                index=sorted(fixture.by_name,reverse=True).index(fixture.child)
                listing.selection_set(index)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                self.assertEqual(fixture.media,[])
                select.invoke()
                until(lambda:not listing.winfo_exists())
                self.assertTrue(any('Historial local vacío.' in s for s in data[5]()),data[5]())
                self.assertEqual(fixture.media,[fixture.by_name[n].tag for n in (fixture.child,fixture.first)])
                button('Cerrar').invoke()
                until(idle)
                action.invoke()
                button('Cancelar').invoke()
                until(idle)
                self.assertIn('Cancelado',data[5]())
                with patch.object(drive_review,'review',side_effect=OSError):
                    action.invoke()
                    until(idle)
                    self.assertTrue(any('No se pudo consultar' in s for s in data[5]()))
                action.invoke()
                select=button('Descargar y revisar')
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                until(lambda:listing.winfo_exists() and listing.size()==3)
                listing.selection_set(0)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                with patch.dict(fixture.service.payloads):
                    tag=next(iter(fixture.service.payloads))
                    fixture.service.payloads[tag]+=b'changed'
                    select.invoke()
                    until(idle)
                    self.assertTrue(any('No se pudo verificar la descarga' in s for s in data[5]()))
                with patch.dict(fixture.service.entries,{'root1':fixture.service.entries['root1']},clear=True):
                    action.invoke()
                    search=button('Descargar y revisar')
                    until(lambda:search.cget('text')=='Buscar otras bibliotecas')
                    search.invoke()
                    until(idle)
                    self.assertIn('No hay copias de este juego en Drive.',data[5]())
                import threading
                ready=threading.Event()
                real=drive_review.review
                def late(*args,**kwargs):
                    result=real(*args,**kwargs)
                    ready.set()
                    return result
                with patch.object(drive_review,'review',late):
                    action.invoke()
                    self.assertTrue(ready.wait(5))
                    db.remember_account('other')
                    until(idle)
                    self.assertTrue(any('No se pudo consultar' in s for s in data[5]()))
                self.assertFalse(any('Descarga verificada' in s for s in data[5]()))
                self.assertEqual(db.load_games(),peer)
                self.assertFalse(list(data[7].iterdir()))

    def test_drive_bind_cancel(self):
        for scenario in ('queued','committed','queued_owner'):
            with self.subTest(scenario=scenario):self.other_library(scenario)

    def test_drive_bind_library(self):
        for scenario in ('yes','no','cancel','drift','error','ack'):
            with self.subTest(scenario=scenario):self.other_library(scenario)

    def test_drive_other_library(self):
        self.other_library(None)

    def other_library(self,scenario):
        import threading
        import arcade
        import test_drive_stage
        from recovery_protocol import drive_catalog
        f=test_drive_stage.Download()
        self.addCleanup(f.doCleanups)
        f.setUp()
        with self.monitor_window(False,True,empty=True,connected=f.link,library=True) as data:
            root=self.editor_root
            db=ProfileDB()
            self.assertEqual(db.load_games(),{})
            def button(title,parent=root):
                return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def until(predicate):
                end=time.monotonic()+10
                while time.monotonic()<end:
                    root.update()
                    if predicate():return
                    time.sleep(.01)
                self.fail(str(data[5]())[-800:])
            def add(win):
                try:
                    next(w for w in descendants(win) if type(w) is ttk.Entry).insert(0,'Luna Deluxe')
                    button('...',win).invoke()
                    button('+ Carpeta',win).invoke()
                    button('Guardar configuración',win).invoke()
                finally:
                    if win.winfo_exists():win.destroy()
            save=Path(data[-1])/'save'
            with (patch.object(root,'wait_window',side_effect=add),
                  patch('arcade.fd.askdirectory',return_value=str(save)),
                  patch('arcade.fd.askopenfilename',return_value=data[6]),
                  patch('arcade.msg.showerror') as error):
                button('Agregar').invoke()
                error.assert_not_called()
            wait_history(root)
            rows=db.load_games()
            game=rows['Luna Deluxe']
            self.assertNotEqual(game['game_key'],f.inv.game_key)
            cache=Path(game['cloud'])
            action=button('Copias en Drive')
            def idle():return action.instate(['!disabled'])
            def search():
                action.invoke()
                select=button('Descargar y revisar')
                until(lambda:select.cget('text')=='Buscar otras bibliotecas')
                select.invoke()
                return select
            def choose():
                select=search()
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                until(lambda:listing.size()==3)
                self.assertTrue(select.instate(['disabled']))
                self.assertIn(f.inv.game_key[:16],listing.get(0))
                self.assertTrue(any('sin título verificado' in t for t in data[5]()))
                self.assertLessEqual(select.winfo_rooty()+select.winfo_height(),root.winfo_screenheight())
                listing.selection_set(sorted(f.by_name,reverse=True).index(f.child))
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                return select
            peer_write=ProfileDB().save_games
            with patch.object(ProfileDB,'save_games',side_effect=AssertionError):
                with patch.object(drive_catalog,'discover',side_effect=OSError):
                    search()
                    until(idle)
                    self.assertTrue(any('No se pudo consultar' in t for t in data[5]()))
                ui=threading.current_thread()
                context=drive_catalog._context
                changed=[]
                def edit(*args):
                    value=context(*args)
                    if threading.current_thread() is ui and not changed:
                        peer_write({'Luna Deluxe':dict(game,observe=not game.get('observe'))})
                        changed.append(True)
                    return value
                with patch.object(drive_catalog,'_context',edit):
                    control=search()
                    until(lambda:idle() or control.cget('text')=='Descargar y revisar')
                    self.assertTrue(changed and idle())
                    self.assertFalse(f.media)
                peer_write(rows)
                choose()
                button('Cancelar').invoke()
                until(idle)
                self.assertFalse(f.media)
                select=choose()
                select.invoke()
                button('Cancelar').invoke()
                until(idle)
                self.assertIn('Cancelado',data[5]())
                self.assertFalse(f.media)
                select=choose()
                rows['Second']=dict(save=str(Path(data[-1])/'other'),cloud=str(Path(data[-1])/'second-cache'),
                                    mode='manual',game_key='b'*64)
                peer_write(rows)
                select.invoke()
                select.invoke()
                until(lambda:any('Descarga verificada. Sin vincular' in t for t in data[5]()))
                close=button('Cerrar')
                self.assertLessEqual(close.winfo_rooty()+close.winfo_height(),root.winfo_screenheight())
                details=next(w for w in descendants(close.master) if isinstance(w,tk.Text)).get('1.0','end')
                for value in (str(save),str(cache),f.child):self.assertIn(value,details)
                self.assertEqual(f.media,[f.by_name[n].tag for n in (f.child,f.first)])
                self.assertFalse(any(isinstance(w,ttk.Button) and w.cget('text')=='Añadir al historial'
                                     for w in descendants(close.master)))
                if scenario:
                    from recovery_protocol import drive_binding
                    bind=drive_binding.bind
                    paused,resume=threading.Event(),threading.Event()
                    def pause():
                        paused.set()
                        self.assertTrue(resume.wait(10))
                    def run(*args,**kw):
                        self.assertIsNot(threading.current_thread(),ui)
                        if scenario=='error':raise OSError()
                        if scenario.startswith('queued'):pause()
                        saved=bind(*args,**kw)
                        if scenario=='committed':pause()
                        if scenario=='ack':raise drive_binding.UnconfirmedBinding()
                        return saved
                    connect=button('Vincular a este juego')
                    self.assertLessEqual(connect.winfo_rooty()+connect.winfo_height(),root.winfo_screenheight())
                    def answer(title,prompt,**kw):
                        self.assertIs(threading.current_thread(),ui)
                        self.assertEqual(kw['default'],'no')
                        for value in ('Luna Deluxe',str(save),str(cache),f.child,f.inv.game_key[:16]):
                            self.assertIn(value,prompt)
                        if scenario=='drift':db.remember_account('other')
                        if scenario=='cancel':close.invoke()
                        return scenario!='no'
                    with patch('tkinter.messagebox.askyesno',side_effect=answer) as ask, patch.object(drive_binding,'bind',side_effect=run) as call:
                        connect.invoke()
                        if scenario.startswith('queued') or scenario=='committed':
                            try:
                                self.assertTrue(paused.wait(10))
                                rows['Second']['observe']=True
                                peer_write({**db.load_games(),'Second':rows['Second']})
                                if scenario=='queued_owner':db.remember_account('other')
                                button('Cancelar').invoke()
                            finally:resume.set()
                        until(idle)
                        ask.assert_called_once()
                        self.assertEqual(call.call_count,int(scenario not in ('no','cancel','drift')))
                    if scenario in ('yes','ack','committed'):
                        rows['Luna Deluxe']=dict(game,game_key=f.inv.game_key,game_id=f.inv.game_key)
                    self.assertEqual(db.load_games(),rows)
                    if scenario=='yes':
                        self.assertTrue(any('Juego vinculado.' in t for t in data[5]()))
                        action.invoke()
                        review=button('Descargar y revisar')
                        versions=next(w for w in descendants(review.master) if isinstance(w,tk.Listbox))
                        until(lambda:versions.size()==3)
                        versions.selection_set(sorted(f.by_name,reverse=True).index(f.child))
                        versions.event_generate('<<ListboxSelect>>')
                        root.update()
                        review.invoke()
                        until(lambda:any(isinstance(w,ttk.Button) and w.cget('text')=='Añadir al historial' for w in descendants(root)))
                        button('Cerrar').invoke()
                        until(idle)
                    else:
                        self.assertFalse(any('Juego vinculado.' in t for t in data[5]()))
                        if scenario=='error':self.assertTrue(any('No se pudo consultar Drive' in t for t in data[5]()))
                        if scenario=='queued':
                            self.assertIn('Cancelado',data[5]())
                            choose()
                            button('Cancelar').invoke()
                            until(idle)
                        if scenario in ('ack','committed','queued_owner'):
                            self.assertTrue(any('Vínculo sin confirmar' in t for t in data[5]()))
                    self.assertFalse(list(cache.iterdir()))
                    self.assertEqual((save/'level').read_text(),'1')
                    self.assertEqual(db.load_games(),rows)
                    return
                close.invoke()
                until(idle)
                select=choose()
                from recovery_protocol import drive_stage
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                finish=drive_stage._CatalogSource.finish
                moved=[]
                def switch(*args,**kwargs):
                    result=finish(*args,**kwargs)
                    if threading.current_thread() is ui and not moved:
                        listing.config(state='normal')
                        listing.selection_clear(0,'end')
                        listing.selection_set(sorted(f.by_name,reverse=True).index(f.first))
                        listing.config(state='disabled')
                        moved.append(True)
                    return result
                with patch.object(drive_stage._CatalogSource,'finish',switch):
                    select.invoke()
                    until(lambda:idle() or (moved and any('Descarga verificada' in t for t in data[5]())))
                    self.assertTrue(moved and idle())
                    self.assertTrue(any('No se pudo verificar la descarga' in t for t in data[5]()))
                self.assertEqual(len(f.media),4)
                select=choose()
                ready=threading.Event()
                check=drive_stage.CatalogReceipt.recheck
                def late(*args,**kwargs):
                    result=check(*args,**kwargs)
                    ready.set()
                    return result
                with patch.object(drive_stage.CatalogReceipt,'recheck',late):
                    select.invoke()
                    self.assertTrue(ready.wait(10))
                    db.remember_account('other')
                    until(idle)
                self.assertEqual(len(f.media),6)
                self.assertFalse(any('Descarga verificada' in t for t in data[5]()))
                self.assertEqual(db.load_games(),rows)
                self.assertFalse(list(cache.iterdir()))
                self.assertEqual((save/'level').read_text(),'1')

    def test_drive_two_pcs(self):self.drive_roundtrip(False)

    def test_drive_two_new_pcs(self):self.drive_roundtrip(True)

    def drive_roundtrip(self,fresh):
        import json, zipfile, drive_folders
        from test_drive_export import Service
        from test_drive_folders import Reply
        from recovery_protocol import classifier as c, pending
        service=Service()
        link=service,dict(permissionId='owner')
        drive_folders.create_root(link,'SavePhoenix',default=True)
        service.entries['root1']=service.entries.pop('created_0')
        service.entries['root1']['id']='root1'
        get=service.get
        def read(url,params,timeout,stream=False,allow_redirects=None):
            if allow_redirects is None:return get(url,params,timeout,stream)
            self.assertFalse(allow_redirects)
            if params=={'alt':'media'}:
                reply=Reply(blob=service.payloads[url.split('/')[-1]])
            else:
                reply=get(url,params,timeout)
                reply.blob=json.dumps(reply.json()).encode()
            reply.status_code=200
            return reply
        service.get=read
        def add(title,path,exe):
            def edit(win):
                try:
                    widgets=list(descendants(win))
                    next(w for w in widgets if type(w) is ttk.Entry).insert(0,title)
                    for text in ('...','+ Carpeta','Guardar configuración'):
                        next(w for w in widgets if isinstance(w,ttk.Button) and w.cget('text')==text).invoke()
                finally:
                    if win.winfo_exists():win.destroy()
            with patch.object(root,'wait_window',side_effect=edit), patch('arcade.fd.askdirectory',return_value=str(path)), patch('arcade.fd.askopenfilename',return_value=str(exe)):
                button('Agregar').invoke()
            wait_history(root)
            self.assertFalse(error.called,error.call_args)
            self.assertIn(title,db.load_games())

        def button(title):
            return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
        def until(test):
            end=time.monotonic()+10
            while time.monotonic()<end:
                root.update()
                if test():return
                time.sleep(.01)
            self.fail(str(labels())[-800:])
        def click(title):
            action=button(title)
            action.invoke()
            until(lambda:not action.instate(['disabled']) and not any('Verificando respaldos' in t for t in labels()))
            wait_history(root)
        def select(widget):
            widget.selection_clear(0,'end')
            widget.selection_set(0)
            widget.event_generate('<<ListboxSelect>>')
            root.update()
        def latest(n):
            wait_history(root)
            select(next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==n))
        copies={}
        pc1=self.enterContext(tempfile.TemporaryDirectory())
        for pc in (1,2,3):
            with self.monitor_window(False,True,exact=not fresh,empty=fresh,connected=link,library=True,home=pc1 if pc!=2 else None) as data, \
                    patch('tkinter.messagebox.askyesno',return_value=True) as ask, \
                    patch('tkinter.messagebox.showerror') as error,patch.object(ProfileDB,'save_games') as write, \
                    patch.object(Partidas,'restore') as legacy:
                root=self.editor_root
                labels,cache=data[5],data[7]
                wait_history(root)
                db=ProfileDB()
                name='Luna Deluxe' if fresh and pc==2 else 'PrivateGame'
                home=Path(data[-1])
                other=home/'other'/'slot'
                if fresh:data[0].return_value[str(home/'second.exe')]=False
                if fresh and pc!=3:
                    self.assertEqual(db.load_games(),{})
                    other.write_bytes(b'independent')
                    second=home/'second.exe'
                    second.touch()
                    add('Second',other.parent,second)
                    add(name,home/'save',data[6])
                before=db.load_games()
                if fresh:
                    cache=Path(before[name]['cloud'])
                    self.assertEqual(before[name]['game_name'],name)
                    if pc==1:original=before
                    if pc==3:
                        self.assertEqual(before['Second'],original['Second'])
                        tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
                        tree.selection_set(next(i for i in tree.get_children() if tree.item(i,'values')[0]==name))
                        wait_history(root)
                live=Path(before[name]['save'])/'level'
                if pc>1:
                    prior=live.read_bytes()
                    if fresh and pc==2:
                        key=original['PrivateGame']['game_key']
                        self.assertNotEqual(before[name]['game_key'],key)
                        self.assertNotEqual(before[name]['save'],original['PrivateGame']['save'])
                        button('Copias en Drive').invoke()
                        search=button('Descargar y revisar')
                        until(lambda:search.cget('text')=='Buscar otras bibliotecas')
                        search.invoke()
                        choices=next(w for w in descendants(search.master) if isinstance(w,tk.Listbox))
                        until(lambda:choices.size()==1)
                        self.assertIn(key[:16],choices.get(0))
                        select(choices)
                        search.invoke()
                        until(lambda:any(isinstance(w,ttk.Button) and w.cget('text')=='Vincular a este juego' for w in descendants(root)))
                        self.assertEqual(db.load_games(),before)
                        ask.reset_mock()
                        button('Vincular a este juego').invoke()
                        until(lambda:button('Copias en Drive').instate(['!disabled']))
                        ask.assert_called_once()
                        self.assertEqual(ask.call_args.kwargs['default'],'no')
                        for value in (name,parent,str(live.parent)):self.assertIn(value,ask.call_args.args[1])
                        before[name]=dict(before[name],game_key=key,game_id=key)
                        self.assertEqual(db.load_games(),before)
                        self.assertFalse(list(cache.iterdir()))
                        self.assertEqual(live.read_bytes(),prior)

                    button('Copias en Drive').invoke()
                    download=button('Descargar y revisar')
                    listing=next(w for w in descendants(download.master) if isinstance(w,tk.Listbox))
                    until(lambda:listing.size()==pc-1)
                    select(listing)
                    download.invoke()
                    until(lambda:not listing.winfo_exists())
                    ask.reset_mock()
                    button('Añadir al historial').invoke()
                    ask.assert_called_once()
                    self.assertEqual(ask.call_args.kwargs['default'],'no')
                    self.assertIn(parent,ask.call_args.args[1])
                    until(lambda:button('Copias en Drive').instate(['!disabled']))
                    self.assertEqual({p.name:p.read_bytes() for p in cache.glob('PG-*.zip')},copies)
                    self.assertEqual(db.load_games(),before)
                    self.assertEqual(live.read_bytes(),prior)
                    latest(pc-1)
                    click('Restaurar versión seleccionada')
                    previous=c.paths(c.roots(before[name]))[1][0]/'level'
                    ask.return_value=False
                    click('Aplicar versión preparada')
                    self.assertEqual(ask.call_args.kwargs['default'],'no')
                    self.assertEqual(live.read_bytes(),prior)
                    ask.return_value=True
                    click('Aplicar versión preparada')
                    self.assertEqual(previous.read_bytes(),prior)
                    self.assertEqual(live.read_bytes(),f'pc{pc-1}'.encode())
                    self.assertEqual(db.load_games()[name]['id'],parent)
                    click('Finalizar restauración')
                    self.assertFalse(pending.inspect(db).blocked(name))
                    self.assertTrue(any(p.read_bytes()==prior for p in live.parent.parent.rglob('level') if p!=live))
                if fresh:
                    self.assertEqual(other.read_bytes(),b'independent')
                    for field in ('game_name','game_key','game_id','save','cloud','exe','mode','locations'):
                        self.assertEqual(db.load_games()[name].get(field),before[name].get(field))
                if pc==3:
                    self.assertEqual(db.load_games()['Second'],before['Second'])
                    write.assert_not_called()
                    legacy.assert_not_called()
                    error.assert_not_called()
                    break
                live.write_bytes(f'pc{pc}'.encode())
                click('Respaldar ahora')
                version=db.load_games()[name]['id']
                with zipfile.ZipFile(cache/version) as z:
                    self.assertEqual(json.loads(z.read('index.json')).get('parent'),parent if pc==2 else None)
                copies[version]=(cache/version).read_bytes()
                parent=version
                latest(pc)
                click('Copiar a Drive')
                self.assertIn('Copia verificada en Drive. '+version,labels())
                self.assertEqual({service.entries[k]['name']:v for k,v in service.payloads.items()},copies)
                self.assertEqual(db.load_games()['Second'],before['Second'])
                write.assert_not_called()
                legacy.assert_not_called()
                error.assert_not_called()

    def test_drive_import_retry(self):self.drive_import_case('retry')
    def test_drive_import_owner(self):self.drive_import_case('owner')
    def test_drive_import_profile(self):self.drive_import_case('profile')
    def test_drive_import_after_refresh(self):self.drive_import_case('refresh')
    def test_drive_import_file(self):self.drive_import_case('file')
    def test_drive_import_new(self):self.drive_import_case('new')

    def drive_import_case(self,case):
        import threading
        import test_drive_stage
        from recovery_protocol import archive,drive_stage
        fixture=test_drive_stage.Download()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with self.monitor_window(False,True,exact=True,connected=fixture.link,library=True) as data:
            root=self.editor_root
            wait_history(root)
            cache=data[7]
            db=ProfileDB()
            profiles=db.load_games()
            live=Path(profiles['PrivateGame']['save'])/'level'
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def until(test):
                end=time.monotonic()+20
                while not test() and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                self.assertTrue(test(),data[5]())
            action=button('Copias en Drive')
            def attempt(answer=True):
                action.invoke()
                select=button('Descargar y revisar')
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                until(lambda:listing.size()==3)
                listing.selection_set(sorted(fixture.by_name,reverse=True).index(fixture.child))
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                select.invoke()
                until(lambda:not listing.winfo_exists())
                add=button('Añadir al historial')
                root.update()
                self.assertLessEqual(add.winfo_rooty()+add.winfo_height(),root.winfo_screenheight())
                def confirm(title,text,**kw):
                    add.invoke()
                    if case=='profile':
                        profiles['PrivateGame']['device']='peer'
                        db.save_games(profiles)
                    if case=='new':
                        profiles['Second']['device']='peer'
                        db.save_games(profiles)
                    return answer
                with patch('tkinter.messagebox.askyesno',side_effect=confirm) as ask:
                    add.invoke()
                    until(lambda:action.instate(['!disabled']))
                    self.assertEqual(ask.call_count,1)
                    self.assertEqual(ask.call_args.kwargs['default'],'no')
                    for value in ('PrivateGame',fixture.child,str(cache),'No reemplaza'):
                        self.assertIn(value,ask.call_args.args[1])
                wait_history(root)
            def uncertain():
                self.assertTrue(any('Importación sin confirmar' in t for t in data[5]()),data[5]())
            if case=='retry':
                attempt(False)
                self.assertEqual(list(cache.iterdir()),[])
                move=archive._move
                def lost(src,dst):
                    move(src,dst)
                    raise OSError('ACK')
                with patch.object(archive,'_move',lost):attempt()
                uncertain()
                self.assertEqual([p.name for p in cache.iterdir()],[fixture.first])
                attempt()
            elif case in ('file','owner','refresh'):
                check=drive_stage.Receipt._files
                changed=[]
                def late(receipt):
                    if threading.current_thread() is threading.main_thread() and (cache/fixture.child).exists():
                        changed.append(True)
                        if len(changed)==(3 if case=='refresh' else 1):
                            if case=='file':(cache/fixture.child).write_bytes(b'changed')
                            else:db.remember_account('other')
                    check(receipt)
                with patch.object(drive_stage.Receipt,'_files',late):attempt()
                self.assertTrue(changed)
                uncertain()
            else:attempt()
            if case=='profile':
                uncertain()
                self.assertFalse(list(cache.iterdir()))
            if case in ('retry','new'):
                self.assertTrue(any('Copias nuevas:' in t for t in data[5]()),data[5]())
                self.assertTrue(any(isinstance(w,tk.Listbox) and w.size()==2 for w in descendants(root)))
                for n in (fixture.first,fixture.child):
                    self.assertEqual((cache/n).read_bytes(),fixture.payloads[fixture.by_name[n].tag])
                self.assertEqual(len(fixture.media),6 if case=='retry' else 2)
            self.assertEqual(db.load_games(),profiles)
            self.assertEqual(live.read_text(),'1')

    def test_drive_stage_owner(self):self.drive_stage_adoption('owner')
    def test_drive_stage_profile(self):self.drive_stage_adoption('A')
    def test_drive_stage_close(self):self.drive_stage_adoption('close')
    def test_drive_stage_peer(self):self.drive_stage_adoption('B')

    def drive_stage_adoption(self,case):
        import threading
        import test_drive_stage
        from recovery_protocol import drive_stage
        fixture=test_drive_stage.Download()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        original=drive_stage.Receipt._files
        with self.monitor_window(False,True,exact=True,connected=fixture.link,library=True) as data:
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            profiles=db.load_games()
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def until(test):
                end=time.monotonic()+15
                while not test() and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                self.assertTrue(test(),data[5]())
            action=button('Copias en Drive')
            action.invoke()
            select=button('Descargar y revisar')
            listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
            until(lambda:listing.size()==3)
            listing.selection_set(sorted(fixture.by_name,reverse=True).index(fixture.first))
            listing.event_generate('<<ListboxSelect>>')
            root.update()
            calls=[]
            def drift(receipt):
                if threading.current_thread() is threading.main_thread():
                    calls.append(True)
                    if len(calls)==(2 if case=='close' else 1):
                        if case in ('owner','close'):db.remember_account('other')
                        else:
                            profiles['Second' if case=='B' else 'PrivateGame']['device']='peer'
                            db.save_games(profiles)
                return original(receipt)
            with patch.object(drive_stage.Receipt,'_files',drift):
                select.invoke()
                until(lambda:not listing.winfo_exists())
                self.assertTrue(calls)
                if case in ('close','B'):button('Cerrar').invoke()
                self.assertEqual(any('Descarga verificada.' in s for s in data[5]()),case=='B')
                self.assertTrue(action.instate(['!disabled']))
                self.assertEqual(db.load_games(),profiles)
                self.assertFalse(list(data[7].iterdir()))

    def test_drive_stage_states(self):
        import test_drive_stage
        import threading
        from recovery_protocol import drive_plan
        fixture=test_drive_stage.Download()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        with self.monitor_window(False,True,exact=True,connected=fixture.link,library=True) as data:
            root=self.editor_root
            wait_history(root)
            cache=data[7]
            db=ProfileDB()
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def until(test):
                end=time.monotonic()+15
                while not test() and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                self.assertTrue(test(),data[5]())
            action=button('Copias en Drive')
            def start():
                action.invoke()
                select=button('Descargar y revisar')
                listing=next(w for w in descendants(select.master) if isinstance(w,tk.Listbox))
                until(lambda:listing.size()==3)
                listing.selection_set(sorted(fixture.by_name,reverse=True).index(fixture.child))
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                select.invoke()
                return listing
            profiles=db.load_games()
            live=Path(profiles['PrivateGame']['save'])/'level'
            original=dict(fixture.payloads)
            for name,message in [(fixture.first,'Historial compatible.'),(fixture.child,'Estas copias ya'),
                                 (fixture.latest,'El historial local tiene otras versiones.'),(None,'Las copias no coinciden.')]:
                if name:
                    (cache/name).write_bytes(original[fixture.by_name[name].tag])
                else:
                    (cache/fixture.latest).unlink()
                    (cache/fixture.child).write_bytes(b'conflict')
                before={p:p.read_bytes() for p in cache.iterdir()}
                listing=start()
                until(lambda:not listing.winfo_exists())
                root.update()
                self.assertTrue(any(message in s and str(cache) in s for s in data[5]()),data[5]())
                close=button('Cerrar')
                self.assertEqual(any(isinstance(w,ttk.Button) and w.cget('text')=='Añadir al historial'
                                     for w in descendants(close.master)),name==fixture.first)
                self.assertLessEqual(close.winfo_rooty()+close.winfo_height(),root.winfo_screenheight())
                close.invoke()
                self.assertEqual(before,{p:p.read_bytes() for p in cache.iterdir()})
            entered=threading.Event()
            resume=threading.Event()
            fixture.change=lambda r:(entered.set(),resume.wait(8))
            start()
            self.assertTrue(entered.wait(8))
            button('Cancelar').invoke()
            resume.set()
            until(lambda:action.instate(['!disabled']))
            self.assertIn('Cancelado',data[5]())
            fixture.change=lambda r:None
            original_check=drive_plan.Plan.recheck
            for case in ('selection','stage','root'):
                ready=threading.Event()
                def late(plan,*args,**kwargs):
                    ok=original_check(plan,*args,**kwargs)
                    if case=='stage':(plan.receipt.folder/'part-000.zip').write_bytes(b'drift')
                    ready.set()
                    return ok
                with patch.object(drive_plan.Plan,'recheck',late):
                    listing=start()
                    self.assertTrue(ready.wait(15))
                    if case=='selection':
                        listing.config(state='normal')
                        listing.selection_clear(0,'end')
                    if case=='root':db.save_root('owner','different','SavePhoenix')
                    until(lambda:action.instate(['!disabled']))
                    self.assertTrue(any('No se pudo verificar la descarga' in s for s in data[5]()),data[5]())
            self.assertEqual(profiles,db.load_games())
            self.assertEqual(live.read_text(),'1')
            self.assertEqual(fixture.payloads,original)
            self.assertEqual(before,{p:p.read_bytes() for p in cache.iterdir()})

    def test_drive_copy_selected(self):
        import nube
        from test_drive_export import Service
        service=Service()
        link=service,dict(permissionId='owner')
        with self.monitor_window(False,True,exact=True,history='local',connected=link) as data:
            snapshot,_,_,_,_,labels,key,cache,tmp=data
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            profiles=db.load_games()
            profiles['Second']['device']='peer'
            db.save_games(profiles)
            copies={p.name:p.read_bytes() for p in cache.glob('PG-*.zip')}
            old=next(n for n in copies if n!=profiles['PrivateGame']['id'])
            def button(title):
                return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
            def invoke(action,answer):
                with patch('tkinter.messagebox.askyesno',side_effect=answer) as ask:
                    action.invoke()
                    end=time.monotonic()+6
                    while action.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertFalse(action.instate(['disabled']))
                    return ask.call_count
            listing=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==2)
            def select(index):
                listing.selection_clear(0,'end')
                listing.selection_set(index)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
            select(1)
            action=button('Copiar a Drive')
            self.assertTrue(action.winfo_viewable())
            def yes(title,text,**kwargs):
                self.assertEqual(kwargs['default'],'no')
                self.assertIn(old,text)
                return True
            with patch.object(ProfileDB,'save_games') as write,patch.object(nube,'sync') as sync:
                self.assertEqual(invoke(action,yes),0)
                self.assertFalse(service.entries)
                button('Usuario actual').invoke()
                root.update()
                self.assertEqual(invoke(button('Configurar carpeta de Drive'),lambda *a,**k:True),1)
                self.assertIsNotNone(db.root_for('owner'))
                for answer in (False,1):
                    self.assertEqual(invoke(action,lambda *a,**k:answer),1)
                    self.assertFalse(service.payloads)
                def reopened(*a,**k):
                    snapshot.return_value={key:True}
                    return True
                self.assertEqual(invoke(action,reopened),1)
                self.assertFalse(service.payloads)
                snapshot.return_value={key:False}
                service.lose=nube.UPLOAD
                self.assertEqual(invoke(action,yes),1)
                self.assertTrue(any('No se pudo confirmar la copia' in t for t in labels()),labels())
                self.assertEqual(list(service.payloads.values()),[copies[old]])
                self.assertEqual(invoke(action,yes),1)
                self.assertIn('Copia verificada en Drive. '+old,labels())
                self.assertEqual(len(service.payloads),1)
                select(0)
                self.assertEqual(invoke(action,lambda *a,**k:True),1)
                self.assertEqual({service.entries[k]['name']:v for k,v in service.payloads.items()},copies)
                self.assertIn('Copia verificada en Drive. '+profiles['PrivateGame']['id'],labels())
                self.assertEqual(profiles,db.load_games())
                self.assertEqual(copies,{p.name:p.read_bytes() for p in cache.glob('PG-*.zip')})
                self.assertEqual((Path(tmp)/'save'/'level').read_text(),'later')
                write.assert_not_called()
                sync.assert_not_called()

    def test_drive_copy_context(self):
        from test_drive_export import Service
        from recovery_protocol import drive_export
        for case in ('offline','selection','owner','root','game','late','newest'):
            service=Service()
            link=service,dict(permissionId='owner')
            with self.subTest(case=case),self.monitor_window(False,True,exact=True,history='local',
                    connected=None if case=='offline' else link) as data:
                root=self.editor_root
                wait_history(root)
                db=ProfileDB()
                before=db.load_games()
                def button(title):
                    return next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==title)
                def invoke(action):
                    action.invoke()
                    end=time.monotonic()+5
                    while action.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                if case!='offline':
                    button('Usuario actual').invoke()
                    root.update()
                    with patch('tkinter.messagebox.askyesno',return_value=True):
                        invoke(button('Configurar carpeta de Drive'))
                listing=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==2)
                listing.selection_set(0)
                listing.event_generate('<<ListboxSelect>>')
                root.update()
                def consent(*args,**kw):
                    if case=='selection':
                        listing.config(state='normal')
                        listing.selection_clear(0,'end')
                        listing.selection_set(1)
                    if case=='owner':db.remember_account('other')
                    if case=='root':db.save_root('owner','other','Elsewhere')
                    if case=='game':link[1]['permissionId']='other'
                    return True
                check=drive_export.CopyReceipt.recheck
                def late(receipt,*args):
                    check(receipt,*args)
                    if case=='late':db.remember_account('other')
                with patch('tkinter.messagebox.askyesno',side_effect=consent) as ask, \
                        patch.object(drive_export.CopyReceipt,'recheck',late):
                    invoke(button('Copiar a Drive'))
                self.assertEqual(ask.call_count,int(case!='offline'))
                self.assertEqual(len(service.payloads),2 if case in ('late','newest') else 0)
                self.assertEqual(any('Copia verificada en Drive.' in t for t in data[5]()),case=='newest')
                self.assertEqual(db.load_games(),before)

    def test_private_drive_root(self):
        for case in ('new','existing','drift','ack','offline','empty','late','foreign','invented','nonbool','hidden'):
            with self.subTest(case=case):self.private_folder(case)

    def test_usb_independent_local_adds(self):
        import arcade
        from recovery_protocol import staging
        def button(parent,text):
            return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w.cget('text')==text)
        def add(win):
            try:
                next(w for w in descendants(win) if type(w) is ttk.Entry).insert(0,title)
                button(win,'...').invoke()
                button(win,'+ Carpeta').invoke()
                button(win,'Guardar configuración').invoke()
            finally:
                if win.winfo_exists():win.destroy()
        def run_button(label):
            action=button(root,label)
            action.invoke()
            end=time.monotonic()+5
            while action.instate(['disabled']) and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            self.assertFalse(action.instate(['disabled']))
            wait_history(root)
        title='Luna'
        with tempfile.TemporaryDirectory() as tmp:
            usb=Path(tmp)
            for pc in ('PC1','PC2'):
                with self.monitor_window(False,pair=True,empty=True) as data:
                    root=self.editor_root
                    db=ProfileDB()
                    self.assertEqual(db.load_games(),{})
                    save=Path(data[-1])/pc
                    save.mkdir()
                    (save/'slot').write_text(pc)
                    with (patch.object(root,'wait_window',side_effect=add),
                          patch('arcade.fd.askdirectory',return_value=str(save)),
                          patch('arcade.fd.askopenfilename',return_value=data[6]),
                          patch('arcade.msg.showerror') as error):
                        button(root,'Agregar').invoke()
                        error.assert_not_called()
                    wait_history(root)
                    game=db.load_games()[title]
                    self.assertEqual(game['save'],str(save))
                    self.assertEqual(game['exe'],data[6])
                    if pc=='PC1':
                        run_button('Respaldar ahora')
                        version=db.load_games()[title]['id']
                        first=game
                    book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
                    book.select(next(t for t in book.tabs() if book.tab(t,'text')=='Recuperación y USB'))
                    root.update()
                    if pc=='PC1':
                        with (patch.object(Partidas,'_usb_drives',return_value=([],False)),
                              patch('tkinter.filedialog.askdirectory',return_value=str(usb)),
                              patch('tkinter.messagebox.askyesno',return_value=True)):
                            root.after(10,lambda:button(root.grab_current(),'Explorar otra carpeta').invoke())
                            run_button('Copiar historial')
                        source=next(usb.rglob(version))
                        self.assertEqual(source.read_bytes(),(Path(game['cloud'])/version).read_bytes())
                    else:
                        self.assertEqual(first['game_key'],game['game_key'])
                        self.assertNotEqual(first['cloud'],game['cloud'])
                        with (patch('tkinter.filedialog.askopenfilename',return_value=str(source)),
                              patch('tkinter.messagebox.askyesno',return_value=True) as ask):
                            run_button('Revisar historial USB')
                            ask.assert_called_once()
                            self.assertEqual(ask.call_args.kwargs['default'],'no')
                        self.assertEqual((Path(game['cloud'])/version).read_bytes(),source.read_bytes())
                        self.assertEqual(db.load_games()[title],game)
                        self.assertEqual(staging.review(db,title,version).version,version)
                    self.assertEqual((save/'slot').read_text(),pc)

    def test_import_history_button(self):
        from recovery_protocol import portable as p,operations,staging
        with self.monitor_window(False,True,exact=True) as data:
            snapshot,_,_,_,_,labels,exe,cache,tmp=data
            root=self.editor_root
            wait_history(root)
            home=Path(tmp)
            live,original,usb=[home/n for n in ('PC1','archives','USB')]
            for folder in (live,original,usb):folder.mkdir()
            pc1=ProfileDB(home/'pc1.db',home/'absent')
            pc1.save_games({'A':dict(game_key='a'*64,save=str(live),cloud=str(original),mode='manual')})
            def advance(level):
                (live/'slot').write_text(level)
                p.b.backup(pc1,'A',expected=pc1.restore_context('A'),guard=lambda:True)
                p.export_history(pc1,operations.inspect(pc1,'A'),usb,p.destination(usb),'Luna',guard=lambda:True)
            advance('one')
            oldest=pc1.load_games()['A']['id']
            advance('two')
            source=next(usb.rglob('*.zip'))
            pc2=ProfileDB()
            rows=pc2.load_games()
            rows['Second']['device']='peer'
            pc2.save_games(rows)
            book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
            book.select(next(t for t in book.tabs() if book.tab(t,'text')=='Recuperación y USB'))
            root.update()
            button=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')=='Revisar historial USB')
            self.assertTrue(button.winfo_viewable())
            def invoke(answer=True):
                with (patch('tkinter.filedialog.askopenfilename',return_value=str(source)),
                      patch('tkinter.messagebox.askyesno',return_value=answer) as ask,
                      patch.object(ProfileDB,'save_games') as write,patch.object(Partidas,'restore') as legacy):
                    button.invoke()
                    end=time.monotonic()+5
                    while button.instate(['disabled']) and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    wait_history(root)
                    self.assertFalse(button.instate(['disabled']))
                    ask.assert_called_once()
                    self.assertEqual(ask.call_args.kwargs['default'],'no')
                    self.assertIn(str(cache),ask.call_args.args[1])
                    write.assert_not_called()
                    legacy.assert_not_called()
                self.assertEqual(rows,pc2.load_games())
                self.assertEqual((home/'save'/'level').read_text(),'1')
            for answer in (False,1):
                invoke(answer)
                self.assertFalse(list(cache.iterdir()))
            real=p.import_history
            def disconnected(*a,**kw):
                usb.rename(home/'offline')
                return real(*a,**kw)
            with patch.object(p,'import_history',disconnected):invoke()
            self.assertFalse(list(cache.iterdir()))
            (home/'offline').rename(usb)
            def reopen(*a,**kw):
                snapshot.return_value={exe:True}
                return real(*a,**kw)
            with patch.object(p,'import_history',reopen):invoke()
            self.assertFalse(list(cache.iterdir()))
            snapshot.return_value={exe:False}
            def lost(*a,**kw):
                real(*a,**kw)
                raise OSError('ACK')
            with patch.object(p,'import_history',lost):invoke()
            self.assertTrue(any('Importación sin confirmar' in t for t in labels()),labels())
            for n,k in ((0,2),(1,2)):
                if n:advance('three')
                invoke()
                self.assertTrue(any(f'Copias nuevas: {n} · Ya verificadas: {k}' in t for t in labels()),labels())
                self.assertTrue(any(isinstance(w,tk.Listbox) and w.size()==n+k for w in descendants(root)))
            self.assertEqual({f.name:f.read_bytes() for f in cache.iterdir()},
                             {f.name:f.read_bytes() for f in original.iterdir()})
            p.registry.install_schema(pc2)
            self.assertEqual(staging.review(pc2,'PrivateGame',source.name).version,source.name)
            def late(*a,**kw):
                result=real(*a,**kw)
                (cache/source.name).write_bytes(b'changed')
                return result
            with patch.object(p,'import_history',late):invoke()
            self.assertTrue(any('Importación sin confirmar' in t for t in labels()),labels())
            invoke()
            self.assertTrue(any('historial local es diferente' in t for t in labels()),labels())

            (cache/source.name).write_bytes(source.read_bytes())
            invoke()
            book.select(0)
            root.update()
            listing=next(w for w in descendants(root) if isinstance(w,tk.Listbox) and w.size()==3)
            listing.selection_clear(0,'end')
            listing.selection_set(2)  # UI sorts by full creation timestamp, not filename.
            listing.event_generate('<<ListboxSelect>>')
            root.update()
            with patch('tkinter.messagebox.askyesno',return_value=True) as confirm,patch('tkinter.messagebox.showerror'):
                for label in ('Restaurar versión seleccionada','Aplicar versión preparada'):
                    action=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')==label)
                    action.invoke()
                    end=time.monotonic()+5
                    while time.monotonic()<end:
                        root.update()
                        if not any('Verificando respaldos' in t for t in labels()):break
                        time.sleep(.01)
                    wait_history(root)
                self.assertEqual(confirm.call_count,2,labels())
            restored=pc2.load_games()
            self.assertEqual(restored['Second'],rows['Second'])
            self.assertEqual(restored['PrivateGame']['id'],oldest)
            self.assertIn(oldest,confirm.call_args.args[1])
            self.assertEqual((home/'save'/'slot').read_text(),'one')

    def test_reserved_backup_button(self):
        from recovery_protocol import empty_backup as empty,operations
        for phase in ('reserved','partial'):
            for case in ('no','nonbool','manual','observed','open','owner','drift','ack','late-reserve','late-receipt','late-open','late-owner','late-A'):
                observed=case in ('observed','late-reserve')
                with self.subTest(phase=phase,case=case),self.monitor_window(observed,True,exact=True,interruption=phase) as data:
                    snapshot,legacy,clock,tick,_,labels,key,cache,tmp=data
                    root=self.editor_root
                    db=ProfileDB()
                    name='PrivateGame'
                    rows=db.load_games()
                    rows['Second']['device']='peer'
                    db.save_games(rows)
                    live=Path(tmp)/'save'/'level'
                    if observed:
                        with patch('vigilancia.time',clock):
                            tick()
                            clock.monotonic.return_value+=60
                            tick()
                    wait_history(root)
                    button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                                and w.cget('text')=='Revisar respaldo')
                    view=operations.inspect(db,name)
                    path=cache/f'.savephoenix-backup-{view.operation}.partial'
                    stamp=empty.r._stamp(path)
                    def consent(title,text,**kwargs):
                        self.assertEqual(kwargs['default'],'no')
                        self.assertIn(name,text)
                        self.assertIn(str(path if phase=='partial' else cache),text)
                        self.assertIn('No sirve para restaurar' if phase=='partial' else 'Cancelar la reserva',text)
                        button.invoke()
                        if case=='owner':db.remember_account('other')
                        if case=='open':snapshot.return_value={key:True}
                        if case=='drift':path.write_bytes(b'changed externally')
                        return 1 if case=='nonbool' else case!='no'
                    def settle():
                        end=time.monotonic()+6
                        while time.monotonic()<end:
                            root.update()
                            if not any('Verificando respaldos' in t for t in labels()):break
                            time.sleep(.01)
                        else:self.fail('timeout')
                        wait_history(root)
                    from threading import current_thread,main_thread
                    with db._connect() as conn:
                        reservation=conn.execute('SELECT key,value FROM meta WHERE key GLOB ?',(empty.b.PREFIX+'*',)).fetchone()
                    recorded=empty.recorded
                    diagnostics=[]
                    def diagnose(store,choice):
                        if current_thread()!=main_thread():return recorded(store,choice)
                        if case=='late-reserve':
                            with db._connect() as conn:conn.execute('INSERT INTO meta VALUES (?,?)',reservation)
                        result=recorded(store,choice)
                        diagnostics.append(result)
                        if case=='late-receipt':
                            with db._connect() as conn:conn.execute('DELETE FROM meta WHERE key=?',(empty.b.EMPTY+view.operation,))
                        if case=='late-open':snapshot.return_value={key:True}
                        if case=='late-owner':db.remember_account('other')
                        if case=='late-A':
                            rows[name]['device']='external'
                            with db._connect() as conn:
                                conn.execute('UPDATE games SET profile=? WHERE name=?',(empty.c.encode(rows[name]),name))
                        return result
                    original=empty._retire
                    def retire(*a,**kw):
                        result=original(*a,**kw)
                        if case=='ack':raise OSError('lost ACK')
                        return result
                    opened=[]
                    real=Path.open
                    def track(p,*a,**kw):
                        if p==path and case!='drift':opened.append(p)
                        return real(p,*a,**kw)
                    with (patch('tkinter.messagebox.askyesno',side_effect=consent) as ask,
                          patch.object(ProfileDB,'save_games') as writes,patch.object(Path,'open',track),
                          patch.object(empty,'_retire',retire),patch.object(empty,'recorded',diagnose)):
                        button.invoke()
                        settle()
                        ask.assert_called_once()
                        self.assertEqual(db.load_games(),rows)
                        self.assertEqual(live.read_text(),'advanced')
                        if case!='drift':self.assertEqual(empty.r._stamp(path),stamp)
                        ok=case in ('manual','observed')
                        self.assertEqual(any('Interrupción resuelta' in t for t in labels()),ok,labels())
                        with db._connect() as conn:
                            self.assertEqual(empty.b._raw(conn,empty.b.EMPTY+view.operation) is not None,
                                             ok or case=='ack' or case.startswith('late-') and case!='late-receipt')
                            if case=='late-reserve':self.assertEqual(empty.b._raw(conn,reservation[0]),reservation[1])
                        if ok:
                            self.assertEqual(button.cget('text'),'Respaldar ahora')
                            if observed:
                                with patch('vigilancia.time',clock):
                                    for final in (False,True):
                                        clock.monotonic.return_value+=30
                                        tick()
                                        settle()
                                        self.assertIs(db.load_games()[name]['pending_backup'],not final)
                            else:
                                button.invoke()
                                settle()
                            current=db.load_games()
                            self.assertTrue((cache/current[name]['id']).is_file())
                            self.assertEqual(current['Second'],rows['Second'])
                            self.assertEqual(empty.r._stamp(path),stamp)
                        elif case=='ack' or case.startswith('late-'):
                            if case!='ack':self.assertEqual(diagnostics,[True])
                            self.assertTrue(any('No se pudo confirmar el resultado' in t for t in labels()),labels())
                            button.invoke()
                            ask.assert_called_once()
                            self.assertEqual(db.load_games(),rows)
                        self.assertFalse(opened)
                        legacy.assert_not_called()
                        writes.assert_not_called()

    def test_interrupted_backup_button(self):
        from recovery_protocol import local_backup as b,operations
        for case in ('cancel','resume','published','observed','drift','open','ack','queued','corrupt'):
            with self.subTest(case=case),self.monitor_window(case=='observed',True,exact=True,interruption=case) as data:
                snapshot,_,clock,tick,_,labels,key,cache,tmp=data
                root=self.editor_root
                wait_history(root)
                db=ProfileDB()
                name='PrivateGame'
                live=Path(tmp)/'save'/'level'
                games=db.load_games()
                games['Second']['device']='peer'
                db.save_games(games)
                if case=='corrupt':next(cache.iterdir()).write_bytes(b'broken')
                files={p:p.read_bytes() for p in cache.iterdir()}
                view=operations.inspect(db,name)
                if case=='observed':
                    with patch('vigilancia.time',clock):
                        tick()
                        clock.monotonic.return_value+=60
                        tick()
                    wait_history(root)
                button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w.cget('text') in ('Revisar respaldo','Respaldar ahora'))
                def answer(title,text,**kw):
                    self.assertEqual(kw['default'],'no')
                    self.assertIn(name,text)
                    self.assertIn('PG-',text)
                    button.invoke()
                    if case=='open':snapshot.return_value={key:True}
                    if case=='drift':db.remember_account('other')
                    return case!='cancel'
                original=b.backup
                def work(*a,**kw):
                    if case=='queued':
                        with db._connect() as conn:conn.execute('DELETE FROM meta WHERE key GLOB ?',(b.PREFIX+'*',))
                    result=original(*a,**kw)
                    if case=='ack':raise OSError('lost ACK')
                    return result
                with (patch('tkinter.messagebox.askyesno',side_effect=answer) as ask,
                      patch('tkinter.messagebox.showerror') as error,
                      patch.object(ProfileDB,'save_games') as writes,
                      patch.object(b,'backup',side_effect=work)):
                    button.invoke()
                    end=time.monotonic()+5
                    while time.monotonic()<end:
                        root.update()
                        if not any('Verificando respaldos' in t for t in labels()):break
                        time.sleep(.01)
                    wait_history(root)
                    writes.assert_not_called()
                    error.assert_not_called()
                    ask.assert_called_once()
                rows=db.load_games()
                self.assertEqual(rows['Second'],games['Second'])
                self.assertEqual(live.read_text(),'advanced')
                success=case in ('resume','observed','published')
                self.assertEqual(any('Copia recuperada' in t for t in labels()),success,labels())
                if success or case=='ack':
                    self.assertEqual(len(list(cache.iterdir())),1)
                    self.assertEqual((cache/rows[name]['id']).read_bytes(),next(iter(files.values())))
                    self.assertIs(rows[name]['pending_backup'],case=='observed')
                    self.assertIsNone(operations.inspect(db,name).operation)
                else:
                    self.assertEqual(rows,games)
                    self.assertEqual({p:p.read_bytes() for p in cache.iterdir()},files)
                    if case not in ('drift','queued'):self.assertEqual(operations.inspect(db,name),view)

    def local_button_case(self,case):
        from threading import Event
        from unittest.mock import Mock
        from recovery_protocol import local_backup as engine
        from recovery_protocol.session import Session
        import metricas
        sessions=[]
        initialize=Session.__init__
        def capture(session,db):
            initialize(session,db)
            sessions.append(session)
        init=ttk.Button.__init__
        def bind(widget,*args,**kwargs):
            init(widget,*args,**kwargs)
            if kwargs.get('text')=='Reportar fallo':
                invoke=kwargs['command']
                self.report_button=widget
                self.legacy_run=dict(zip(invoke.__code__.co_freevars,invoke.__closure__))['run'].cell_contents
        with patch.object(ttk.Button,'__init__',bind), patch.object(Session,'__init__',capture), self.monitor_window(False,True,both=case=='waiting',exact=True) as data:
            snapshot,automatic,_,tick,_,labels,key,cache,_=data
            root=self.editor_root
            if case=='waiting':
                second=str(Path(data[-1])/'second.exe')
                snapshot.return_value={key:False,second:False}
                tick()
            wait_history(root)
            button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                        and w.cget('text')=='Respaldar ahora')
            peer=ProfileDB()
            rows=peer.load_games()
            if case!='waiting':rows['Second']['device']='peer'
            if case=='stale':rows['PrivateGame']['device']='external'
            peer.save_games(rows)
            cells=dict(zip(self.legacy_run.__code__.co_freevars,self.legacy_run.__closure__))
            if case=='stale':
                button.invoke()
                self.assertIn('PrivateGame',sessions[0].conflicts)
                self.assertEqual(peer.load_games(),rows)
                self.assertFalse(list(cache.iterdir()))
                return
            entered,release=Event(),Event()
            record=Mock()
            real=engine.backup
            def worker(*args,**kwargs):
                entered.set()
                if not release.wait(4):raise TimeoutError()
                result=real(*args,**kwargs)
                if case=='lost':raise OSError('lost ack')
                return result
            with (patch.object(engine,'backup',side_effect=worker) as dispatch,
                  patch.object(Partidas,'backup') as legacy,
                  patch.object(ProfileDB,'save_games') as global_write,
                  patch.object(metricas.Session,'start',return_value=record),
                  patch('tkinter.messagebox.showerror') as dialog):
                try:
                    button.invoke()
                    self.assertTrue(entered.wait(2),labels())
                    button.invoke()
                    if case=='waiting':
                        snapshot.return_value={key:False,second:True}
                        refresh=Mock(wraps=cells['refresh'].cell_contents)
                        cells['refresh'].cell_contents=refresh
                    if case=='open':snapshot.return_value={key:True}
                    tick()
                    self.assertFalse(record.called)
                finally:release.set()
                end=time.monotonic()+5
                while not record.called and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                wait_history(root)
                session=sessions[0]
                name='PrivateGame'
                durable=peer.load_games()
                self.assertEqual(durable['Second'],rows['Second'])
                if case=='open':
                    self.assertIn(name,session.waiting)
                    self.assertEqual(durable,rows)
                    self.assertFalse(list(cache.iterdir()))
                else:
                    self.assertTrue((cache/durable[name]['id']).is_file())
                    self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
                if case in ('ok','waiting'):
                    if case=='waiting':
                        self.assertEqual(session.waiting,{'Second'})
                        refresh.assert_not_called()
                        success='Copia local verificada o sin cambios. '
                        self.assertTrue(any(success in text for text in labels()))
                        snapshot.return_value={key:False,second:False}
                        tick()
                        wait_history(root)
                        self.assertFalse(session.waiting)
                        self.assertIs(peer.load_games()['Second']['pending_backup'],True)
                        self.assertTrue(any(success in text for text in labels()))
                        self.assertTrue(refresh.called)
                    self.assertEqual(session.model[name],durable[name])
                    self.assertEqual(session.before[name],durable[name])
                else:
                    self.assertIn(name,session.conflicts)
                    self.assertEqual(session.model[name],rows[name])
                    button.invoke()
                    tick()
                record.assert_called_once_with('ok' if case in ('ok','waiting') else 'error')
                dispatch.assert_called_once()
                for fn in (legacy,automatic,global_write,dialog):fn.assert_not_called()

            if case=='ok':
                self.legacy_run(lambda:None)
                self.assertEqual(peer.load_games(),durable)
                effect=Mock()
                self.legacy_run(effect)
                effect.assert_not_called()
                with patch('report_ui.open_report') as report:
                    self.report_button.invoke()
                    report.assert_called_once()
                self.assertEqual(peer.load_games(),durable)

    def observed_entry_case(self,case):
        from threading import Event
        from recovery_protocol import local_backup as engine
        init=ttk.Button.__init__
        def cell(fn,key):
            return dict(zip(fn.__code__.co_freevars,fn.__closure__))[key].cell_contents
        def bind(widget,*args,**kwargs):
            init(widget,*args,**kwargs)
            if kwargs.get('text')=='Respaldar ahora':
                action=cell(cell(kwargs['command'],'f'),'action')
                self.start_named=cell(action,'start_local_backup')
        with patch.object(ttk.Button,'__init__',bind),self.monitor_window(True,True,exact=True) as data:
            snapshot,automatic,clock,tick,_,labels,key,cache,_=data
            root=self.editor_root
            tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
            tree.selection_set(tree.get_children()[1])
            root.update()
            wait_history(root)
            name='PrivateGame'
            peer=ProfileDB()
            rows=peer.load_games()
            rows['Second']['device']='peer'
            if case=='stale':rows[name]['pending_backup']=False
            peer.save_games(rows)
            results=[]
            # Exercise the named entry separately while automatic admission is paused.
            sample=tick
            def tick():
                with patch.object(root,'grab_current',return_value=root):sample()
            peer_write=peer.save_games
            start=lambda complete=False:self.start_named(name,results.append,observed_backup=True,complete=complete)
            session=cell(self.start_named,'edit_session')
            release,entered=Event(),Event()
            real=engine.backup
            def worker(*args,**kwargs):
                entered.set()
                if not release.wait(4):raise TimeoutError()
                return real(*args,**kwargs)
            with patch.object(ProfileDB,'save_games') as write,patch.object(engine,'backup',side_effect=worker) as dispatch:
                snapshot.return_value={key:None}
                tick()
                self.assertEqual(start(),'cancel')
                snapshot.return_value={key:False}
                tick()
                self.assertEqual(start(),'cancel')
                clock.monotonic.return_value+=8
                tick()
                dispatch.assert_not_called()
                self.assertEqual(start(True),'cancel')
                self.assertEqual(start(1),'error')
                initial=session.generation[name]
                try:
                    if case=='stale':
                        self.assertEqual(start(),'error')
                        dispatch.assert_not_called()
                    else:
                        self.assertEqual(start(),'pending')
                        self.assertTrue(entered.wait(2))
                        if case=='open':
                            snapshot.return_value={key:True}
                            tick()
                finally:release.set()
                end=time.monotonic()+5
                while case!='stale' and not results and time.monotonic()<end:
                    root.update()
                    time.sleep(.01)
                durable=peer.load_games()
                self.assertEqual(tree.selection(),(tree.get_children()[1],))
                self.assertEqual(durable['Second'],rows['Second'])
                if case not in ('open','stale'):
                    self.assertEqual(results,['ok'])
                    self.assertIs(durable[name]['pending_backup'],True)
                    self.assertEqual(cell(self.start_named,'games')[name],durable[name])
                    self.assertTrue((cache/durable[name]['id']).is_file())
                    self.assertTrue(any(name+' · Respaldo verificado · finalización pendiente' in t for t in labels()))
                    self.assertEqual(session.generation[name],initial+1)
                    if case in ('unknown','reopen','missed'):
                        snapshot.return_value={key:True if case=='reopen' else None}
                        if case=='missed':snapshot.side_effect=OSError()
                        tick()
                        snapshot.side_effect=None
                        snapshot.return_value={key:False}
                        with patch('vigilancia.time.monotonic',side_effect=[10,19]):
                            tick()
                            clock.monotonic.return_value+=9
                            tick()
                        self.assertEqual(start(True),'cancel')
                        self.assertEqual(peer.load_games(),durable)
                    elif case!='ok':
                        if case=='changed':(Path(rows[name]['save'])/'level').write_text('later')
                        if case=='peer':
                            durable[name]['device']='changed'
                            peer_write(durable)
                        finish=engine.complete_observation
                        def complete(*args,**kwargs):
                            result=finish(*args,**kwargs)
                            if case=='ack':raise OSError('lost ack')
                            return result
                        session.waiting.add('Second')
                        self.assertEqual(start(True),'cancel')
                        session.waiting.remove('Second')
                        with patch.object(engine,'complete_observation',side_effect=complete) as final:
                            if case=='busy':
                                with peer._connect() as con:
                                    con.execute('BEGIN EXCLUSIVE')
                                    self.assertEqual(start(True),'error')
                            elif case=='peer':self.assertEqual(start(True),'error')
                            else:
                                self.assertEqual(start(True),'pending')
                                end=time.monotonic()+5
                                while len(results)<2 and time.monotonic()<end:
                                    root.update()
                                    time.sleep(.01)
                                final.assert_called_once()
                        dispatch.assert_called_once()
                        if case=='finish':
                            self.assertEqual(results,['ok','ok'])
                            self.assertEqual(session.generation[name],initial+2)
                            self.assertIs(session.model[name]['pending_backup'],False)
                            self.assertTrue(any('Respaldo verificado y finalizado' in t for t in labels()))
                        else:
                            self.assertIn(name,session.conflicts)
                            self.assertIs(session.model[name]['pending_backup'],True)
                            self.assertNotEqual(start(True),'pending')
                        if case in ('finish','ack'):durable[name]['pending_backup']=False
                        self.assertEqual(peer.load_games(),durable)
                        if case=='finish':
                            snapshot.return_value={key:True}
                            tick()
                            snapshot.return_value={key:False}
                            with patch('vigilancia.time.monotonic',side_effect=[10,19]):
                                tick()
                                clock.monotonic.return_value+=9
                                tick()
                            self.assertIs(peer.load_games()[name]['pending_backup'],True)
                            self.assertEqual(start(True),'cancel')
                            self.assertEqual(start(),'pending')
                            end=time.monotonic()+5
                            while len(results)<3 and time.monotonic()<end:
                                root.update()
                                time.sleep(.01)
                            self.assertEqual(results,['ok']*3)
                            self.assertIs(peer.load_games()[name]['pending_backup'],True)
                else:
                    self.assertEqual(results,[] if case=='stale' else ['error'])
                    self.assertEqual(durable,rows)
                    self.assertFalse(list(cache.iterdir()))
                write.assert_not_called()
                automatic.assert_not_called()

    def monitor_dispatch_case(self,case):
        import metricas
        from unittest.mock import Mock
        from recovery_protocol.dispatch import Dispatcher
        from recovery_protocol import local_backup as engine
        with self.monitor_window(case!='cycles',True,exact=True) as data:
            snapshot,legacy,clock,tick,_,labels,key,cache,_=data
            root=self.editor_root
            tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
            tree.selection_set(tree.get_children()[1])
            root.update()
            wait_history(root)
            peer=ProfileDB()
            rows=peer.load_games()
            rows['Second']['device']='peer'
            peer.save_games(rows)
            phases=[]
            sessions=[]
            submit=Dispatcher.submit
            def dispatch(obj,pool,session,name,*,complete=False,**options):
                sessions.append(session)
                phases.append((name,complete))
                if case in ('reserved','prepared'):pool.submit(release.wait,5)
                return submit(obj,pool,session,name,complete=complete,**options)
            finish=engine.complete_observation
            def complete(*args,**kwargs):
                receipt=finish(*args,**kwargs)
                if case=='ack':raise OSError('lost ack')
                return receipt
            def sample(state=False):
                snapshot.return_value={key:state}
                clock.monotonic.return_value+=9
                with patch('vigilancia.time',clock):tick()
            def phase(final):
                count=len(phases)
                sample()
                self.assertEqual(phases[count:],[('PrivateGame',final)],labels())
                end=time.monotonic()+4
                while time.monotonic()<end:
                    root.update()
                    if not any('Verificando respaldos' in t for t in labels()):break
                    time.sleep(.01)
                current=peer.load_games()
                self.assertEqual(current['Second'],rows['Second'])
                self.assertEqual(tree.selection(),(tree.get_children()[1],))
                self.assertIs(current['PrivateGame']['pending_backup'],not final)
                self.assertTrue((cache/current['PrivateGame']['id']).is_file())
            record=Mock()
            with (patch.object(Dispatcher,'submit',dispatch),patch.object(ProfileDB,'save_games') as write,
                  patch.object(engine,'complete_observation',side_effect=complete),
                  patch.object(metricas.Session,'start',return_value=record)):
                if case=='cycles':sample(True)
                sample()
                self.assertFalse(phases)
                if case in ('reserved','prepared'):
                    from threading import Event
                    release=Event()
                    name='PrivateGame'
                    expected=peer.restore_context(name)
                    for invalid in (0,1,None):
                        with self.assertRaises(ValueError):
                            engine.backup(peer,name,expected=expected,guard=lambda:True,observed=True,fresh_only=invalid)
                    def evidence():
                        with peer._connect() as conn:
                            meta=conn.execute('SELECT key,value FROM meta ORDER BY key').fetchall()
                        return (peer.load_games(),meta,{p:p.read_bytes() for p in cache.iterdir()},
                                (Path(rows[name]['save'])/'level').read_bytes())
                    try:
                        sample()
                        self.assertEqual(phases,[(name,False)])
                        fault=(engine.archive,'_move') if case=='prepared' else (engine,'_write')
                        with patch.object(*fault,side_effect=OSError),self.assertRaises(OSError):
                            engine.backup(peer,name,expected=expected,guard=lambda:True,observed=True)
                        before=evidence()
                        self.assertTrue(any(k.startswith(engine.PREFIX) and case in v for k,v in before[1]))
                    finally:release.set()
                    end=time.monotonic()+4
                    while time.monotonic()<end:
                        root.update()
                        if not any('Verificando respaldos' in t for t in labels()):break
                        time.sleep(.01)
                    self.assertIn(name,sessions[0].conflicts)
                    sample()
                    self.assertEqual(phases,[(name,False)])
                    self.assertEqual(evidence(),before)
                    write.assert_not_called()
                    record.assert_not_called()
                    if case=='prepared':
                        _,outcome=engine.backup(peer,name,expected=expected,guard=lambda:True,observed=True)
                        self.assertEqual(outcome,'reconciled')
                    return
                phase(False)
                record.assert_not_called()
                if case in ('unknown','reopen'):
                    sample(True if case=='reopen' else None)
                    sample()
                    self.assertEqual(len(phases),1)
                    phase(False)
                if case=='waiting':
                    sessions[0].waiting.add('Second')
                    with peer._connect() as con:
                        con.execute('BEGIN EXCLUSIVE')
                        sample()
                        self.assertEqual(len(phases),1)
                    sessions[0].waiting.remove('Second')
                phase(True)
                if case=='ack':
                    self.assertIn('PrivateGame',sessions[0].conflicts)
                    record.assert_called_once_with('error')
                else:record.assert_called_once_with('ok')
                if case=='cycles':
                    sample(True)
                    sample()
                    phase(False)
                    phase(True)
                    self.assertEqual(record.call_count,2)
                count=len(phases)
                sample()
                self.assertEqual(len(phases),count)
                self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
                legacy.assert_not_called()
                write.assert_not_called()

    def test_drive_on_close(self):
        for case in ('yes','no','off','failure','account','offline'):
            with self.subTest(case=case):self.drive_close_case(case)

    def drive_close_case(self,case):
        import drive_folders
        from test_drive_export import Service
        service=Service()
        link=service,dict(permissionId='owner')
        drive_folders.create_root(link,'SavePhoenix',default=True)
        service.entries['root1']=service.entries.pop('created_0')
        service.entries['root1']['id']='root1'
        with self.monitor_window(False,True,exact=True,connected=link,library=True) as data:
            snapshot,legacy,clock,tick,_,labels,key,cache,tmp=data
            root=self.editor_root
            wait_history(root)
            db=ProfileDB()
            rows=db.load_games()
            rows['Second']['device']='peer'
            db.save_games(rows)
            action=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text').startswith('Drive al cerrar'))
            book=next(w for w in descendants(root) if isinstance(w,ttk.Notebook))
            book.select(action.master)
            root.update()
            self.assertTrue(action.winfo_viewable())
            def sample(state=False):
                snapshot.return_value={key:state}
                clock.monotonic.return_value+=9
                with patch('vigilancia.time',clock):tick()
                end=time.monotonic()+6
                while time.monotonic()<end:
                    root.update()
                    if state or not action.instate(['disabled']):return
                    time.sleep(.01)
                self.fail(str(labels())[-550:])
            with patch('tkinter.messagebox.askyesno',return_value=case!='no') as ask,patch.object(ProfileDB,'save_games') as write:
                action.invoke()
                self.assertEqual(ask.call_args.kwargs['default'],'no')
                if case=='off':action.invoke()
                enabled=case not in ('no','off')
                self.assertEqual('drive_on_close' in db.load_games()['PrivateGame'],enabled)
                tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
                tree.selection_set(tree.get_children()[1])
                wait_history(root)
                if case=='offline':
                    next(w for w in descendants(root) if isinstance(w,ttk.Button) and w.cget('text')=='Cerrar sesión').invoke()
                if case=='account':service.account='other'
                if case=='failure':service.get=lambda *a,**k:(_ for _ in ()).throw(OSError())
                sample(True)
                sample()
                sample()
                self.assertFalse(service.payloads)
                sample()
                games=db.load_games()
                g=games['PrivateGame']
                self.assertFalse(g['pending_backup'])
                version=g['id']
                archive=(cache/version).read_bytes()
                self.assertEqual(games['Second'],rows['Second'])
                self.assertEqual((Path(tmp)/'save'/'level').read_text(),'1')
                self.assertEqual(tree.selection(),(tree.get_children()[1],))
                if case=='yes':
                    self.assertIn('PrivateGame · Copia verificada en Drive. '+version,labels())
                    self.assertEqual(list(service.payloads.values()),[archive])
                    tree.selection_set(tree.get_children()[0])
                    wait_history(root)
                    sample(True)
                    (Path(tmp)/'save'/'level').write_text('2')
                    sample()
                    sample()
                    sample()
                    latest=db.load_games()['PrivateGame']['id']
                    self.assertNotEqual(latest,version)
                    self.assertIn('PrivateGame · Copia verificada en Drive. '+latest,labels())
                    self.assertEqual({service.entries[k]['name']:v for k,v in service.payloads.items()},
                                     {version:archive,latest:(cache/latest).read_bytes()})
                    self.assertEqual(db.load_games()['Second'],rows['Second'])
                else:
                    self.assertFalse(service.payloads)
                    if enabled:self.assertTrue(any('Copia en Drive sin confirmar' in t for t in labels()))
                write.assert_not_called()
                legacy.assert_not_called()

    def test_monitor_dispatch_peer(self):
        for case in ('prepared','reserved'):
            with self.subTest(case=case):self.monitor_dispatch_case(case)

    def test_monitor_dispatch(self):
        for case in ('cycles','unknown','reopen','waiting','ack'):
            with self.subTest(case=case):self.monitor_dispatch_case(case)

    def test_observed_entry_completion(self):
        for case in ('finish','changed','peer','busy','ack','unknown','reopen','missed'):
            with self.subTest(case=case):self.observed_entry_case(case)

    def test_observed_entry_ok(self):self.observed_entry_case('ok')
    def test_observed_entry_open(self):self.observed_entry_case('open')
    def test_observed_entry_stale(self):self.observed_entry_case('stale')

    def test_local_button_stale(self):self.local_button_case('stale')
    def test_local_button_waiting(self):self.local_button_case('waiting')
    def test_local_button_success(self):self.local_button_case('ok')
    def test_local_button_lost_ack(self):self.local_button_case('lost')
    def test_local_button_open(self):self.local_button_case('open')

    def test_deferred_view(self):
        with self.monitor_window(False,True) as data:
            snapshot,_,_,tick,_,labels,key,_,_=data
            root=self.editor_root
            wait_history(root)
            tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
            language=next(w for w in descendants(root) if isinstance(w,ttk.Combobox)
                          and tuple(w.cget('values'))==tuple(idiomas.names.values()))
            with ProfileDB()._connect() as conn:
                conn.execute('BEGIN EXCLUSIVE')
                snapshot.return_value={key:True}
                tick()
                with patch.object(sqlite3,'connect',side_effect=sqlite3.OperationalError()) as sql:
                    tree.selection_set(tree.get_children()[1])
                    root.update()
                    language.current(list(idiomas.names).index('en'))
                    language.event_generate('<<ComboboxSelected>>')
                    root.update()
                    sql.assert_not_called()
                    self.assertEqual(tree.selection(),(tree.get_children()[1],))
            snapshot.return_value={key:False}
            tick()
            wait_history(root)
            self.assertEqual(tree.selection(),(tree.get_children()[1],))
            self.assertIn('Second',labels())
            self.assertEqual(idiomas.current,'en')
            self.assertTrue(next(w for w in descendants(root) if isinstance(w,ttk.Notebook)).winfo_manager())

    def test_legacy_toggles(self):
        with self.monitor_window(False,True):
            root=self.editor_root
            wait_history(root)
            tree=next(w for w in descendants(root) if isinstance(w,ttk.Treeview))
            checks=[w for w in descendants(root) if isinstance(w,ttk.Checkbutton)]
            self.assertEqual(len(checks),3)
            with patch.object(ProfileDB,'save_games') as save:
                for name in ('PrivateGame','Second','PrivateGame'):
                    tree.selection_set(tree.get_children()[int(name=='Second')])
                    wait_history(root)
                    for w in checks:
                        before=w.instate(['selected'])
                        w.invoke()
                        self.assertEqual(w.instate(['selected']),before)
                        self.assertTrue(w.instate(['disabled']))
                save.assert_not_called()

    def test_run_waiting_observation(self):
        from unittest.mock import Mock
        init=ttk.Button.__init__
        action=Mock(return_value=None)
        def cells(fn):
            return dict(zip(fn.__code__.co_freevars,fn.__closure__))
        def capture(button,*args,**kwargs):
            init(button,*args,**kwargs)
            if kwargs.get('text')=='Reportar fallo':
                self.action_button=button
                invoke=cells(kwargs['command'])
                invoke['f'].cell_contents=action
                self.run_cells=cells(invoke['run'].cell_contents)
        with patch.object(ttk.Button,'__init__',capture), self.monitor_window(False,True) as data:
            snapshot,_,_,tick,_,labels,key,_,_=data
            snapshot.return_value={key:True}
            peer=ProfileDB()
            rows=peer.load_games()
            waiting=self.run_cells['edit_session'].cell_contents.waiting
            save=Mock()
            refresh=Mock()
            legacy=patch.object(ProfileDB,'save_games',save)
            legacy.start()
            self.addCleanup(legacy.stop)
            self.run_cells['refresh'].cell_contents=refresh
            with peer._connect() as conn:
                conn.execute('BEGIN EXCLUSIVE')
                tick()
                self.assertEqual(waiting,{'PrivateGame'})
                refresh.reset_mock()
                with patch.object(sqlite3,'connect') as sql:
                    self.action_button.invoke()
                    sql.assert_not_called()
                self.assertIn('Detecciones pendientes de guardar. Reintentá en un momento.',labels())
                for fn in (action,save,refresh):fn.assert_not_called()
            tick()
            self.assertFalse(waiting)
            rows['PrivateGame']['pending_backup']=True
            self.assertEqual(peer.load_games(),rows)
            refresh.reset_mock()
            self.action_button.invoke()
            action.assert_called_once()
            for fn in (save,refresh):fn.assert_not_called()
            action.side_effect=lambda:waiting.add('PrivateGame')
            self.action_button.invoke()
            self.assertEqual(action.call_count,2)
            for fn in (save,refresh):fn.assert_not_called()

    def test_close_dialog_reentry(self):
        protocol=tk.Tk.protocol
        cells={}
        def register(root,name=None,func=None):
            if getattr(func,'__name__','')=='close' and name=='WM_DELETE_WINDOW':
                cells.update(zip(func.__code__.co_freevars,func.__closure__))
            return protocol(root,name,func)
        with patch.object(tk.Tk,'protocol',register), self.monitor_window(False,True):
            root=self.editor_root
            def close():
                root.tk.call(root.protocol('WM_DELETE_WINDOW'))
            steps=iter(['cancel','zip_job','active','exit'])
            def dialog(*args):
                step=next(steps)
                if step=='cancel':return None
                if step=='exit':close()
                else:cells[step].cell_contents=True
                return False
            with (patch.object(root,'destroy') as destroy,
                  patch('tkinter.messagebox.askyesnocancel',side_effect=dialog) as prompt,
                  patch('tkinter.messagebox.askyesno',return_value=True) as confirm,
                  patch('tkinter.messagebox.showinfo') as info,
                  patch.object(sqlite3,'connect',side_effect=AssertionError('SQLite during close')) as sql,
                  patch.object(root,'report_callback_exception') as error):
                close()
                close()
                destroy.assert_not_called()
                info.assert_called_once()
                cells['zip_job'].cell_contents=False
                close()
                destroy.assert_not_called()
                self.assertEqual(info.call_count,2)
                close()
                self.assertEqual(prompt.call_count,4)
                confirm.assert_called_once()
                destroy.assert_called_once()
                sql.assert_not_called()
                error.assert_not_called()

    def test_close_unpersisted_observation(self):
        from recovery_protocol.session import Session
        def capture(db):
            self.session=Session(db)
            return self.session
        with patch('recovery_protocol.session.Session',side_effect=capture), self.monitor_window(False,True,True) as data:
            snapshot,backup,_,tick,_,_,key,_,tmp=data
            root=self.editor_root
            def close():
                root.tk.call(root.protocol('WM_DELETE_WINDOW'))
            peer=ProfileDB()
            rows=peer.load_games()
            snapshot.return_value={key:True,str(Path(tmp)/'second.exe'):True}
            with (patch.object(root,'destroy') as destroy,patch.object(root,'iconify') as mini,
                  patch('tkinter.messagebox.askyesnocancel',side_effect=[None,True,False,False,False]),
                  patch('tkinter.messagebox.askyesno',side_effect=[False,True]) as confirm):
                with peer._connect() as conn:
                    conn.execute('BEGIN EXCLUSIVE')
                    tick()
                    self.assertEqual(self.session.waiting,{'PrivateGame','Second'})
                    with patch.object(sqlite3,'connect',side_effect=AssertionError('SQLite during close')) as sql:
                        close()
                        mini.assert_not_called()
                        close()
                        mini.assert_called_once()
                        confirm.assert_not_called()
                        close()
                        destroy.assert_not_called()
                        self.assertEqual(confirm.call_args.kwargs['default'],'no')
                        self.assertIn('PrivateGame, Second\nHay detecciones sin guardar',confirm.call_args.args[1])
                        close()
                        destroy.assert_called_once()
                        sql.assert_not_called()
                        self.assertEqual(self.session.waiting,set(rows))
                self.assertEqual(peer.load_games(),rows)
                tick()
                self.assertFalse(self.session.waiting)
                self.assertTrue(all(g['pending_backup'] for g in peer.load_games().values()))
                close()
                self.assertEqual(destroy.call_count,2)
                self.assertEqual(confirm.call_count,2)
                backup.assert_not_called()

    def test_observe_conflict_does_not_starve_second(self):
        from recovery_protocol.session import Session
        class OrderedWaiting(set):
            def __iter__(self):
                return iter(sorted(super().__iter__()))
        def capture(db):
            self.session=Session(db)
            self.session.waiting=OrderedWaiting()
            return self.session
        with patch('recovery_protocol.session.Session',side_effect=capture), self.monitor_window(False,True,True) as data:
            snapshot,backup,_,tick,_,labels,key,_,tmp=data
            peer=ProfileDB()
            rows=peer.load_games()
            rows['PrivateGame']['device']='External'
            peer.save_games(rows)
            snapshot.return_value={key:True,str(Path(tmp)/'second.exe'):True}
            with patch.object(self.session,'commit',wraps=self.session.commit) as writes:
                tick()
                self.assertEqual([call.args[0] for call in writes.call_args_list],['PrivateGame','Second'])
            self.assertEqual(self.session.waiting,{'PrivateGame'})
            rows['Second']['pending_backup']=True
            self.assertEqual(peer.load_games(),rows)
            self.assertIn('PrivateGame · Error del monitor. Se reintentará.',labels())
            backup.assert_not_called()

    def test_observe_busy_after_close(self):
        with self.monitor_window(False,pair=True) as (snapshot,backup,clock,tick,report,labels,key,cache,tmp):
            peer=ProfileDB()
            rows=peer.load_games()
            rows['Second']['device']='External'
            peer.save_games(rows)
            with patch.object(ProfileDB,'save_games',side_effect=AssertionError('global write')) as bulk:
                with peer._connect() as conn:
                    conn.execute('BEGIN EXCLUSIVE')
                    import sys
                    calls=[]
                    def trace(frame,event,arg):
                        if event=='call' and frame.f_globals is vars(Partidas):
                            calls.append(frame.f_code.co_name)
                    previous=sys.getprofile()
                    try:
                        sys.setprofile(trace)
                        for opened in (True,False):
                            snapshot.return_value={key:opened}
                            start=time.perf_counter()
                            tick()
                            elapsed=time.perf_counter()-start
                            print('open' if opened else 'close',elapsed)
                            self.assertLess(elapsed,.4)
                    finally:
                        sys.setprofile(previous)
                    self.assertEqual(calls.count('monitor_frame_tick'),2)
                    self.assertFalse(set(calls)&{'monitor_history','refresh','show_monitor',
                                                'upload_in_background','transfer_zip','prepare_pending'})
                    backup.assert_not_called()
                self.assertEqual(peer.load_games(),rows)
                tick()
                rows['PrivateGame']['pending_backup']=True
                self.assertEqual(peer.load_games(),rows)
                bulk.assert_not_called()
                backup.assert_not_called()

    def test_add_only_target(self):
        import arcade
        with self.monitor_window(False,pair=True) as (*_,tmp):
            root=self.editor_root
            peer=ProfileDB()
            def button(parent,text):
                return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w.cget('text')==text)
            def interact(win):
                try:
                    next(w for w in descendants(win) if type(w) is ttk.Entry).insert(0,title)
                    button(win,'+ Carpeta').invoke()
                    button(win,'Guardar configuración').invoke()
                finally:
                    if win.winfo_exists():win.destroy()
            choose=arcade.GameLibrary.choose
            with patch.object(root,'wait_window',side_effect=interact), patch('arcade.msg.showerror') as error, \
                    patch.object(arcade.GameLibrary,'choose',autospec=True,side_effect=choose) as picked:
                for title in ('C','Duplicate'):
                    save=Path(tmp)/title
                    save.mkdir()
                    rows=peer.load_games()
                    rows['Second']['device']='External'
                    if title=='Duplicate':
                        rows[title]=dict(save=str(Path(tmp)/'peer'),cloud=str(Path(tmp)/'peer-cache'),mode='manual')
                    peer.save_games(rows)
                    with patch('arcade.fd.askdirectory',return_value=str(save)), \
                            patch.object(ProfileDB,'save_games',side_effect=AssertionError('global write')) as global_save:
                        button(root,'Agregar').invoke()
                        global_save.assert_not_called()
                    current=peer.load_games()
                    if title=='C':
                        error.assert_not_called()
                        self.assertEqual(current.pop('C')['save'],str(save))
                    else:
                        error.assert_called_once()
                    self.assertEqual(current,rows)
                    picker=picked.call_args.args[0]
                    self.assertEqual(picker.get(),'C')
                    self.assertNotIn('Duplicate',picker.games)

    def test_edit_only_target(self):
        with self.monitor_window(False,pair=True) as (_,_,_,_,_,labels,*_):
            root=self.editor_root
            peer=ProfileDB()
            def button(parent,text):
                return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w.cget('text')==text)
            seen=[]
            def interact(win):
                try:
                    field=next(w for w in descendants(win) if isinstance(w,(tk.Entry,ttk.Entry))
                               and w.get() in ('Initial','Edited'))
                    seen.append(field.get())
                    field.delete(0,'end')
                    field.insert(0,'Edited' if len(seen)==1 else 'Stale')
                    button(win,'Guardar configuración').invoke()
                finally:
                    if win.winfo_exists():win.destroy()
            with patch.object(root,'wait_window',side_effect=interact), patch('arcade.msg.showerror') as error:
                for target in ('Second','PrivateGame'):
                    rows=peer.load_games()
                    rows[target]['device']='External'
                    peer.save_games(rows)
                    with patch.object(ProfileDB,'save_games',side_effect=AssertionError('global write')):
                        button(root,'Configurar juego').invoke()
                    if target=='Second':
                        error.assert_not_called()
                        self.assertEqual(peer.load_games()['PrivateGame']['device'],'Edited')
                    else:
                        error.assert_called_once()
                        self.assertEqual(peer.load_games(),rows)
                    self.assertEqual(peer.load_games()['Second']['device'],'External')
                self.assertEqual(seen,['Initial','Edited'])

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
        self.footer_case(True)

    def test_backup_footer_without_executable(self):
        self.footer_case(False)

    def footer_case(self,configured):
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
        exe=home/'demo.exe'
        exe.touch()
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
              patch.object(Partidas,'monitor_supported',return_value=True),
              patch('vigilancia.snapshot',return_value={str(exe):False}),
              patch('tkinter.messagebox.askokcancel',return_value=True),
              patch('tkinter.messagebox.showerror') as error):
            profile=dict(save=str(save),cloud=str(cache),mode='manual',on_exit=False,
                         device='fixture',game_key='a'*64)
            if configured:profile['exe']=str(exe)
            else:Partidas.backup(profile)  # existing history for the no-exe restore check
            ProfileDB().save_games({'Demo':profile})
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
                deadline=time.monotonic()+4
                while controls['Respaldar ahora'].instate(['disabled']):
                    if time.monotonic()>deadline:self.fail('backup timed out')
                    root.update()
                    time.sleep(.01)
                wait_history(root)
                expected_status=('Copia local verificada o sin cambios. ' if configured else
                                 'El juego está abierto o no se pudo comprobar su estado. Cerralo antes de continuar.')
                status=next(w for w in descendants(root) if isinstance(w,ttk.Label)
                            and w.cget('text')==idiomas.tr(expected_status))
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
                        if not configured:self.assertIn(closed,confirm.call_args.args[1])
            error.assert_not_called()
