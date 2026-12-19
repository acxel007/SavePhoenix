import os
from pathlib import Path
import tempfile
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import unittest
from unittest.mock import patch

import Partidas as app
import drive_folders as folders
from perfil_db import ProfileDB
from test_drive_folders import Drive


class LibraryRestore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.running = set()
        for ctx in (patch.dict(os.environ, LOCALAPPDATA=str(home), HOME=str(home)),
                    patch.object(Path, 'home', return_value=home),
                    patch('idiomas.current','es'),
                    patch('vigilancia.snapshot',side_effect=lambda paths:{p:p in self.running for p in paths})):
            ctx.start()
            self.addCleanup(ctx.stop)
        drive=Drive()
        drive.folder('chosen','Demo')
        self.conn=drive,dict(permissionId='A')
        self.games={}
        self.items={}
        for name in 'ABCDE':
            source,history,save,cache=[home/(name+x) for x in ('source','history','save','cache')]
            for path in (source,history,save,cache):path.mkdir()
            (source/'slot').write_text(name)
            key=app.digest(name.encode())
            first=dict(save=str(source),cloud=str(history),game_key=key,key=key,
                       game_name=name,account='A',drive_root='chosen')
            app.backup(first)
            folders.sync(self.conn,first)
            item,=folders.discover(self.conn,'A','chosen',game_id=key)
            self.items[name]=item
            if name=='D':continue
            exe=home/(name+'.exe')
            exe.touch()
            g=dict(item,save=str(save),cloud=str(cache),key=key,game_key=key,exe=str(exe),mode='manual')
            self.games[name]=g
            folders.sync(self.conn,g)
        drive.calls.clear()

    def preview(self,name):
        return app.library_candidate(self.games,self.items[name],self.conn,lambda:None)

    def test_identity_overlap_conflicts_and_repetition(self):
        self.assertIsNone(self.preview('D'))
        g=self.games['A']
        for change in (dict(account='B'),dict(drive_root='other'),dict(drive_folder='elsewhere'),
                       dict(save=self.games['C']['save']),dict(game_id='b'*64)):
            with patch.dict(g,change):
                with self.assertRaises(ValueError):self.preview('A')
        with patch.object(self.conn[0],'get',side_effect=ConnectionError):
            with self.assertRaises(ConnectionError):self.preview('A')
        _,version,_=self.preview('A')
        archive=Path(g['cloud'])/version
        duplicate=archive.with_name(version[:-14]+'1234567890.zip')
        duplicate.write_bytes(archive.read_bytes())
        self.conn[0].archive('extra',duplicate.name,duplicate.read_bytes(),g['key'],g['drive_folder'])
        with self.assertRaisesRegex(ValueError,'conflicto'):self.preview('A')
        self.assertFalse(list(Path(g['save']).iterdir()))
        b=self.games['B']
        app.apply_ready(b,self.preview('B')[1],lambda:None)
        with self.assertRaisesRegex(ValueError,'Sin versión'):self.preview('B')

    def test_selection_in_tk(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.save_games(self.games)
        db.save_root('A','chosen','Demo')
        db.remember_account('A')

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def button(title):
            return next((w for w in widgets(root) if isinstance(w,ttk.Button) and w.cget('text')==title),None)

        def wait(predicate):
            end=time.monotonic()+5
            while time.monotonic()<end:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('Timed out')

        def boxes():
            return [w for w in widgets(root.grab_current()) if isinstance(w,ttk.Checkbutton)]

        def finish():
            wait(lambda:any(isinstance(w,ttk.Label) and str(w.cget('text')).startswith('Revisá el resultado')
                            for w in widgets(root)))
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))

        def slot(name):return Path(self.games[name]['save'])/'slot'
        action='Restaurar seleccionados'
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(messagebox,'askyesno',return_value=True) as confirm,
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False)):
            app.main()
            tick=threading.Event()
            wait(lambda:root.grab_current() is not None)
            self.assertTrue(confirm.called)
            wait(lambda:button(action))
            self.assertTrue(db.library_seen('A'))
            self.assertFalse(db.library_seen('B'))
            self.assertEqual(len(boxes()),5)
            self.assertTrue(all(not w.instate(['selected']) for w in boxes()))
            self.assertTrue(boxes()[3].instate(['disabled']))
            boxes()[0].invoke()
            button(action).invoke()
            finish()
            self.assertEqual(slot('A').read_text(),'A')
            self.assertFalse(slot('B').exists())
            self.assertTrue(list(slot('A').parent.parent.glob('Asave.previa-*')))
            for scenario in ('changed','identity','corrupt','ok'):
                button('Biblioteca de Drive').invoke()
                wait(lambda:button(action))
                button('Seleccionar todos los listos').invoke()
                if scenario=='changed':
                    slot('B').write_text('local')
                    self.running.add(self.games['C']['exe'])
                    boxes()[4].invoke()
                if scenario=='identity':
                    db.remember_account('B')
                if scenario=='corrupt':
                    boxes()[4].invoke()
                    archive=next(Path(self.games['B']['cloud']).glob('*.zip'))
                    original=archive.read_bytes()
                    archive.write_bytes(b'bad')
                if scenario=='ok':
                    real=folders.discover
                    responsive=[]
                    def delayed(*args,**kwargs):
                        responsive.append(tick.wait(2))
                        return real(*args,**kwargs)
                    with patch.object(folders,'discover',side_effect=delayed):
                        root.after(50,tick.set)
                        button(action).invoke()
                        finish()
                    self.assertEqual(responsive,[True,True])
                else:
                    button(action).invoke()
                    finish()
                if scenario=='identity':
                    self.assertTrue(all(not slot(n).exists() for n in 'BCE'))
                    db.remember_account('A')
                if scenario=='changed':
                    self.assertEqual(slot('B').read_text(),'local')
                    self.assertFalse(slot('C').exists())
                    slot('B').unlink()
                    self.running.clear()
                if scenario=='corrupt':
                    self.assertFalse(slot('B').exists())
                    self.assertEqual(slot('C').read_text(),'C')
                    archive.write_bytes(original)
            self.assertEqual(slot('B').read_text(),'B')
            self.assertEqual(slot('E').read_text(),'E')
            self.assertEqual(confirm.call_count,6)
            error.assert_not_called()
            self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in self.conn[0].calls))
