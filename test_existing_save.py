import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import Partidas as app


class ExistingSave(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        home=patch.object(Path,'home',return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.save,self.cache,self.usb=[self.home/p for p in ('current','cache','old')]
        for p in self.save,self.cache,self.usb:p.mkdir()
        self.slot=self.save/'slot.sav'
        self.old=self.usb/'old.sav'
        self.slot.write_bytes(b'current')
        self.old.write_bytes(b'old')
        self.g=dict(save=str(self.save),cloud=str(self.cache),game_key=app.digest(b'demo'),
                    mode='manual',account='example',key='demo')
        app.backup(self.g)
        self.g.pop('pending_upload')

    def preview(self,path,apply=False):
        return app.import_preview(self.g,path,apply,{},lambda:None)

    def commit(self,path,apply=False):
        return app.import_existing(self.g,path,apply,{},lambda:None,self.preview(path,apply))

    def test_folder_and_file_undo(self):
        for single in (False,True):
            if single:
                self.g.update(save=str(self.slot),locations=[dict(path=str(self.slot),kind='file')])
            initial=self.g.copy()
            original=app.history(self.g)
            staged=self.commit(self.old if single else self.usb)
            self.assertEqual(self.slot.read_bytes(),b'current')
            prior=self.commit(staged,True)
            self.assertEqual((self.slot if single else self.save/'old.sav').read_bytes(),b'old')
            self.commit(prior,True)
            self.assertEqual(self.slot.read_bytes(),b'current')
            self.assertEqual(self.old.read_bytes(),b'old')
            self.assertEqual(app.history(self.g),original)
            self.assertEqual(self.g,initial)

    def test_invalid_and_overlapping(self):
        for source in self.home,self.save,self.cache,self.save/'nested':
            with self.assertRaises((ValueError,OSError)):self.preview(source)
        for name,content in [('tokens.json',b'x'),('test.exe',b'x'),('test.zip',b'x'),('game.sav',b'MZxx')]:
            p=self.usb/name
            p.write_bytes(content)
            with self.assertRaises(ValueError):self.preview(self.usb)
            p.unlink()
        with self.assertRaises(ValueError):
            app.import_kind(dict(self.g,locations=[dict(path=str(p),kind='folder') for p in (self.save,self.usb)]))
        try:(self.usb/'link').symlink_to(self.slot)
        except OSError:self.skipTest('symlinks unavailable')
        with self.assertRaises(ValueError):self.preview(self.usb)

    def test_remove_change_full_reopen_corrupt(self):
        snap=self.preview(self.usb)
        self.old.unlink()
        with self.assertRaises(ValueError):app.import_existing(self.g,self.usb,False,{},lambda:None,snap)
        self.old.write_bytes(b'new')
        with self.assertRaises(ValueError):app.import_existing(self.g,self.usb,False,{},lambda:None,snap)
        staged=self.commit(self.usb)
        with patch.object(app.os,'fsync',side_effect=OSError('full')):
            with self.assertRaises(OSError):self.commit(staged,True)
        snap=self.preview(staged,True)
        self.slot.write_bytes(b'newer')
        with self.assertRaises(ValueError):app.import_existing(self.g,staged,True,{},lambda:None,snap)
        def guard():
            if list(self.home.glob('.savephoenix-stage-*')):raise ValueError('running')
        with self.assertRaisesRegex(ValueError,'running'):
            app.import_existing(self.g,staged,True,{},guard,self.preview(staged,True))
        staged.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):self.preview(staged,True)
        self.assertEqual(self.slot.read_bytes(),b'newer')

    def test_tk_import_and_explicit_restore(self):
        import gc
        import threading
        import time
        import tkinter as tk
        from tkinter import filedialog,messagebox,ttk
        import perfil_db
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        def tree(w):
            for child in w.winfo_children():
                yield child
                yield from tree(child)
        def click(button):
            button.invoke()
            deadline=time.monotonic()+5
            while button.instate(['disabled']) and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(button.instate(['disabled']))
            self.assertFalse(error.called,error.call_args)
        with (patch.dict(os.environ,LOCALAPPDATA=str(self.home),HOME=str(self.home)),
              patch('idiomas.current','es'),patch('nube.credentials_path',return_value=self.home/'absent'),
              patch.object(app,'monitor_supported',return_value=False),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(filedialog,'askdirectory',return_value=str(self.usb)),
              patch.object(messagebox,'askyesno',return_value=False) as confirm,
              patch.object(messagebox,'showerror') as error,patch.object(messagebox,'showinfo'),
              patch('intercambio.exchange') as exchange,patch('nube.connect') as connect):
            db=perfil_db.ProfileDB()
            db.save_games({'Demo':self.g})
            db.close()
            app.main()
            root.update()
            buttons={w.cget('text'):w for w in tree(root) if isinstance(w,ttk.Button)}
            stage=buttons['Importar partida existente']
            apply=buttons['Restaurar importada']
            click(stage)
            self.assertFalse(app.import_store(self.g).exists())
            confirm.return_value=True
            timer=threading.Event()
            original=app.import_preview
            def slow(*args):
                if not timer.wait(2):raise AssertionError('Tk blocked')
                return original(*args)
            with patch.object(app,'import_preview',side_effect=slow):
                root.after(100,timer.set)
                click(stage)
            self.assertIn(str(self.usb),confirm.call_args.args[1])
            staged=next(app.import_store(self.g).glob('USB*.spimport'))
            self.assertEqual(self.slot.read_bytes(),b'current')
            with patch.object(filedialog,'askopenfilename',return_value=str(staged)):
                confirm.return_value=False
                click(apply)
                self.assertEqual(self.slot.read_bytes(),b'current')
                confirm.return_value=True
                click(apply)
            self.assertEqual((self.save/'old.sav').read_bytes(),b'old')
            self.assertEqual(self.old.read_bytes(),b'old')
            self.assertEqual(list(self.cache.iterdir()),[self.cache/self.g['id']])
            exchange.assert_not_called()
            connect.assert_not_called()
