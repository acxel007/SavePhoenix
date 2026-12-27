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

    def test_native_zip_opaque_and_transport_rejected(self):
        import zipfile
        import shutil
        for name in ('world.zip','slot.sav'):
            source=self.usb/name
            with zipfile.ZipFile(source,'w') as z:z.writestr('world/level.dat',b'level')
            content=source.read_bytes()
            self.assertTrue(self.preview(self.usb)[-1])
            staged=self.commit(self.usb)
            prior=self.commit(staged,True)
            self.assertEqual((self.save/name).read_bytes(),content)
            self.assertFalse((self.save/'world').exists())
            self.commit(prior,True)
            source.unlink()
        for member in ('game.exe','passwords.txt','../save.dat'):
            with zipfile.ZipFile(source,'w') as z:z.writestr(member,b'x')
            with self.assertRaises(ValueError):self.preview(self.usb)
        shutil.copyfile(self.cache/self.g['id'],source)
        with self.assertRaises(ValueError):self.preview(self.usb)

    def test_missing_destination(self):
        self.save.rename(self.home/'away')
        with patch('idiomas.current','es'),self.assertRaisesRegex(ValueError,'Abrí el juego'):
            self.preview(self.usb)
        self.assertFalse(self.save.exists())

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
            next(w for w in tree(root) if isinstance(w,ttk.Notebook)).select(2)
            root.update()
            self.assertTrue(button.winfo_viewable())
            for event in ('<Enter>','<ButtonPress-1>','<ButtonRelease-1>'):
                button.event_generate(event,x=button.winfo_width()//2,y=button.winfo_height()//2)
            deadline=time.monotonic()+5
            while button.instate(['disabled']) and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(button.instate(['disabled']))
            self.assertFalse(error.called,error.call_args)
        import metricas,json
        session=metricas.Session()
        session.consent(True)
        with (patch('metricas.Session',return_value=session),
              patch.dict(os.environ,LOCALAPPDATA=str(self.home),HOME=str(self.home)),
              patch('idiomas.current','es'),patch('nube.credentials_path',return_value=self.home/'absent'),
              patch.object(app,'monitor_supported',return_value=False),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(filedialog,'askdirectory',return_value=str(self.usb)),
              patch.object(messagebox,'askyesno',return_value=False) as confirm,
              patch.object(messagebox,'showerror') as error,patch.object(messagebox,'showinfo'),
              patch('intercambio.exchange') as exchange,patch('nube.connect') as connect):
            db=perfil_db.ProfileDB()
            db.save_games({'Demo':self.g})
            db.close()
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.update()
            buttons={w.cget('text'):w for w in tree(root) if isinstance(w,ttk.Button)}
            stage=buttons['Importar partida existente']
            apply=buttons['Restaurar importada']
            import zipfile
            with zipfile.ZipFile(self.usb/'world.zip','w') as native:
                native.writestr('world/level.dat',b'level')
            click(stage)
            self.assertIn('partidas nativas',confirm.call_args.args[1])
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
            def select_copy(cancel=False):
                panels=[w for w in root.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Restaurar importada']
                if not panels or not panels[0].winfo_viewable():
                    root.after(30,select_copy,cancel)
                    return
                panel=panels[0]
                listing=next(w for w in tree(panel) if isinstance(w,tk.Listbox))
                if not listing.winfo_viewable():return root.after(30,select_copy,cancel)
                labels.extend(listing.get(0,'end'))
                options={w.cget('text'):w for w in tree(panel) if isinstance(w,ttk.Button)}
                if cancel=='close':
                    return panel.tk.call(panel.protocol('WM_DELETE_WINDOW'))
                if cancel:return options['Cancelar'].invoke()
                listing.selection_set(0)
                listing.event_generate('<<ListboxSelect>>')
                root.after(20,options['Revisar copia'].invoke)
            labels=[]
            confirm.return_value=False
            root.after(30,select_copy)
            click(apply)
            self.assertEqual(self.slot.read_bytes(),b'current')
            confirm.return_value=True
            root.after(30,select_copy)
            click(apply)
            root.after(30,select_copy,True)
            click(apply)
            root.after(30,select_copy,'close')
            click(apply)
            self.assertIn('Partida importada',str(labels))
            self.assertIn('Copia anterior a restauración',str(labels))
            self.assertIn('KiB',str(labels))
            self.assertNotIn(staged.stem.split('-')[-1],str(labels)+str(confirm.call_args))
            self.assertEqual((self.save/'old.sav').read_bytes(),b'old')
            self.assertEqual(self.old.read_bytes(),b'old')
            self.assertEqual(list(self.cache.iterdir()),[self.cache/self.g['id']])
            totals=json.loads(session.preview())['totals']
            for op,outcome,count in [('import','cancel',1),('import','ok',1),('restore','cancel',3),('restore','ok',1)]:
                self.assertEqual(sum(r['count'] for r in totals if r['operation']==op and r['result']==outcome),count)
            exchange.assert_not_called()
            connect.assert_not_called()
