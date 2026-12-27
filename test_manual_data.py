import os
from pathlib import Path
import tempfile
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import unittest
from unittest.mock import patch

import idiomas
import Partidas as app
from perfil_db import ProfileDB
import ubicaciones


class ManualData(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.project=self.home/'Project'
        self.project.mkdir()
        self.doc=self.home/'sample.txt'
        self.doc.write_text('first')
        self.cache=self.home/'History'
        self.cache.mkdir()
        for ctx in (patch.dict(os.environ,LOCALAPPDATA=tmp.name,HOME=tmp.name),
                    patch.object(Path,'home',return_value=self.home),
                    patch('idiomas.current','es')):
            ctx.start()
            self.addCleanup(ctx.stop)

    def profile(self,p,category='documents',cache=None):
        return dict(category=category,mode='manual',on_exit=False,save=str(p),
                    cloud=str(cache or self.cache),game_key=app.digest(category.encode()),
                    locations=[dict(path=str(p),kind='file' if p.is_file() else 'folder')])

    def test_sensitive_and_locked_preflight(self):
        for p in [self.home,self.home.parent,Path(self.home.anchor),self.home/'Documents',
                  self.home/'AppData',self.home/'Chrome',self.home/'Edge',self.home/'.ssh']:
            with self.assertRaises(ValueError):ubicaciones.validate_manual_path(p)
        g=self.profile(self.project,'application')
        (self.project/'ordinary.txt').write_text('sample')
        sub=self.project/'settings'
        sub.mkdir()
        for name in ['client_secret.json','refresh-token.txt','PASSWORDS.csv','id_ed25519',
                     'credentials.desktop.json','database.lock','key.pem','.env.local','Cookies']:
            path=sub/name
            path.write_text('fiction')
            with self.assertRaises(ValueError):app.backup(g)
            self.assertFalse(list(self.cache.iterdir()))
            path.unlink()
        with patch('ubicaciones.check_closed_file',side_effect=PermissionError):
            with self.assertRaises(PermissionError):app.backup(g)
        self.assertFalse(list(self.cache.iterdir()))

    def test_game_and_document_zip_do_not_mix_even_with_matching_folder_layout(self):
        (self.project/'demo.txt').write_text('sample')
        target=self.home/'target'
        target.mkdir()
        dest=self.home/'new-cache'
        dest.mkdir()
        usb=self.home/'usb'
        usb.mkdir()
        for source_kind,target_kind in (('game','documents'),('documents','game')):
            def make(kind,path,cache):
                if kind=='game':
                    return dict(save=str(path),cloud=str(cache),mode='manual',game_key=app.digest(b'demo'))
                return dict(self.profile(path,cache=cache),game_key=app.manual_key(kind,'Demo'))
            source_cache=self.home/source_kind
            source_cache.mkdir()
            g=make(source_kind,self.project,source_cache)
            app.backup(g)
            archive=app.portable_zip(g,source_cache/g['id'],usb,lambda:None)
            incoming=make(target_kind,target,dest)
            self.assertEqual(app.layout(g),app.layout(incoming))
            with self.assertRaisesRegex(ValueError,'otro juego'):
                app.portable_zip(incoming,archive,dest,lambda:None,importing=True)
            self.assertEqual(list(dest.iterdir()),[])
            self.assertEqual(list(target.iterdir()),[])

    def test_document_zip_and_missing_file(self):
        g=self.profile(self.doc)
        app.backup(g)
        first=self.cache/g['id']
        self.doc.write_text('second')
        app.backup(g)
        usb=self.home/'usb'
        usb.mkdir()
        exported=app.portable_zip(g,first,usb,lambda:None)
        self.assertEqual(self.doc.read_text(),'second')
        target=self.project/self.doc.name
        target.write_text('previous')
        cache=self.home/'second-cache'
        cache.mkdir()
        other=self.profile(target,cache=cache)
        imported=app.portable_zip(other,exported,cache,lambda:None,importing=True)
        self.assertEqual(target.read_text(),'previous')
        old=app.restore(other,imported,manual=True)
        self.assertEqual(old.read_text(),'previous')
        self.assertEqual(target.read_text(),'first')
        self.doc.unlink()
        with self.assertRaises(ValueError):app.backup(g)
        self.assertEqual(len(app.history(g)),2)
        app.restore(g,first,manual=True)
        self.assertEqual(self.doc.read_text(),'first')

        self.doc.write_text('third')
        app.backup(g)
        self.assertEqual(len(app.history(g)),3)
        self.assertEqual(app.graph(g)[0],[g['id']])

    def test_legacy_migration_and_conflict(self):
        import json
        import shutil
        old={'Demo':{'save':str(self.project),'cloud':str(self.cache)}}
        (self.home/'.partidas-pg.json').write_text(json.dumps(old))
        db=ProfileDB()
        self.assertEqual(db.load_games(),old)
        g=self.profile(self.doc)
        db.save_games(dict(old,Document=g))
        self.assertEqual(ProfileDB().load_games()['Demo'],old['Demo'])
        app.backup(g)
        shutil.copyfile(self.cache/g['id'],self.cache/'PG-20260101-123456-1234567890.zip')
        self.doc.write_text('divergent')
        with self.assertRaisesRegex(ValueError,'conflicto'):app.backup(g)
        self.assertEqual(self.doc.read_text(),'divergent')
        self.assertEqual(len(app.history(g)),2)

    def test_legacy_backup_preview_cancel_restore_and_export_in_tk(self):
        self.manual_workflow()

    def test_english_manual_workflow(self):
        with patch.object(idiomas,'current','en'):
            self.manual_workflow()

    def test_portuguese_manual_workflow(self):
        with patch.object(idiomas,'current','pt'):
            self.manual_workflow()

    def test_french_manual_workflow(self):
        with patch.object(idiomas,'current','fr'):
            self.manual_workflow()

    def test_german_manual_workflow(self):
        with patch.object(idiomas,'current','de'):
            self.manual_workflow()

    def test_chinese_manual_workflow(self):
        with patch.object(idiomas,'current','zh-CN'):
            self.manual_workflow()

    def test_japanese_manual_workflow(self):
        with patch.object(idiomas,'current','ja'):
            self.manual_workflow()

    def manual_workflow(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        def tree(parent):
            for w in parent.winfo_children():
                yield w
                yield from tree(w)
        def button(name):
            return next(w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==idiomas.tr(name))
        def invoke(label):
            button(label).invoke()
            deadline=time.monotonic()+7
            while button('Agregar').instate(['disabled']) and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(button('Agregar').instate(['disabled']))
        db=ProfileDB()
        profiles={'application':self.profile(self.project,'application',self.home/'AppHistory'),
                  'documents':self.profile(self.doc)}
        (self.home/"AppHistory").mkdir()
        db.save_games(profiles)
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=self.home/'absent'),
              patch('nube.connect') as connect, patch('intercambio.exchange') as exchange,
              patch('subprocess.Popen') as launch,patch('vigilancia.snapshot') as monitor,
              patch.object(app,'monitor_supported',return_value=False),
              patch.object(filedialog,'askdirectory',return_value=str(self.project)) as folder,
              patch.object(filedialog,'askopenfilename',return_value=str(self.doc)),
              patch.object(messagebox,'askyesno',return_value=True) as confirm,
              patch.object(messagebox,'showerror') as error):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.update()
            before=db.load_games()
            seen=[]
            def cancel_game():
                pane=root.grab_current()
                labels=[w['text'] for w in tree(pane) if isinstance(w,ttk.Button)]
                seen.append(idiomas.tr('+ Carpeta') in labels and idiomas.tr('Aplicación') not in labels)
                if idiomas.tr('Cancelar') in labels:
                    next(w for w in tree(pane) if isinstance(w,ttk.Button) and w['text']==idiomas.tr('Cancelar')).invoke()
                else:pane.destroy()
            root.after(100,cancel_game)
            invoke('Agregar')
            self.assertEqual(seen,[True])
            self.assertEqual(db.load_games(),before)
            picker=next(w for w in tree(root) if isinstance(w,ttk.Treeview))
            for category,path in [('application',self.project/'sample.txt'),('documents',self.doc)]:
                path.write_text('first')
                picker.selection_set(next(i for i in picker.get_children() if picker.set(i,'game')==category))
                root.update()
                g=db.load_games()[category]
                self.assertEqual(g['category'],category)
                self.assertFalse(g.get('exe') or g.get('observe') or g.get('account'))
                for label in ['Sincronizar y actualizar historial','Copia externa al cerrar']:
                    self.assertTrue(button(label).instate(['disabled']))
                invoke('Respaldar ahora')
                path.write_text('second')
                invoke('Respaldar ahora')
                versions=next(w for w in tree(root) if isinstance(w,tk.Listbox))
                self.assertEqual(versions.size(),2)
                versions.selection_set(1)
                versions.event_generate('<<ListboxSelect>>')
                confirm.return_value=False
                invoke('Restaurar versión seleccionada')
                self.assertIn(g['save'],confirm.call_args.args[1])
                self.assertEqual(path.read_text(),'second')
                confirm.return_value=True
                versions.selection_set(1)
                versions.event_generate('<<ListboxSelect>>')
                invoke('Restaurar versión seleccionada')
                self.assertEqual(path.read_text(),'first')
                self.assertTrue(list(self.home.glob(Path(g['save']).name+'.previa-*')))
            error.assert_not_called()
            with patch.object(app,'backup',side_effect=OSError):
                invoke('Respaldar ahora')
            error.assert_called_once()
            error.reset_mock()
            # Keep Tk dispatching while each worker is waiting for its callback.
            for operation in ('backup','preview','restore','check_manual_tree'):
                started=threading.Event()
                tick=threading.Event()
                observations=[]
                original=getattr(app,operation)
                def slow(*args,**kwargs):
                    if not observations:
                        started.set()
                        observations.append((threading.current_thread()!=threading.main_thread(),tick.wait(2)))
                    return original(*args,**kwargs)
                def heartbeat():
                    if button('Agregar').instate(['disabled']) and button('Importar ZIP de SavePhoenix').instate(['disabled']):
                        tick.set()
                with patch.object(app,operation,side_effect=slow):
                    def schedule():
                        if started.is_set():root.after(100,heartbeat)
                        else:root.after(10,schedule)
                    root.after(10,schedule)
                    if operation in ('backup','check_manual_tree'):
                        invoke('Respaldar ahora')
                    else:
                        versions.selection_set(1)
                        versions.event_generate('<<ListboxSelect>>')
                        invoke('Restaurar versión seleccionada')
                self.assertEqual(observations,[(True,True)])
            error.assert_not_called()
            def changed(*args,**kw):
                self.doc.write_text('changed')
                return True
            confirm.side_effect=changed
            versions.selection_set(0)
            versions.event_generate('<<ListboxSelect>>')
            invoke('Restaurar versión seleccionada')
            self.assertEqual(self.doc.read_text(),'changed')
            error.assert_called_once()
            error.reset_mock()
            def replace_target(*args,**kw):
                self.doc.rename(self.home/'old.txt')
                self.doc.write_text('changed')
                return True
            confirm.side_effect=replace_target
            invoke('Restaurar versión seleccionada')
            error.assert_called_once()
            self.assertEqual(self.doc.read_text(),'changed')
            error.reset_mock()
            copies=list(Path(db.load_games()['documents']['cloud']).glob('*.zip'))
            def alter_zip(*args,**kw):
                for p in copies:
                    with p.open('ab') as out:out.write(b'changed')
                return True
            confirm.side_effect=alter_zip
            invoke('Restaurar versión seleccionada')
            error.assert_called_once()
            self.assertEqual(self.doc.read_text(),'changed')
            for p in copies:p.write_bytes(p.read_bytes()[:-7])
            # Even when the bytes are repaired, the displayed stat is stale.
            from test_main_window import wait_history
            for category in ('application','documents'):
                picker.selection_set(next(i for i in picker.get_children() if picker.set(i,'game')==category))
                wait_history(root)
            confirm.side_effect=None
            usb=self.home/'usb'
            usb.mkdir()
            folder.return_value=str(usb)
            versions.selection_set(1)
            versions.event_generate('<<ListboxSelect>>')
            next(w for w in tree(root) if isinstance(w,ttk.Notebook)).select(2)
            root.update()
            export=button('Exportar respaldo')
            self.assertTrue(export.winfo_viewable())
            export.invoke()
            deadline=time.monotonic()+4
            while export.instate(['disabled']) and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertEqual(len(list(usb.glob('PG-*.zip'))),1)
            self.assertEqual(set(db.load_games()),set(profiles))
            error.assert_called_once()
            for mock in (connect,exchange,launch,monitor):mock.assert_not_called()
