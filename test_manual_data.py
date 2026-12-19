import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import unittest
from unittest.mock import patch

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

    def test_add_backup_preview_cancel_restore_and_export_in_tk(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        def tree(parent):
            for w in parent.winfo_children():
                yield w
                yield from tree(w)
        def button(name):
            return next(w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==name)
        def add(kind):
            root.after(30,lambda:button(kind).invoke())
            button('Agregar').invoke()
            root.update()
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=self.home/'absent'),
              patch('nube.connect') as connect, patch('intercambio.exchange') as exchange,
              patch('subprocess.Popen') as launch,patch('vigilancia.snapshot') as monitor,
              patch.object(app,'monitor_supported',return_value=False),
              patch.object(simpledialog,'askstring') as name,
              patch.object(filedialog,'askdirectory',return_value=str(self.project)) as folder,
              patch.object(filedialog,'askopenfilename',return_value=str(self.doc)),
              patch.object(messagebox,'askyesnocancel') as choose,
              patch.object(messagebox,'askyesno',return_value=True) as confirm,
              patch.object(messagebox,'showerror') as error):
            app.main()
            root.update()
            db=ProfileDB()
            name.return_value='Cancelled'
            choose.return_value=None
            add('Aplicación')
            self.assertEqual(db.load_games(),{})
            for category,kind,path in [('application','Aplicación',self.project/'sample.txt'),
                                       ('documents','Archivos/documentos',self.doc)]:
                path.write_text('first')
                name.return_value=category
                choose.return_value=category=='application'
                add(kind)
                g=db.load_games()[category]
                self.assertEqual(g['category'],category)
                self.assertFalse(g.get('exe') or g.get('observe') or g.get('account'))
                for label in ['Sincronizar y actualizar historial','Alternar inicio con Windows','Copia externa al cerrar']:
                    self.assertTrue(button(label).instate(['disabled']))
                button('Respaldar ahora').invoke()
                path.write_text('second')
                button('Respaldar ahora').invoke()
                versions=next(w for w in tree(root) if isinstance(w,tk.Listbox))
                self.assertEqual(versions.size(),2)
                versions.selection_set(1)
                confirm.return_value=False
                button('Restaurar versión seleccionada').invoke()
                self.assertIn(g['save'],confirm.call_args.args[1])
                self.assertEqual(path.read_text(),'second')
                confirm.return_value=True
                versions.selection_set(1)
                button('Restaurar versión seleccionada').invoke()
                self.assertEqual(path.read_text(),'first')
                self.assertTrue(list(self.home.glob(Path(g['save']).name+'.previa-*')))
            error.assert_not_called()
            def changed(*args,**kw):
                self.doc.write_text('changed')
                return True
            confirm.side_effect=changed
            versions.selection_set(0)
            button('Restaurar versión seleccionada').invoke()
            self.assertEqual(self.doc.read_text(),'changed')
            error.assert_called_once()
            confirm.side_effect=None
            usb=self.home/'usb'
            usb.mkdir()
            folder.return_value=str(usb)
            versions.selection_set(1)
            export=button('Exportar respaldo')
            export.invoke()
            deadline=time.monotonic()+4
            while export.instate(['disabled']) and time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
            self.assertEqual(len(list(usb.glob('PG-*.zip'))),1)
            add('Archivos/documentos')
            self.assertEqual(len(ProfileDB().load_games()),2)
            self.assertEqual(error.call_count,2)
            for mock in (connect,exchange,launch,monitor):mock.assert_not_called()
