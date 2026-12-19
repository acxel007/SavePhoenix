import os
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import unittest
from unittest.mock import patch

import Partidas as app
import drive_folders as folders
import intercambio
from perfil_db import ProfileDB
from test_drive_folders import Drive


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        for ctx in (patch.dict(os.environ,LOCALAPPDATA=tmp.name,HOME=tmp.name),
                    patch.object(Path,'home',return_value=self.home),patch('idiomas.current','es')):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.drive=Drive()
        self.conn=self.drive,dict(permissionId='A')
        self.g=dict(account='A',game_key='a'*64,game_id='a'*64,key='a'*64,
                    game_name='Demo',pending_default=True,folder_pending=True)

    def prepare(self,**changes):
        return folders.prepare_game(self.conn,dict(self.g,**changes),lambda:None)

    def test_default_cross_device_same_name_distinct_identity(self):
        self.drive.folder('foreign','SavePhoenix')
        root,child=self.prepare()
        self.assertNotEqual(root['id'],'foreign')
        self.assertEqual(root['name'],'SavePhoenix')
        self.assertEqual(child['name'],'Demo')
        self.assertEqual(self.drive.entries[child['id']]['parents'],[root['id']])
        self.assertEqual(self.prepare(game_name='Alias'),(root,child))
        second=folders.default_root((self.drive,{'permissionId':'A'}),'A')
        self.assertEqual(second,root)
        other=self.prepare(game_key='b'*64,game_id='b'*64,key='b'*64)
        self.assertNotEqual(other[1]['id'],child['id'])
        self.assertNotEqual(folders.default_root((self.drive,{'permissionId':'B'}),'B'),root)
        self.assertNotIn('foreign',[p for row in self.drive.entries.values() for p in row['parents']])
        self.assertFalse(self.drive.payloads)

    def test_custom_ambiguous_and_wrong_identity(self):
        custom=folders.create_root(self.conn,'My own')
        with self.assertRaises(folders.ChooseRoot):self.prepare()
        root,child=self.prepare(drive_root=custom['id'],drive_root_name=custom['name'])
        self.assertEqual(root,custom)
        self.assertEqual(self.drive.entries[child['id']]['parents'],[root['id']])
        for _ in range(2):folders.create_root(self.conn,'SavePhoenix',default=True)
        self.drive.calls.clear()
        with self.assertRaises(folders.ChooseRoot):self.prepare()
        for change in (dict(account='B'),dict(category='documents'),dict(key='c'*64)):
            with self.assertRaises(ValueError):self.prepare(**change)
        self.assertFalse(any(c[0]=='post' for c in self.drive.calls))
        with patch('nube.sync') as sync:
            with self.assertRaises(ValueError):
                intercambio.exchange(dict(self.g,cloud=str(self.home)),self.conn,lambda:None)
            sync.assert_not_called()

    def test_blocked_root_never_gets_a_child(self):
        folders.default_root(self.conn,'A')
        self.drive.calls.clear()
        with self.assertRaises(PermissionError):
            folders.prepare_game(self.conn,self.g,lambda:None,allowed=lambda *_:False)
        self.assertTrue(all(c[0]=='get' for c in self.drive.calls))

    def test_prepared_multilocation_roundtrip(self):
        root,child=self.prepare()
        def device(name):
            base=self.home/name
            rows=[]
            for label in ('progress','settings'):
                path=base/label
                path.mkdir(parents=True)
                rows.append(dict(path=str(path),kind='folder',label=label))
            (base/'cache').mkdir()
            return dict(account='A',key=self.g['key'],game_key=self.g['key'],
                        game_name=name,drive_root=root['id'],drive_folder=child['id'],
                        save=rows[0]['path'],locations=rows,cloud=str(base/'cache'))
        source=device('PC')
        target=device('Go')
        for row in source['locations']:
            (Path(row['path'])/'data').write_text(row['label'])
        app.backup(source)
        folders.sync(self.conn,source)
        archive,=self.drive.payloads
        self.assertEqual(self.drive.entries[archive]['parents'],[child['id']])
        self.assertEqual(self.drive.entries[archive]['name'],source['id'])
        folders.sync(self.conn,target)
        app.restore(target,Path(target['cloud'])/source['id'])
        for row in target['locations']:
            self.assertEqual((Path(row['path'])/'data').read_text(),row['label'])

    def test_lost_response_reuses_root_and_child(self):
        post=self.drive.post
        def lost(*args,**kwargs):
            post(*args,**kwargs)
            raise ConnectionError
        with patch.object(self.drive,'post',side_effect=lost):
            for _ in range(2):
                with self.assertRaises(ConnectionError):self.prepare()
        self.prepare()
        self.assertEqual(len(self.drive.entries),2)
        self.assertEqual(sum(c[0]=='post' for c in self.drive.calls),2)

    def test_tk_login_add_offline_reconnect(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        paths=[self.home/n for n in ('game','local','offline')]
        for p in paths:p.mkdir()
        def tree(parent):
            for child in parent.winfo_children():
                yield child
                yield from tree(child)
        def button(text):
            return next((w for w in tree(root) if isinstance(w,(ttk.Button,ttk.Checkbutton,ttk.Radiobutton)) and w.cget('text')==text),None)
        def wait(predicate):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('Timeout')
        def later(label):
            if button(label):button(label).invoke()
            else:root.after(15,lambda:later(label))
        def add(name,drive=True):
            def editor():
                pane=root.grab_current()
                next(w for w in tree(pane) if type(w) is ttk.Entry).insert(0,name)
                button('+ Carpeta').invoke()
                if drive:button('Sincronizar copias').invoke()
                button('Guardar configuración').invoke()
            root.after(30,lambda:button('Agregar juego').invoke())
            root.after(120,editor)
            button('Agregar').invoke()
        calls=[]
        post=self.drive.post
        def delayed(*args,**kwargs):
            calls.append(threading.current_thread() is not threading.main_thread())
            time.sleep(.2)
            return post(*args,**kwargs)
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch.object(app,'monitor_supported',return_value=False),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(filedialog,'askdirectory',side_effect=list(map(str,paths))),
              patch.object(messagebox,'showerror') as error,
              patch.object(self.drive,'post',side_effect=delayed)):
            app.main()
            root.update()
            root.after(50,lambda:later('Usar carpeta SavePhoenix'))
            button('Conectar con Google').invoke()
            wait(lambda:db.root_for('A'))
            delay=[]
            root.after(300,lambda:delay.append(True))
            wait(lambda:delay)
            add('Demo')
            self.assertTrue(db.load_games()['Demo']['folder_pending'])
            ticks=[]
            root.after(60,lambda:ticks.append(len(self.drive.entries)))
            wait(lambda:db.load_games()['Demo'].get('drive_folder'))
            self.assertEqual(ticks,[1])
            self.assertEqual(calls,[True,True])
            self.assertFalse(self.drive.payloads)
            self.drive.calls.clear()
            add('Local',False)
            self.assertFalse(self.drive.calls)
            with patch.object(self.drive,'get',side_effect=ConnectionError):
                add('Offline')
                done=[]
                root.after(350,lambda:done.append(True))
                wait(lambda:done)
            self.assertTrue(db.load_games()['Offline']['folder_pending'])
            button('Conectar con Google').invoke()
            wait(lambda:db.load_games()['Offline'].get('drive_folder'))
            self.assertEqual(len(self.drive.entries),3)
            self.assertFalse(self.drive.payloads)
            (paths[2]/'level').write_text('demo')
            with patch.object(messagebox,'askokcancel',return_value=True):
                button('Respaldar ahora').invoke()
            saved=db.load_games()['Offline']
            self.assertEqual(saved['mode'],'manual')
            self.assertTrue(saved['pending_upload'])
            self.assertTrue((Path(saved['cloud'])/saved['id']).is_file())
            self.assertFalse(self.drive.payloads)
            self.assertTrue(any(isinstance(w,ttk.Label) and 'sincronización pendiente' in w.cget('text')
                                for w in tree(root)))
            button('Sincronizar y actualizar historial').invoke()
            self.assertEqual(len(self.drive.payloads),1)
            self.assertFalse(db.load_games()['Offline'].get('pending_upload'))
            error.assert_not_called()
