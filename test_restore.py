"""Regression checks for ordinary saves, restore interruptions and Windows launch."""
import json
from test_main_window import wait_history
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Partidas import recovery_plan, recover_pending, backup, candidate, paths, prepare_to_play, restore, restore_marker


class RestoreSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save = self.root / 'Partidas ñ'
        self.copies = self.root / 'Copias'
        self.save.mkdir()
        self.copies.mkdir()
        self.slot = self.save / 'slot.sav'
        self.profile = dict(save=str(self.save), cloud=str(self.copies), auto=True)
        self.slot.write_bytes(b'Level 1')
        backup(self.profile)
        self.level1 = self.copies / self.profile['id']
        self.slot.write_bytes(b'Level 2')
        backup(self.profile)
        self.level2 = self.copies / self.profile['id']

    def test_alternate_after_guard(self):
        self.alternate_after_guard(False)

    def test_alternate_after_precommit(self):
        self.alternate_after_guard(True)

    def alternate_after_guard(self,reviewed):
        from ubicaciones import journal, roots
        alt=journal(roots(self.profile))
        raw=json.dumps(dict(token='a'*16,present=[True]))
        before=self.profile.copy()
        calls=[]
        def guard():
            calls.append(1)
            if len(calls)==2:alt.write_text(raw)
        with self.assertRaises(ValueError):
            restore(self.profile,self.level1,manual=True,require_closed=guard,
                    precommit=(lambda:None) if reviewed else None)
        self.assertEqual(len(calls),2)
        self.assertEqual(self.profile,before)
        self.assertEqual(self.slot.read_bytes(),b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())
        self.assertEqual(alt.read_text(),raw)

    def test_alternate_between_moves(self):
        from ubicaciones import journal, roots
        alt=journal(roots(self.profile))
        before=self.profile.copy()
        rename=Path.rename
        moved=[]
        def inject(src,dst):
            rename(src,dst)
            if src==self.save:
                moved.append(dst)
                alt.write_text(json.dumps(dict(token='a'*16,present=[True])))
        with patch.object(Path,'rename',inject),self.assertRaises(ValueError):
            restore(self.profile,self.level1,manual=True)
        self.assertEqual(self.profile,before)
        self.assertFalse(self.save.exists())
        self.assertEqual((moved[0]/self.slot.name).read_bytes(),b'Level 2')
        self.assertTrue(alt.exists())
        self.assertTrue(restore_marker(self.save).exists())
        with self.assertRaises(ValueError):recovery_plan(self.profile)
        alt.unlink()
        recover_pending(self.profile,recovery_plan(self.profile),lambda:None)
        self.assertEqual(self.slot.read_bytes(),b'Level 2')

    def test_marker_during_backup(self):
        before=self.profile.copy()
        self.slot.write_bytes(b'new')
        marker=restore_marker(self.save)
        def guard():marker.write_text('{}')
        with self.assertRaises(ValueError):backup(self.profile,guard=guard)
        self.assertEqual(self.profile,before)
        self.assertEqual(set(self.copies.iterdir()),{self.level1,self.level2})
        self.assertTrue(marker.exists())

    def test_manual_restore_keeps_local_choice_until_a_new_save(self):
        old = restore(self.profile, self.level1, manual=True)
        profile = json.loads(json.dumps(self.profile))
        self.assertIsNone(candidate(profile))
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        self.assertEqual((old / self.slot.name).read_bytes(), b'Level 2')
        backup(profile)  # No game progress: do not lift the manual choice.
        self.assertIsNone(candidate(profile))
        self.assertTrue(profile['manual_restore'])
        self.slot.write_bytes(b'An alternate route from level 1')
        backup(profile)
        self.assertNotIn('manual_restore', profile)
        self.assertEqual(len(list(self.copies.glob('*.zip'))), 3)
        self.assertEqual((old / self.slot.name).read_bytes(), b'Level 2')
        self.assertTrue(self.level2.is_file())

    def hard_exit_during_restore(self, phase):
        # No real saves: a child process stops abruptly after an ordinary rename.
        program = """
import json, os, sys
from pathlib import Path
from unittest.mock import patch
from Partidas import restore
profile, snapshot, phase = json.loads(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
target = Path(profile['save'])
rename = Path.rename
def interrupted(self, dst):
    result = rename(self, dst)
    if (phase == 'after-old' and self == target) or (phase == 'after-new' and Path(dst) == target):
        os._exit(42)
    return result
with patch.object(Path, 'rename', interrupted):
    restore(profile, snapshot, manual=True)
"""
        result = subprocess.run(
            [sys.executable, '-c', program, json.dumps(self.profile), str(self.level1), phase],
            cwd=Path(__file__).resolve().parent, timeout=30, check=False)
        self.assertEqual(result.returncode, 42)
        self.assertTrue(restore_marker(self.save).is_file())

    def test_hard_exit_after_original_move_recovers_previous_version(self):
        self.hard_exit_during_restore('after-old')
        self.assertFalse(self.save.exists())
        with self.assertRaises(ValueError):paths(self.profile)
        recover_pending(self.profile,recovery_plan(self.profile),lambda:None)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())
        paths(self.profile)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')

    def test_hard_exit_after_new_move_keeps_both_complete_versions(self):
        self.hard_exit_during_restore('after-new')
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        with self.assertRaises(ValueError):paths(self.profile)
        recover_pending(self.profile,recovery_plan(self.profile),lambda:None)
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        previous = list(self.root.glob(self.save.name+'.previa-*'))
        self.assertEqual(len(previous), 1)
        self.assertEqual((previous[0] / self.slot.name).read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())

    def test_previous_folder_in_use_cannot_be_moved(self):
        import Partidas as app
        old=self.save.with_name(self.save.name+'.previa-deadbeef')
        marker=app.write_restore_marker(self.save,old)
        self.save.rename(old)
        other=dict(save=str(old),cloud=str(self.root/'other'))
        with self.assertRaises(ValueError):recovery_plan(self.profile,[other])
        self.assertTrue(marker.exists())
        self.assertEqual((old/self.slot.name).read_bytes(),b'Level 2')
        self.assertFalse(self.save.exists())

    def test_ordinary_rename_failure_recovers_original_before_returning(self):
        rename = Path.rename
        def fail(self, dst):
            if self.name.startswith('.savephoenix-stage-'):
                raise PermissionError('Simulated directory lock')
            return rename(self, dst)
        with patch.object(Path, 'rename', fail):
            with self.assertRaises(PermissionError):
                restore(self.profile, self.level1, manual=True)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())
        self.assertNotIn('manual_restore', self.profile)

    def test_known_new_version_still_restores_automatically(self):
        peer = self.root / 'Legion Go'
        peer.mkdir()
        profile = dict(save=str(peer), cloud=str(self.copies), auto=True)
        self.assertEqual(candidate(profile), self.level2)
        restore(profile, candidate(profile))
        self.assertIsNone(candidate(profile))
        self.assertEqual((peer/'slot.sav').read_bytes(), b'Level 2')

    def test_unavailable_drive_requires_consent_and_never_replaces_local(self):
        # The selected profile points to cached copies but Drive isn't connected.
        restore(self.profile,self.level1)
        self.profile['account']='testing-account'
        def unexpected_sync():
            raise AssertionError('An unavailable connection must not sync')
        self.assertIsNone(prepare_to_play(self.profile,None,unexpected_sync,lambda:False))
        self.assertEqual(prepare_to_play(self.profile,None,unexpected_sync,lambda:True),'offline')
        self.assertEqual(self.slot.read_bytes(),b'Level 1')

    def test_unavailable_drive_does_not_silently_start_an_empty_game(self):
        self.profile['account']='testing-account'
        self.slot.unlink()
        with self.assertRaises(ValueError):
            prepare_to_play(self.profile,None,lambda:None,lambda:True)



