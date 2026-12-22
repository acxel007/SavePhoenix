import os
from pathlib import Path
import tempfile
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import unittest
import weakref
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

    def test_library_rejects_unsupported_codec_even_with_matching_drive_checksum(self):
        import zipfile
        g=self.games['A']
        _,version,_=self.preview('A')
        path=Path(g['cloud'])/version
        with zipfile.ZipFile(path) as z:
            metadata=z.read('index.json')
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('index.json',metadata)
            z.writestr('data/slot',b'A',compress_type=zipfile.ZIP_BZIP2)
        drive=self.conn[0]
        tag,=[k for k,row in drive.entries.items() if row['name']==version]
        raw=path.read_bytes()
        drive.archive(tag,version,raw,g['key'],g['drive_folder'])
        with patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('opened a member')):
            with self.assertRaises(ValueError):self.preview('A')
        self.assertEqual(path.read_bytes(),raw)
        self.assertFalse(list(Path(g['save']).iterdir()))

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

    def test_french_account_and_library(self):
        self.localized_library('fr','Google Drive connecté.','Utilisateur actuel',
                               ('Se déconnecter','Changer de compte Google','Créer un compte Google'),
                               'Bibliothèque Drive','Restaurer la sélection','Sélectionner les jeux prêts')

    def test_german_account_and_library(self):
        self.localized_library('de','Google Drive verbunden.','Aktueller Benutzer',
                               ('Abmelden','Google-Konto wechseln','Google-Konto erstellen'),
                               'Drive-Bibliothek','Auswahl wiederherstellen','Alle bereiten Spiele auswählen')

    def test_chinese_account_and_library(self):
        self.localized_library('zh-CN','已连接 Google Drive。','当前用户',
                               ('退出登录','切换 Google 账号','创建 Google 账号'),
                               'Drive 备份库','恢复所选游戏','全选已就绪的游戏')

    def test_japanese_account_and_library(self):
        self.localized_library('ja','Google ドライブに接続しました。','現在のユーザー',
                               ('ログアウト','Google アカウントを切り替え','Google アカウントを作成'),
                               'ドライブのライブラリ','選択したゲームを復元','準備完了のゲームをすべて選択')

    def localized_library(self,lang,status,user,actions,library,restore,select):
        import gc
        from test_main_window import descendants
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.save_games(self.games)
        db.save_root('A','chosen','Demo')
        db.remember_account('A')
        db.library_seen('A',mark=True)
        db.close()

        def button(title):
            return next((w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==title),None)
        def wait(predicate):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('Localized UI timeout')
        with (patch('idiomas.current',lang),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch('nube.connect',return_value=self.conn),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False)):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            wait(lambda:any(isinstance(w,ttk.Label) and status in w['text']
                            for w in descendants(root)))
            avatar=button(user)
            avatar.invoke()
            root.update()
            for title in actions:
                self.assertTrue(button(title).winfo_viewable())
            avatar.invoke()
            button(library).invoke()
            wait(lambda:button(restore))
            pane=root.grab_current()
            self.assertEqual(pane.title(),library)
            boxes=[w for w in descendants(pane) if isinstance(w,ttk.Checkbutton)]
            self.assertEqual(len(boxes),5)
            self.assertTrue(all(w.instate(['!selected']) for w in boxes))
            self.assertLessEqual(pane.winfo_reqwidth(),root.winfo_screenwidth())
            self.assertLessEqual(pane.winfo_reqheight(),root.winfo_screenheight()-50)
            button(select).invoke()
            self.assertTrue(any(w.instate(['selected']) for w in boxes))
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
            error.assert_not_called()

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

        variables=[]
        boolean=tk.BooleanVar
        def track_variable(master=None,*args,**kwargs):
            var=boolean(master,*args,**kwargs)
            if isinstance(master,tk.Toplevel):
                variables.append(weakref.ref(var))
            return var

        def finish():
            wait(lambda:any(isinstance(w,ttk.Label) and str(w.cget('text')).startswith('Revisá el resultado')
                            for w in widgets(root)))
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
            # Closed dialogs must release Tk variables before another worker can collect them.
            self.assertTrue(variables)
            self.assertFalse(any(ref() is not None for ref in variables))
            variables.clear()

        def slot(name):return Path(self.games[name]['save'])/'slot'
        action='Restaurar seleccionados'
        with (patch.object(tk,'BooleanVar',track_variable),patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(messagebox,'askyesno',return_value=True) as confirm,
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False)):
            with patch('first_use.pending', return_value=(False, False)):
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
            with patch.object(messagebox,'askyesno',return_value=False) as decline:
                button(action).invoke()
                decline.assert_called_once()
                self.assertTrue(boxes()[0].instate(['selected']))
                self.assertFalse(slot('A').exists())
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

    def test_legacy_only_missing_fields(self):
        original=self.games['A']
        item=self.items['A']
        for fields in [('game_id',),('drive_folder',),('game_id','drive_folder')]:
            profile={k:v for k,v in original.items() if k not in fields}
            games={'Alias':profile}
            with self.assertRaises(app.IncompleteLink):
                app.library_candidate(games,item,self.conn,lambda:None)
            _,_,patch_ids=app.library_link(games,item,self.conn,lambda:None)
            self.assertEqual(dict(profile,**patch_ids),original)
            self.assertEqual(set(patch_ids),set(fields))
        for change in (dict(account='B'),dict(drive_root='other'),dict(key='c'*64),
                       dict(game_key='b'*64),dict(game_id='c'*64),dict(drive_folder='wrong'),
                       dict(drive_folder=''),dict(game_id=None),dict(pending_upload=True)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                app.library_link({'Demo':dict(profile,**change)},item,self.conn,lambda:None)
        with self.assertRaises(ValueError):
            app.library_link(dict(A=profile,B=profile),item,self.conn,lambda:None)
        drive=self.conn[0]
        drive.folder('duplicate','Alias','chosen',drive.entries[item['drive_folder']]['appProperties'])
        with self.assertRaises(ValueError):
            app.library_link(games,item,self.conn,lambda:None)
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in drive.calls))

    def test_pl01_repair_in_tk(self):
        import gc
        import intercambio
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        db.library_seen('A',mark=True)
        # Reproduce PL01: backup and exchange on this same PC, no saved folder ID.
        g=self.games['A'].copy()
        app.apply_ready(g,self.preview('A')[1],lambda:None)
        g.pop('drive_folder')
        g.update(device='Demo',game_name='Example',on_exit=False)
        slot=Path(g['save'])/'slot'
        slot.write_text('example')
        app.backup(g)
        intercambio.exchange(g,self.conn,lambda:None,db=db)
        self.assertNotIn('drive_folder',g)
        g.pop('pending_upload')
        g['synced_id']=g['id']
        db.save_games({'Example':g})
        drive=self.conn[0]
        drive.calls.clear()
        cache=Path(g['cloud'])
        original={p.name:p.read_bytes() for p in cache.iterdir()}
        def tree(w):
            for child in w.winfo_children():
                yield child
                yield from tree(child)
        def button(text):
            return next((w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==text),None)
        def label(text):
            return any(isinstance(w,ttk.Label) and text in w.cget('text') for w in tree(root))
        def wait(check):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if check():return
                time.sleep(.01)
            self.fail('timeout')
        def close():
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn) as login,
              patch.object(messagebox,'askyesno',side_effect=[False,True,True]),
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False),
              patch.object(app,'restore') as restore,patch('nube.sync') as sync):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            wait(lambda:login.called and label('Google Drive conectado.'))
            for changed in (True,False):
                button('Biblioteca de Drive').invoke()
                wait(lambda:button('Reparar vínculo'))
                self.assertTrue(button('Restaurar seleccionados').instate(['disabled']))
                if changed:
                    button('Reparar vínculo').invoke()
                    self.assertEqual(db.load_games()['Example'],g)
                    db.remember_account('B')
                button('Reparar vínculo').invoke()
                if changed:
                    wait(lambda:label('No se pudo verificar la biblioteca'))
                    self.assertEqual(db.load_games()['Example'],g)
                    db.remember_account('A')
                else:
                    wait(lambda:label('Vínculo reparado.'))
                    self.assertEqual(db.load_games()['Example'],dict(g,drive_folder=self.items['A']['drive_folder']))
                close()
            button('Biblioteca de Drive').invoke()
            wait(lambda:label('Sin versión nueva elegible'))
            self.assertTrue(button('Seleccionar todos los listos').instate(['disabled']))
            self.assertIsNone(button('Reparar vínculo'))
            close()
            restore.assert_not_called()
            sync.assert_not_called()
            error.assert_not_called()
        self.assertEqual(original,{p.name:p.read_bytes() for p in cache.iterdir()})
        self.assertEqual(slot.read_text(),'example')
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in drive.calls))

    def test_repair_does_not_overwrite_changed_profile(self):
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        old=self.games['A'].copy()
        folder=old.pop('drive_folder')
        changed=dict(old,drive_folder='another')
        db.save_games({'Example':changed})
        with self.assertRaises(PermissionError):
            db.complete_drive_link('Example',old,dict(drive_folder=folder))
        self.assertEqual(db.load_games()['Example'],changed)
        with self.assertRaises(ValueError):
            db.complete_drive_link('Example',changed,dict(drive_folder=folder))