class RestoreWindow(unittest.TestCase):
    def select(self,index=0):
        self.listing.selection_set(index)
        self.listing.event_generate('<<ListboxSelect>>')
        self.root.update()

    def late_swap(self,action):
        import Partidas as app
        import shutil,time
        if action=='legacy':self.g.update(category='documents',on_exit=False)
        replacement=self.home/'replacement'
        replacement.mkdir()
        self.slot.write_bytes(b'unreviewed')
        other=dict(self.g,cloud=str(replacement))
        backup(other)
        self.slot.write_bytes(b'two')
        if action=='apply':
            backup(self.g.copy())
            self.slot.write_bytes(b'one')
        if action=='branch':
            backup({k:v for k,v in self.g.items() if k not in ('id','base')})
        before=self.slot.read_bytes()
        self.open_app()
        self.select()
        self.ask.return_value=True
        target=self.home/'usb'
        target.mkdir()
        operation='portable_zip' if action.startswith('export') else 'restore'
        real=getattr(app,operation)
        calls=[]
        def replace(p):
            tmp=p.with_suffix('.new')
            shutil.copyfile(replacement/other['id'],tmp)
            tmp.replace(p)
            calls.append(p)
        def swap(g,p,*args,**kwargs):
            if action=='descriptor':
                import zipfile
                opening=zipfile.ZipFile
                def redirect(path,*a,**kw):
                    if path==p:
                        calls.append(p)
                        path=replacement/other['id']
                    return opening(path,*a,**kw)
                with patch.object(zipfile,'ZipFile',redirect):
                    return real(g,p,*args,**kwargs)
            if action=='export_stage':
                import intercambio
                publish=intercambio.copy_missing
                def late_publish(*a,**kw):
                    replace(p)
                    return publish(*a,**kw)
                with patch.object(intercambio,'copy_missing',late_publish):
                    return real(g,p,*args,**kwargs)
            if action=='stage':
                copy=shutil.copyfileobj
                def late(*a,**kw):
                    copy(*a,**kw)
                    replace(p)
                with patch.object(shutil,'copyfileobj',late):
                    return real(g,p,*args,**kwargs)
            replace(p)
            return real(g,p,*args,**kwargs)
        label={'apply':'Aplicar versión nueva','branch':'Restaurar esta rama',
               'export':'Exportar respaldo','export_stage':'Exportar respaldo'}.get(action,'Restaurar versión seleccionada')
        with patch.object(app,operation,swap),patch('tkinter.filedialog.askdirectory',return_value=str(target)):
            self.buttons[label].invoke()
            deadline=time.monotonic()+4
            while self.buttons['Agregar'].instate(['disabled']) and time.monotonic()<deadline:
                self.root.update()
                time.sleep(.005)
        self.assertEqual(len(calls),1)
        self.assertEqual(self.slot.read_bytes(),before)
        self.assertEqual(list(target.iterdir()),[])
        self.assertFalse(list(self.home.glob('Demo.previa-*')))
        self.assertFalse(app.recovery_pending(self.g))
        self.write.assert_not_called()

    def test_pin_restore(self):self.late_swap('restore')
    def test_pin_export(self):self.late_swap('export')
    def test_pin_apply(self):self.late_swap('apply')
    def test_pin_branch(self):self.late_swap('branch')
    def test_pin_stage(self):self.late_swap('stage')

    def test_pin_legacy(self):self.late_swap('legacy')
    def test_pin_descriptor(self):self.late_swap('descriptor')
    def test_pin_export_stage(self):self.late_swap('export_stage')

    def test_pin_sync_replaces_branch(self):
        import shutil
        mirror=self.home/'mirror'
        mirror.mkdir()
        self.g['mirror']=str(mirror)
        branch={k:v for k,v in self.g.items() if k not in ('base','id')}
        backup(branch)
        self.open_app()
        self.select()
        self.ask.return_value=True
        def exchange(*args,**kwargs):
            # Keep the names and both graph heads, but swap their contents.
            first=self.cache/self.g['id']
            second=self.cache/branch['id']
            tmp=mirror/'temp'
            shutil.copyfile(first,tmp)
            shutil.copyfile(second,first)
            tmp.replace(second)
        self.sync.side_effect=exchange
        with patch('Partidas.resolve') as resolve:
            self.buttons['Restaurar esta rama'].invoke()
            resolve.assert_not_called()
        self.sync.assert_called_once()
        self.write.assert_not_called()
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.assertFalse(list(self.home.glob('Demo.previa-*')))

    def test_pin_selection_changed_back(self):
        backup(self.g.copy())
        self.open_app()
        self.select()
        def switch(*args,**kw):
            for i in (1,0):
                self.listing.selection_clear(0,'end')
                self.select(i)
            return True
        self.ask.side_effect=switch
        self.buttons['Restaurar versión seleccionada'].invoke()
        self.ask.assert_called_once()
        self.unchanged()

    def test_retry_inventory(self):
        import idiomas
        from tkinter import ttk
        from test_main_window import descendants
        with patch('Partidas.local_inventory',side_effect=OSError):
            self.open_app()
            retry=self.buttons['Reintentar lectura']
            language=next(w for w in descendants(self.root) if isinstance(w,ttk.Combobox))
            for i in range(len(idiomas.names)):
                language.current(i)
                language.event_generate('<<ComboboxSelected>>')
                wait_history(self.root)
                self.assertEqual(retry['text'],idiomas.tr('Reintentar lectura'))
                self.assertTrue(retry.winfo_viewable())
                self.assertGreaterEqual(retry.winfo_width(),retry.winfo_reqwidth())
        restore=self.buttons['Restaurar versión seleccionada']
        export=self.buttons['Exportar respaldo']
        self.assertTrue(restore.instate(['disabled']) and export.instate(['disabled']))
        for event in ('<Enter>','<ButtonPress-1>','<ButtonRelease-1>'):
            retry.event_generate(event,x=retry.winfo_width()//2,y=retry.winfo_height()//2)
        wait_history(self.root)
        self.assertFalse(retry.winfo_viewable())
        self.assertEqual(self.listing.size(),1)
        self.assertTrue(restore.instate(['disabled']) and export.instate(['disabled']))
        self.select()
        self.assertFalse(restore.instate(['disabled']) or export.instate(['disabled']))
        self.unchanged()

    def setUp(self):
        import gc
        import tkinter as tk
        from tkinter import ttk
        import perfil_db
        import Partidas as app
        from test_main_window import descendants
        try:self.root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        def dispose():
            for timer in self.root.tk.call('after','info'):
                self.root.after_cancel(timer)
            self.root.destroy()
        self.addCleanup(dispose)
        home=Path(tmp.name)
        self.save=home/'Demo'
        self.cache=home/'History'
        self.exe=home/'Game.exe'
        self.exe.touch()
        self.save.mkdir()
        self.cache.mkdir()
        self.slot=self.save/'level.sav'
        self.slot.write_bytes(b'one')
        self.g=dict(save=str(self.save),cloud=str(self.cache),game_key=app.digest(b'Demo'),mode='manual')
        backup(self.g)
        self.slot.write_bytes(b'two')
        self.home=home
        self.ask=self.enterContext(patch('tkinter.messagebox.askyesno',return_value=False))
        self.error=self.enterContext(patch('tkinter.messagebox.showerror'))
        self.sync=self.enterContext(patch('intercambio.exchange'))
        self.states={str(self.exe):False}
        self.enterContext(patch('idiomas.settings',home/'language'))
        self.enterContext(patch('vigilancia.snapshot',side_effect=lambda paths:self.states.copy()))
        for ctx in (patch.dict(os.environ,LOCALAPPDATA=str(home),HOME=str(home)),
                    patch.object(Path,'home',return_value=home),patch('idiomas.current','es'),
                    patch.object(tk,'Tk',return_value=self.root),patch.object(self.root,'mainloop'),
                    patch('nube.credentials_path',return_value=home/'absent'),
                    patch.object(app,'monitor_supported',return_value=True)):
            self.enterContext(ctx)
        def open_app():
            db=perfil_db.ProfileDB()
            db.save_games({'Demo':self.g})
            db.close()
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            wait_history(self.root)
            self.buttons={w.cget('text'):w for w in descendants(self.root) if isinstance(w,ttk.Button)}
            self.listing=next(w for w in descendants(self.root) if isinstance(w,tk.Listbox))
            self.write=self.enterContext(patch.object(perfil_db.ProfileDB,'save_games'))
            self.initial={p:p.read_bytes() for p in self.cache.rglob('*.zip')}
        self.open_app=open_app

    def unchanged(self):
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.assertEqual({p:p.read_bytes() for p in self.cache.rglob('*.zip')},self.initial)
        self.assertFalse(list(self.home.glob('Demo.previa-*')))
        self.sync.assert_not_called()
        self.write.assert_not_called()

    def test_history_cancel_then_confirm_without_executable(self):
        self.open_app()
        self.select()
        button=self.buttons['Restaurar versión seleccionada']
        button.invoke()
        self.ask.assert_called_once()
        self.assertIn('juego está cerrado',self.ask.call_args.args[1])
        self.unchanged()
        self.ask.return_value=True
        button.invoke()
        self.assertEqual(self.ask.call_count,2)
        self.assertEqual(self.slot.read_bytes(),b'one')
        self.assertEqual(next(self.home.glob('Demo.previa-*/level.sav')).read_bytes(),b'two')
        self.error.assert_not_called()

    def test_history_open_unknown_and_reopened(self):
        self.g['exe']=str(self.exe)
        self.open_app()
        for state in (True,None):
            # The game can open after the last closed sample, before the click.
            self.states[str(self.exe)]=False
            self.tick()
            self.states[str(self.exe)]=state
            self.select()
            self.buttons['Restaurar versión seleccionada'].invoke()
            self.assertEqual(self.slot.read_bytes(),b'two')
        self.ask.assert_not_called()
        self.assertEqual(self.error.call_count,2)
        self.states[str(self.exe)]=False
        self.tick()
        self.select()
        def reopen(*args,**kwargs):
            self.states[str(self.exe)]=True
            return True
        self.ask.side_effect=reopen
        self.buttons['Restaurar versión seleccionada'].invoke()
        self.assertEqual(self.error.call_count,3)
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.sync.assert_not_called()

    def test_ready_cancel_and_confirm_once(self):
        backup(self.g)
        self.slot.write_bytes(b'three')
        backup(self.g.copy())
        self.slot.write_bytes(b'two')
        self.open_app()
        apply=self.buttons['Aplicar versión nueva']
        self.assertTrue(apply.winfo_ismapped())
        apply.invoke()
        self.unchanged()
        self.ask.return_value=True
        apply.invoke()
        self.assertEqual(self.ask.call_count,2)
        self.assertEqual(self.slot.read_bytes(),b'three')
        self.error.assert_not_called()

    def test_auto_without_executable_never_syncs_or_installs(self):
        profile=dict(self.g,auto=True)
        with self.assertRaises(ValueError):
            prepare_to_play(profile,None,self.sync,lambda:True,lambda:None)
        self.sync.assert_not_called()
        self.assertEqual(self.slot.read_bytes(),b'two')

    def test_configured_executable_missing_cannot_fall_back_to_prompt(self):
        self.g['exe']=str(self.exe)
        self.open_app()
        self.exe.unlink()
        self.select()
        self.buttons['Restaurar versión seleccionada'].invoke()
        self.error.assert_called_once()
        self.ask.assert_not_called()
        self.assertEqual(self.slot.read_bytes(),b'two')

    def test_branch_restores_without_join(self):
        import Partidas as app
        from perfil_db import ProfileDB
        other={k:v for k,v in self.g.items() if k not in ('base','id')}
        backup(other)
        self.open_app()
        self.select()
        self.ask.return_value=True
        with patch.object(app,'backup',side_effect=AssertionError('implicit merge')):
            self.buttons['Restaurar esta rama'].invoke()
        self.error.assert_not_called()
        profile=ProfileDB().load_games()['Demo']
        self.assertTrue(profile['manual_restore'])
        self.assertEqual(profile['base'],app.local_files(profile))
        self.assertEqual(app.info(self.cache/profile['id'])['files'],profile['base'])
        self.assertEqual(len(app.graph(profile)[0]),2)
        self.assertEqual({p:p.read_bytes() for p in self.cache.glob('*.zip')},self.initial)
        self.write.assert_not_called()

    def test_conflict_cancel_before_sync(self):
        other={k:v for k,v in self.g.items() if k not in ('base','id')}
        backup(other)
        self.g['mirror']=str(self.home/'mirror')
        (self.home/'mirror').mkdir()
        self.open_app()
        self.select()
        self.buttons['Restaurar esta rama'].invoke()
        self.ask.assert_called_once()
        self.assertIn('juego está cerrado',self.ask.call_args.args[1])
        self.unchanged()

    def test_trial_cancel_and_rollback_single_question(self):
        import Partidas as app
        self.slot.write_bytes(b'one')
        app.begin_trial(self.g)
        self.slot.write_bytes(b'two')
        self.open_app()
        trial=self.buttons['Terminar prueba · volver o conservar']
        with patch('tkinter.messagebox.askyesnocancel',side_effect=[None,True]) as question:
            trial.invoke()
            self.unchanged()
            trial.invoke()
            self.assertEqual(question.call_count,2)
            self.assertIn('juego cerrado',question.call_args.args[1])
        self.ask.assert_not_called()
        self.error.assert_not_called()
        self.assertEqual(self.slot.read_bytes(),b'one')


    def interrupted(self):
        import Partidas as app
        old=self.save.with_name('Demo.previa-01234567')
        marker=app.write_restore_marker(self.save,old)
        self.save.rename(old)
        return old,marker

    def wait_rescue(self, condition):
        import time
        limit=time.monotonic()+6
        while time.monotonic()<limit:
            self.root.update()
            if condition():return
            time.sleep(.01)
        self.fail(str(self.error.call_args))

    def rescue_dialog(self,*extras):
        import tkinter as tk
        from tkinter import ttk
        from test_main_window import descendants
        from idiomas import tr
        self.dest=self.home/'output'
        self.dest.mkdir(exist_ok=True)
        self.buttons['Revisar recuperación'].invoke()
        self.root.update()
        self.win=next(w for w in self.root.winfo_children() if isinstance(w,tk.Toplevel) and w.title()==tr('Revisar recuperación'))
        self.widgets=list(descendants(self.win))
        self.view=next(w for w in self.widgets if isinstance(w,tk.Text))
        self.tools={w.cget('text'):w for w in self.widgets if isinstance(w,ttk.Button)}
        self.action=self.tools[tr('Revisar archivos')]
        self.cancel=self.tools[tr('Cancelar')]
        with patch('tkinter.filedialog.askdirectory',return_value=str(self.dest)):
            self.tools[tr('Elegir destino local')].invoke()
        for extra in extras:
            with patch('tkinter.filedialog.askdirectory',return_value=str(extra)):
                self.tools[tr('+ Carpeta')].invoke()
        for w in self.tools.values():
            self.assertTrue(w.winfo_viewable())
            self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),self.win.winfo_rootx()+self.win.winfo_width())

    def review_rescue(self,*extras):
        from idiomas import tr
        self.rescue_dialog(*extras)
        self.action.invoke()
        self.wait_rescue(lambda:self.action.cget('text')==tr('Guardar copia de rescate'))
        self.assertIn(str(self.dest),self.view.get('1.0','end'))

    def finish_rescue(self):
        from idiomas import tr
        self.ask.return_value=True
        self.action.invoke()
        self.wait_rescue(lambda:self.cancel.cget('text')==tr('Cerrar'))
        self.cancel.invoke()
        wait_history(self.root)

    def test_rescue_multiroot_cancel_and_copy(self):
        import Partidas as app
        from perfil_db import ProfileDB
        from ubicaciones import journal
        extra=self.home/'absent'/'Alpha'
        self.g['locations']=[dict(path=str(p),kind='folder') for p in (self.save,extra)]
        marker=journal([(self.save,'folder'),(extra,'folder')])
        marker.write_bytes(b'corrupt legacy alias')
        old=self.home/'Demo.previa-01234567'
        displaced=self.home/'Demo.interrumpida-0123456789'
        for p in (old,displaced):
            p.mkdir()
            (p/'slot').write_bytes(p.name.encode())
        self.open_app()
        db=ProfileDB()
        before=db.path.read_bytes()
        self.review_rescue(old,displaced)
        text=self.view.get('1.0','end')
        for v in ['Faltante','Desplazada','Previa',str(extra),str(old),str(displaced)]:self.assertIn(v,text)
        self.action.invoke()
        self.assertEqual(self.ask.call_args.kwargs['default'],'no')
        self.assertFalse(list(self.dest.iterdir()))
        self.finish_rescue()
        self.assertEqual(sorted(p.read_bytes() for p in self.dest.rglob('slot')),sorted([old.name.encode(),displaced.name.encode()]))
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.assertEqual(db.path.read_bytes(),before)
        self.assertEqual(marker.read_bytes(),b'corrupt legacy alias')
        self.assertTrue(app.recovery_pending(self.g))
        self.assertFalse(extra.exists())
        self.sync.assert_not_called()
        self.write.assert_not_called()

    def test_rescue_frozen_final_check(self):
        import rescate_local as local, threading
        old,marker=self.interrupted()
        self.open_app()
        self.review_rescue(old)
        start=threading.Event()
        release=threading.Event()
        publish=local._publish
        def paused(*args):
            start.set()
            if not release.wait(4):raise RuntimeError()
            publish(*args)
        with patch.object(local,'_publish',paused):
            self.ask.return_value=True
            self.action.invoke()
            try:
                self.wait_rescue(start.is_set)
                self.assertTrue(self.cancel.instate(['disabled']))
                self.assertTrue(any('ya no se puede cancelar' in str(w.cget('text'))
                                    for w in self.widgets if 'text' in w.keys()))
                self.win.tk.call(self.win.protocol('WM_DELETE_WINDOW'))
                self.assertTrue(self.win.winfo_exists())
            finally:release.set()
            self.wait_rescue(lambda:self.cancel.cget('text')=='Cerrar')
        self.cancel.invoke()
        self.assertEqual(next(self.dest.rglob('level.sav')).read_bytes(),b'two')
        self.assertTrue(old.exists() and marker.exists())

    def test_rescue_cancel_busy(self):
        import rescate_local as local,threading
        old,marker=self.interrupted()
        self.open_app()
        self.rescue_dialog(old)
        started=threading.Event()
        release=threading.Event()
        orig=local.preview
        def slow(*a,**kw):
            started.set()
            release.wait(3)
            return orig(*a,**kw)
        with patch.object(local,'preview',slow):
            self.action.invoke()
            self.wait_rescue(started.is_set)
            self.assertTrue(self.action.instate(['disabled']))
            self.cancel.invoke()
            release.set()
            self.wait_rescue(lambda:not self.win.winfo_exists())
        self.assertTrue(old.exists() and marker.exists())
        self.assertFalse(list(self.dest.iterdir()))

    def test_rescue_retry_and_unverified(self):
        import rescate_local as local
        old,marker=self.interrupted()
        self.open_app()
        self.rescue_dialog()
        self.action.invoke()
        self.wait_rescue(lambda:self.error.called)
        with patch('tkinter.filedialog.askdirectory',return_value=str(old)):
            self.tools['+ Carpeta'].invoke()
        self.action.invoke()
        self.wait_rescue(lambda:self.action.cget('text')=='Guardar copia de rescate')
        publish=local._publish
        def change(stage,path):
            publish(stage,path)
            (path/'extra').touch()
        with patch.object(local,'_publish',change):
            self.ask.return_value=True
            self.action.invoke()
            self.wait_rescue(lambda:self.cancel.cget('text')=='Cerrar')
        self.assertIn(str(next(self.dest.iterdir())),self.view.get('1.0','end'))
        self.assertTrue(any('Salida sin verificar' in str(w.cget('text')) for w in self.widgets if 'text' in w.keys()))
        self.cancel.invoke()
        self.assertTrue(old.exists() and marker.exists())

    def test_rescue_after_unlink_error(self):
        import Partidas as app
        from perfil_db import ProfileDB
        self.open_app()
        self.select()
        self.ask.return_value=True
        marker=app.restore_marker(self.save)
        unlink=Path.unlink
        def fail(path,*args,**kwargs):
            if path==marker:raise PermissionError()
            return unlink(path,*args,**kwargs)
        with patch.object(Path,'unlink',fail):
            self.buttons['Restaurar versión seleccionada'].invoke()
        self.error.assert_called_once()
        self.assertTrue(marker.exists())
        self.assertEqual(self.slot.read_bytes(),b'one')
        self.assertTrue(ProfileDB().load_games()['Demo']['manual_restore'])
        self.slot.write_bytes(b'later')
        wait_history(self.root)
        self.assertTrue(self.buttons['Respaldar ahora'].instate(['disabled']))
        self.ask.return_value=False
        self.review_rescue()
        self.finish_rescue()
        self.assertTrue(marker.exists())
        self.assertEqual(next(self.dest.rglob('level.sav')).read_bytes(),b'later')
        self.assertEqual(self.slot.read_bytes(),b'later')
        self.assertEqual(next(self.home.glob('Demo.previa-*/level.sav')).read_bytes(),b'two')
        self.write.assert_not_called()

    def test_review_keeps_external_progress(self):
        import Partidas as app
        from perfil_db import ProfileDB
        self.open_app()
        self.select()
        self.ask.return_value=True
        with patch.object(ProfileDB,'commit_restore',side_effect=PermissionError):
            self.buttons['Restaurar versión seleccionada'].invoke()
        self.assertTrue(app.recovery_pending(self.g))
        self.slot.write_bytes(b'external')
        wait_history(self.root)
        self.ask.return_value=False
        self.review_rescue()
        self.action.invoke()
        self.assertEqual(self.ask.call_args.kwargs['default'],'no')
        self.assertTrue(app.recovery_pending(self.g))
        self.finish_rescue()
        self.assertTrue(app.recovery_pending(self.g))
        self.assertEqual(self.slot.read_bytes(),b'external')
        self.assertEqual(next(self.home.glob('Demo.previa-*/level.sav')).read_bytes(),b'two')
        self.write.assert_not_called()

    def test_browse_pending(self):
        import idiomas
        from tkinter import ttk
        from test_main_window import descendants
        old,marker=self.interrupted()
        snapshot=lambda:{p:p.read_bytes() if p.is_file() else None for base in (self.cache,old,self.save,marker)
                         for p in (base,*base.rglob('*')) if p.exists()}
        before=snapshot()
        self.open_app()
        self.assertEqual(snapshot(),before)
        combo=next(w for w in descendants(self.root) if isinstance(w,ttk.Combobox))
        for i in range(len(idiomas.names)):
            combo.current(i)
            combo.event_generate('<<ComboboxSelected>>')
            wait_history(self.root)
            self.assertEqual(self.listing.size(),1)
            self.assertTrue(self.buttons['Respaldar ahora'].instate(['disabled']))
            self.assertEqual(snapshot(),before)
        self.write.assert_not_called()
        self.sync.assert_not_called()
        import idiomas
        for code in idiomas.names:
            with patch.object(idiomas,'current',code):
                self.review_rescue(old)
                self.action.invoke()
                self.assertEqual(self.ask.call_args.kwargs['default'],'no')
                self.cancel.invoke()
                wait_history(self.root)
                self.assertEqual(snapshot(),before)
        self.review_rescue(old)
        self.finish_rescue()
        self.assertEqual(snapshot(),before)
        self.assertTrue(self.buttons['Respaldar ahora'].instate(['disabled']))

    def tick(self):
        for event in self.root.tk.call('after','info'):
            script=self.root.tk.call('after','info',event)[0]
            if str(script).endswith('watch_tick'):
                # Fire once through Tcl's event queue, just as a real timer does.
                self.root.tk.call('after','cancel',event)
                self.root.tk.call('after',0,script)
                wait_history(self.root)
                return
        self.fail('watch_tick')

    def test_manual_monitor_selection(self):
        from test_main_window import descendants
        from tkinter import ttk
        self.g.update(exe=str(self.exe),observe=False)
        self.open_app()
        self.select()
        book=next(w for w in descendants(self.root) if isinstance(w,ttk.Notebook))
        for state in (True,None,False,False,False):
            self.states[str(self.exe)]=state
            self.tick()
            for name in ('Respaldar ahora','Restaurar versión seleccionada','Importar ZIP de SavePhoenix'):
                self.assertEqual(self.buttons[name].instate(['disabled']),state is not False)
            for tab in (1,2):
                self.assertEqual(book.tab(tab,'state')=='disabled',state is not False)
            self.assertEqual(self.listing.curselection(),(0,))
        self.unchanged()

    def test_disconnected_history(self):
        from tkinter import ttk
        from test_main_window import descendants
        self.g.update(account='demo',synced_id=self.g['id'])
        self.open_app()
        self.assertTrue(self.buttons['Sincronizar y actualizar historial'].winfo_viewable())
        text=' '.join(str(w.cget('text')) for w in descendants(self.root)
                      if isinstance(w,ttk.Label) and w.winfo_viewable())
        self.assertIn('Conectá la cuenta de Google original.',text)
        self.assertNotIn('Copias sincronizadas con Google Drive.',text)
        self.unchanged()

    def test_recovery_tab_clicks(self):
        from tkinter import ttk
        from test_main_window import descendants
        self.open_app()
        def click(w,x=None,y=None):
            self.assertTrue(w.winfo_viewable())
            coords=dict(x=x or w.winfo_width()//2,y=y or w.winfo_height()//2)
            for event in ('<Enter>','<ButtonPress-1>','<ButtonRelease-1>'):
                w.event_generate(event,**coords)
                self.root.update()
        book=next(w for w in descendants(self.root) if isinstance(w,ttk.Notebook))
        def tab(index):
            x=next(i for i in range(book.winfo_width()) if book.identify(i,10) and book.index('@%d,10'%i)==index)
            click(book,x+8,10)
            self.assertEqual(book.index('current'),index)
        self.assertTrue(self.buttons['Respaldar ahora'].winfo_viewable())
        self.assertFalse(self.buttons['Exportar respaldo'].winfo_viewable())
        self.assertFalse(self.buttons['Sincronizar y actualizar historial'].winfo_viewable())
        self.assertEqual(book.tab(2,'text'),'Recuperación y USB')
        click(self.listing,24,8)
        tab(2)
        with patch('tkinter.filedialog.askdirectory',return_value='') as folder:
            click(self.buttons['Exportar respaldo'])
            folder.assert_called_once()
            folder.reset_mock()
            click(self.buttons['Importar partida existente'])
            folder.assert_called_once()
        self.assertEqual(self.listing.curselection(),(0,))
        self.unchanged()
        tab(1)
        with patch('tkinter.messagebox.showinfo') as info:
            paths=self.buttons['Ver rutas']
            paths.focus_force()
            self.root.update()
            paths.event_generate('<space>')
            self.root.update()
            self.assertIn(str(self.save),info.call_args.args[1])
        self.unchanged()
        tab(0)
        click(self.buttons['Restaurar versión seleccionada'])
        self.assertIn(str(self.save),self.ask.call_args.args[1])
        self.assertEqual(self.ask.call_args.kwargs['default'],'no')
        self.unchanged()
        self.ask.return_value=True
        click(self.buttons['Restaurar versión seleccionada'])
        self.assertEqual(self.slot.read_bytes(),b'one')
        old,=self.home.glob('Demo.previa-*')
        self.assertEqual((old/self.slot.name).read_bytes(),b'two')

    def test_stale_export_and_restore(self):
        self.open_app()
        self.select()
        current=next(iter(self.initial))
        def replace(*args,**kwargs):
            other=current.with_suffix('.tmp')
            other.write_bytes(current.read_bytes())
            other.replace(current)
            return True
        self.ask.side_effect=replace
        self.buttons['Restaurar versión seleccionada'].invoke()
        self.ask.assert_called_once()
        wait_history(self.root)
        self.assertEqual(self.listing.curselection(),(0,))
        self.unchanged()
        with patch('tkinter.filedialog.askdirectory') as folder:
            folder.side_effect=lambda **kw: str(self.home) if replace() else ''
            with patch('Partidas.portable_zip') as transfer:
                self.buttons['Exportar respaldo'].invoke()
                folder.assert_called_once()
                transfer.assert_not_called()
        self.unchanged()

    def test_browse_open(self):
        self.g['exe']=str(self.exe)
        self.states[str(self.exe)]=True
        self.open_app()
        self.assertEqual(self.listing.size(),1)
        self.select()
        self.unchanged()

    def test_marker_and_profile_rechecked(self):
        from perfil_db import ProfileDB
        old,marker=self.interrupted()
        self.open_app()
        db=ProfileDB()
        stored=db.load_games()
        raw=marker.read_bytes()
        def change_profile(*args,**kwargs):
            with db._connect() as conn:
                conn.execute('UPDATE games SET profile=?',(json.dumps(dict(self.g,save=str(self.home/'another'))),))
            return True
        self.ask.side_effect=change_profile
        self.review_rescue(old)
        self.action.invoke()
        self.wait_rescue(lambda:self.error.called)
        self.cancel.invoke()
        self.assertEqual(self.error.call_count,1)
        self.assertEqual(marker.read_bytes(),raw)
        self.assertTrue(old.exists())
        self.assertNotEqual(db.load_games(),stored)
        with db._connect() as conn:
            conn.execute('UPDATE games SET profile=?',(json.dumps(stored['Demo']),))
        self.ask.side_effect=lambda *a,**kw:bool(marker.write_text('{}'))
        self.review_rescue(old)
        self.finish_rescue()
        self.assertEqual(self.error.call_count,1)
        self.assertEqual(marker.read_bytes(),b'{}')
        self.assertFalse(self.save.exists())
        self.assertEqual(db.load_games(),stored)
        self.write.assert_not_called()

    def test_pending_game_open_and_corrupt(self):
        self.g.update(exe=str(self.exe),observe=True,pending_upload=True)
        self.states[str(self.exe)]=True
        old,marker=self.interrupted()
        self.open_app()
        btn=self.buttons['Revisar recuperación']
        for state in (True,None):
            self.states[str(self.exe)]=state
            self.tick()
            self.assertTrue(btn.instate(['disabled']))
            btn.invoke()
            self.assertTrue(marker.exists())
            self.error.assert_not_called()
        self.states[str(self.exe)]=False
        self.tick()
        self.assertFalse(btn.instate(['disabled']))
        marker.write_text('{"previous":"../Other"}')
        self.rescue_dialog()
        self.action.invoke()
        self.wait_rescue(lambda:self.error.called)
        self.cancel.invoke()
        self.error.assert_called_once()
        self.ask.assert_not_called()
        self.assertTrue(marker.exists())
        self.assertFalse(self.save.exists())
        self.assertTrue(old.exists())
        self.write.assert_not_called()
        self.sync.assert_not_called()

    def test_changed_account_and_root(self):
        from perfil_db import ProfileDB
        old,marker=self.interrupted()
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','one','Test')
        self.open_app()
        btn=self.buttons['Revisar recuperación']
        for update in (lambda:db.save_root('A','two','Test'),lambda:db.remember_account('B')):
            count=self.error.call_count+1
            self.ask.side_effect=lambda *a,**kw:update() or True
            self.review_rescue(old)
            self.action.invoke()
            self.wait_rescue(lambda:self.error.call_count==count)
            self.cancel.invoke()
            self.assertTrue(old.exists())
            self.assertTrue(marker.exists())
            self.assertFalse(self.save.exists())
        self.assertEqual(self.error.call_count,2)
        self.write.assert_not_called()

    def test_manual_sync_pending(self):
        self.g.update(mirror=str(self.home/'mirror'),pending_upload=True)
        self.open_app()
        transferred=[]
        def sync(g,session,guard,**kwargs):
            restore_marker(self.save).write_text('{}')
            guard()
            transferred.append(True)
        self.sync.side_effect=sync
        self.buttons['Sincronizar y actualizar historial'].invoke()
        self.sync.assert_called_once()
        self.assertFalse(transferred)
        self.error.assert_called_once()
        self.write.assert_not_called()
        self.assertTrue(self.sync.call_args.args[0]['pending_upload'])

    def test_queued_upload_pending(self):
        self.g.update(mirror=str(self.home/'mirror'),pending_upload=True)
        self.open_app()
        self.sync.return_value=None
        with patch('threading.Thread.start',lambda thread:thread.run()):
            self.tick()
        self.sync.assert_called_once()
        self.assertTrue(self.buttons['Respaldar ahora'].instate(['disabled']))
        restore_marker(self.save).write_text('{}')
        self.tick()
        self.write.assert_not_called()
        self.assertTrue(self.buttons['Respaldar ahora'].instate(['disabled']))
        self.sync.assert_called_once()

    def test_false_hash_checked_only_at_restore(self):
        import zipfile
        from tkinter import ttk
        from test_main_window import descendants
        archive=self.cache/self.g['id']
        with zipfile.ZipFile(archive) as z:index=z.read('index.json')
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('index.json',index)
            z.writestr('data/level.sav',b'not original')
        with patch.object(zipfile.ZipFile,'open',autospec=True,side_effect=zipfile.ZipFile.open) as opened:
            self.open_app()
            self.assertTrue(opened.called)
            for call in opened.call_args_list:
                entry=call.args[1]
                self.assertEqual(getattr(entry,'filename',entry),'index.json')
        self.assertTrue(any(isinstance(w,ttk.Label) and 'se verifica al restaurar' in w.cget('text')
                            for w in descendants(self.root)))
        self.select()
        self.ask.return_value=True
        self.buttons['Restaurar versión seleccionada'].invoke()
        self.error.assert_called_once()
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.assertEqual(archive.read_bytes(),self.initial[archive])
        self.assertFalse(list(self.home.glob('Demo.previa-*')))
        self.sync.assert_not_called()

    def test_browse_bad_zip(self):
        (self.cache/'PG-invalid.zip').write_bytes(b'bad')
        self.open_app()
        self.assertEqual(self.listing.size(),1)
        self.assertFalse(self.buttons['Aplicar versión nueva'].winfo_viewable())
        self.unchanged()


if __name__ == '__main__':
    unittest.main()
