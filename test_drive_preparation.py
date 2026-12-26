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

    def test_expired_manual_sync(self):
        self.expiration('es', 'manual')

    def test_expired_background_sync(self):
        self.expiration('en', 'background')

    def test_expired_startup(self):
        self.expiration('en', 'startup')

    def test_expired_library(self):
        self.expiration('es', 'library')

    def test_expired_folder(self):
        self.expiration('en', 'folder')

    def test_expired_not_confused_with_quota(self):
        self.expiration('en', 'quota')

    def test_expired_not_confused_with_offline(self):
        self.expiration('es', 'offline')

    def test_expired_steam_poll(self):
        self.expiration('en','steam')

    def test_expired_welcome(self):
        self.expiration('es','wizard')

    def test_steam_offline_keeps_session(self):
        self.expiration('en','steam_offline')

    def test_welcome_403_keeps_session(self):
        self.expiration('es','wizard_quota')

    def expiration(self, language, phase):
        import gc
        from unittest.mock import MagicMock
        from test_main_window import descendants
        from test_drive_folders import Reply
        import idiomas
        try:
            from google.auth.exceptions import RefreshError
            from requests.exceptions import HTTPError, ConnectionError as Offline
        except ImportError:
            self.skipTest('Optional Drive libraries unavailable')
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        self.addCleanup(db.close)
        parent,child=self.prepare()
        db.remember_account('A')
        for account in ('A','B'):db.profile_name(account,'Demo')
        wizard=phase.startswith('wizard')
        steam=phase.startswith('steam')
        if not wizard:db.save_root('A',parent['id'],'SavePhoenix')
        if steam:db.steam_setting('A',parent['id'],enabled=True)
        db.library_seen('A',mark=True)
        save=self.home/'game'
        save.mkdir()
        slot=save/'level'
        slot.write_text('original')
        g=dict(self.g,save=str(save),cloud=str(self.home/'cache'),mode='manual',
               on_exit=False,drive_root=parent['id'],drive_folder=child['id'])
        del g['folder_pending'],g['pending_default']
        Path(g['cloud']).mkdir()
        app.backup(g)
        folders.sync(self.conn,g)
        g.pop('pending_upload')
        g['synced_id']=g['id']
        first=g['id']
        slot.write_text('second')
        if phase in ('startup','folder'):app.backup(g)
        if phase=='folder':g['folder_pending']=True
        db.save_games({'Demo':g})
        client=self.home/'client.json'
        client.write_text('{"installed":{"client_id":"demo.apps.googleusercontent.com","client_secret":"fake"}}')
        vault,flow,session,request,credentials=[MagicMock() for _ in range(5)]
        vault.get_password.return_value='synthetic'
        token=credentials.return_value
        token.refresh_token='synthetic'
        expired=RefreshError('private',{'error':'invalid_grant'})
        if phase=='startup':token.refresh.side_effect=expired
        def get(url,**kw):
            if url.endswith('/about'):return Reply({'user':{'permissionId':'A'}})
            return self.drive.get(url,**kw)
        session.return_value.get.side_effect=get
        session.return_value.post.side_effect=self.drive.post
        def click(key):
            next(w for w in descendants(root) if isinstance(w,ttk.Button)
                 and w['text']==idiomas.tr(key)).invoke()
        def shown(key):
            return any(isinstance(w,ttk.Label) and idiomas.tr(key) in w['text'] for w in descendants(root))
        def wait(condition):
            end=time.monotonic()+6
            while time.monotonic()<end:
                root.update()
                if condition():return
                time.sleep(.02)
            self.fail('Timeout: '+phase)
        after=root.after
        def schedule(ms,fn,*args):
            return after(100 if fn.__name__=='watch_tick' and ms==3500 else ms,fn,*args)
        sync='Sincronizar y actualizar historial'
        authorize='Volvé a autorizar Google Drive.'
        with (patch.object(idiomas,'current',language),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(root,'after',schedule),
              patch.object(app,'monitor_supported',return_value=phase not in ('manual','library')),
              patch('nube.credentials_path',return_value=client),
              patch('nube._oauth_components',return_value=(vault,flow,session,request,credentials)),
              patch('nube._browser_login',return_value=token) as browser,
              patch.object(messagebox,'askokcancel',return_value=True),
              patch.object(messagebox,'showerror') as error):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            if steam or wizard:
                failure={'steam':expired,'steam_offline':Offline(),'wizard_quota':HTTPError(
                    response=MagicMock(status_code=403))}.get(phase,HTTPError(response=MagicMock(status_code=401)))
                snapshot=db.load_games()
                with patch('steam_local.idle',return_value=True),patch.object(self.drive,'get',side_effect=failure) as attempts:
                    if wizard:
                        wait(lambda:shown('Google Drive conectado.'))
                        def choose():
                            pane=root.grab_current()
                            if pane is None:
                                after(30,choose)
                                return
                            pane.after(550,lambda:click('Cancelar'))
                            click('Elegir una carpeta existente')
                        after(350,choose)
                        click('Conectar con Google')
                    wait(lambda:attempts.called and root.grab_current() is None)
                    elapsed=[]
                    after(350,lambda:elapsed.append(True))
                    wait(lambda:elapsed)
                    attempts.assert_called_once()
                self.assertEqual(browser.call_count,int(wizard))
                self.assertEqual(db.last_account(),'A')
                self.assertEqual(db.root_for('A'),None if wizard else dict(id=parent['id'],name='SavePhoenix'))
                self.assertEqual(db.load_games(),snapshot)
                self.assertEqual(slot.read_text(),'second')
                self.assertEqual((Path(g['cloud'])/first).read_bytes(),next(iter(self.drive.payloads.values())))
                self.assertEqual(shown(authorize),phase in ('steam','wizard'))
                if phase in ('steam','wizard'):
                    self.assertFalse(shown('Google Drive conectado.'))
                    self.assertFalse(shown('Copias sincronizadas con Google Drive.'))
                    click(sync)
                    token.refresh.assert_called_once()
                else:
                    self.assertTrue(shown('Google Drive conectado.'))
                return
            if phase=='folder':
                with patch.object(self.drive,'get',side_effect=expired):
                    wait(lambda:shown(authorize))
                self.assertTrue(db.load_games()['Demo']['folder_pending'])
            elif phase in ('quota','offline'):
                wait(lambda:shown('Google Drive conectado.'))
                failure=Offline() if phase=='offline' else HTTPError(response=MagicMock(status_code=403))
                with patch.object(self.drive,'get',side_effect=failure) as attempts:
                    click('Respaldar ahora')
                    wait(lambda:shown('Error de sincronización. Se reintentará.'))
                    elapsed=[]
                    after(350,lambda:elapsed.append(True))
                    wait(lambda:elapsed)
                    attempts.assert_called_once()
                self.assertFalse(shown(authorize))
                session.return_value.close.assert_not_called()
                browser.assert_not_called()
                self.assertTrue(db.load_games()['Demo']['pending_upload'])
                click(sync)
                self.assertEqual(len(self.drive.payloads),2)
                return
            elif phase!='startup':
                wait(lambda:shown('Google Drive conectado.'))
                with patch.object(self.drive,'get',side_effect=expired if phase=='manual' else
                                  HTTPError(response=MagicMock(status_code=401))):
                    click('Respaldar ahora')
                    if phase=='manual':click(sync)
                    if phase=='library':click('Biblioteca de Drive')
                    wait(lambda:shown(authorize))
                    if phase=='library':
                        pane=root.grab_current()
                        self.assertTrue(shown('Cerrá la biblioteca y volvé a conectar Google Drive.'))
                        self.assertTrue(next(w for w in descendants(pane) if isinstance(w,ttk.Button) and w['text']=='Actualizar').instate(['disabled']))
                        pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
                        self.assertFalse(pane.winfo_exists())
                session.return_value.close.assert_called_once()
            else:
                wait(lambda:shown(authorize))
            self.assertTrue(shown('Autorización vencida o revocada. Volvé a vincular Google Drive. Las copias locales siguen funcionando.'))
            self.assertFalse(shown('Copias sincronizadas con Google Drive.'))
            vault.delete_password.assert_not_called()
            self.assertNotIn('private',str(error.call_args_list))
            saved=db.load_games()['Demo']
            self.assertTrue(saved['pending_upload'])
            self.assertEqual(saved['synced_id'],first)
            self.assertEqual(db.last_account(),'A')
            self.assertEqual(db.root_for('A')['id'],parent['id'])
            self.assertEqual(len(self.drive.payloads),1)
            copies={p.name:p.read_bytes() for p in app.history(saved)}
            self.assertEqual(set(copies),{first,saved['id']})
            click(sync)
            token.refresh.assert_called_once()
            browser.assert_not_called()
            slot.write_text('untouched')
            def reconnect(owner):
                click('Conectar con Google')
                wait(lambda:db.last_account()==owner and shown('Google Drive conectado.'))
                done=[]
                after(300,lambda:done.append(True))
                wait(lambda:done)
            if phase=='background':
                other=Drive()
                other.folder('other','Other')
                db.save_root('B','other','Other')
                calls=len(self.drive.calls)
                def get_other(url,**kw):
                    if url.endswith('/about'):return Reply({'user':{'permissionId':'B'}})
                    return other.get(url,**kw)
                other_session=MagicMock()
                other_session.get.side_effect=get_other
                other_session.post.side_effect=other.post
                session.side_effect=[other_session,session.return_value]
                reconnect('B')
                error.reset_mock()
                click(sync)
                self.assertIn(idiomas.tr('Conectá la cuenta de Google original.'),error.call_args.args)
                self.assertTrue(db.load_games()['Demo']['pending_upload'])
                self.assertEqual(len(self.drive.calls),calls)
                self.assertFalse(other.payloads)
                self.assertEqual(len(other.calls),1)  # Only verification of B's root.
            reconnect('A')
            self.assertEqual(browser.call_count,2 if phase=='background' else 1)
            if phase in ('manual','library'):click(sync)
            wait(lambda:not db.load_games()['Demo'].get('pending_upload'))
            click(sync)
            final=db.load_games()['Demo']
            for key in ('account','drive_root','drive_folder','game_id','key','game_key','id'):
                self.assertEqual(final[key],saved[key])
            self.assertEqual(final['synced_id'],saved['id'])
            self.assertEqual(len(self.drive.entries),4)
            self.assertEqual({self.drive.entries[k]['name']:v for k,v in self.drive.payloads.items()},copies)
            self.assertEqual({p.name:p.read_bytes() for p in app.history(final)},copies)
            item,=folders.discover(self.conn,'A',parent['id'])
            self.assertEqual(item['drive_folder'],child['id'])
            self.assertEqual(slot.read_text(),'untouched')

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
            if button(label) and button(label).winfo_ismapped():button(label).invoke()
            else:root.after(15,lambda:later(label))
        def add(name,drive=True):
            def editor():
                pane=root.grab_current()
                next(w for w in tree(pane) if type(w) is ttk.Entry).insert(0,name)
                button('+ Carpeta').invoke()
                if drive:button('Sincronizar copias').invoke()
                button('Guardar configuración').invoke()
            # Target the category dialog, not the empty library's shortcut.
            root.after(30,lambda:next(w for w in tree(root.grab_current())
                                      if isinstance(w,ttk.Button) and w['text']=='Agregar juego').invoke())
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
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.update()
            db.profile_name(None,'Luna')
            root.after(40,lambda:later('Omitir'))
            root.after(50,lambda:later('Crear o usar SavePhoenix'))
            root.after(70,lambda:later('Confirmar creación'))
            button('Conectar con Google').invoke()
            wait(lambda:db.root_for('A'))
            self.assertFalse(ProfileDB().name_prompt('A'))
            self.assertIsNone(db.profile_name('A'))
            self.assertEqual(db.profile_name(None),'Luna')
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

    def test_default_preview_and_guard_are_read_only(self):
        self.assertIsNone(folders.default_root(self.conn,'A',create=False))
        self.assertFalse(self.drive.entries)
        def blocked():raise PermissionError()
        with self.assertRaises(PermissionError):
            folders.default_root(self.conn,'A',blocked)
        self.assertFalse(self.drive.entries)
        root=folders.default_root(self.conn,'A')
        self.assertEqual(folders.default_root(self.conn,'A',create=False),root)
        folders.create_root(self.conn,'SavePhoenix',default=True)
        with self.assertRaises(folders.ChooseRoot):
            folders.default_root(self.conn,'A',create=False)
        self.assertEqual(len(self.drive.entries),2)

    def test_tk_settings_and_interactive_welcome(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.remember_account(None)  # Start signed out so startup login cannot race interactive cancellation.
        def tree(parent):
            for child in parent.winfo_children():
                yield child
                yield from tree(child)
        def button(text):
            return next(w for w in tree(root.grab_current() or root)
                        if isinstance(w,ttk.Button) and w.cget('text')==text)
        def has(text):
            return any(isinstance(w,ttk.Label) and text in w.cget('text') for w in tree(root))
        def pump(ms):
            end=time.monotonic()+ms/1000
            while time.monotonic()<end:
                root.update()
                time.sleep(.01)
        def open_user(action):
            button('Usuario actual').invoke()
            root.update_idletasks()
            self.assertTrue(button(action).winfo_viewable())
        def modal(label,action,delay=80):
            results=[]
            def check():
                try:
                    action()
                    results.append(True)
                except Exception as exc:
                    results.append(exc)
                    if root.grab_current():root.grab_current().destroy()
            root.after(delay,check)
            button(label).invoke()
            pump(delay+150)
            self.assertTrue(results)
            if results[0] is not True:raise results[0]
        def offline():
            self.assertTrue(button('Cambiar carpeta').instate(['disabled']))
            button('Cerrar').invoke()
        def dismiss():
            self.assertTrue(has('Bienvenido'))
            self.assertTrue(button('Crear o usar SavePhoenix').winfo_ismapped())
            button('Elegir una carpeta existente').invoke()
            pump(200)
            self.assertTrue(has('No hay carpetas disponibles'))
            button('Crear o usar SavePhoenix').invoke()
            pump(200)
            self.assertTrue(button('Confirmar creación').winfo_ismapped())
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
        def change():
            self.assertTrue(has('Destino actual: Primera'))
            self.assertFalse(any(isinstance(w,ttk.Button) and 'avisos de Steam' in w['text'] for w in tree(root.grab_current())))
            button('Cambiar carpeta').invoke()
        def choose():
            button('Elegir una carpeta existente').invoke()
            pump(200)
            box=next(w for w in tree(root.grab_current()) if isinstance(w,ttk.Combobox))
            self.assertEqual(box['values'],('Segunda  ·  second',))
            box.current(0)
            button('Usar esta carpeta').invoke()
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch.object(app,'monitor_supported',return_value=False),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn) as connect,
              patch.object(messagebox,'showerror') as error):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.geometry('895x600')
            root.update()
            cfg=button('Configuración')
            self.assertGreater(cfg.winfo_width(),1)
            self.assertLessEqual(cfg.winfo_rootx()+cfg.winfo_width(),root.winfo_rootx()+root.winfo_width())
            self.assertFalse(any(isinstance(w,ttk.Button) and w.cget('text')=='Carpeta de Google Drive' for w in tree(root)))
            modal('Configuración',offline)
            db.profile_name(None,'Luna')
            with patch.object(app,'_ask_profile_name') as offer:
                connect.return_value=None
                open_user('Conectar con Google')
                button('Conectar con Google').invoke()
                pump(410)
                offer.assert_not_called()
                connect.return_value=self.conn
            initial=[]
            def accept_name():
                entry=next(w for w in tree(root.grab_current()) if isinstance(w,ttk.Entry))
                initial.append(entry.get())
                entry.insert('end',' Demo')
                button('Guardar nombre').invoke()
            prompt=app._ask_profile_name
            def answer_when_open(parent,suggestion):
                parent.after_idle(accept_name)
                return prompt(parent,suggestion)
            open_user('Conectar con Google')
            with patch.object(app,'_ask_profile_name',side_effect=answer_when_open):
                modal('Conectar con Google',dismiss,570)
            self.assertEqual(initial,['Luna'])
            self.assertEqual(ProfileDB().profile_name('A'),'Luna Demo')
            self.assertEqual(db.last_account(),'A')
            self.assertIsNone(db.root_for('A'))
            self.assertTrue(has('Configuración → Google Drive'))
            open_user('Cambiar de cuenta de Google')
            modal('Cambiar de cuenta de Google',dismiss,470)
            self.assertFalse(self.drive.entries)
            self.drive.folder('first','Primera')
            db.save_root('A','first','Primera')
            open_user('Cambiar de cuenta de Google')
            button('Cambiar de cuenta de Google').invoke()
            pump(600)
            self.assertIsNone(root.grab_current())
            self.drive.entries['first']['trashed']=True
            open_user('Cambiar de cuenta de Google')
            button('Cambiar de cuenta de Google').invoke()
            pump(600)
            self.assertTrue(has('No se pudo verificar el destino'))
            self.assertEqual(db.root_for('A')['id'],'first')
            self.drive.folder('second','Segunda')
            root.after(210,choose)
            modal('Configuración',change)
            self.assertEqual(db.root_for('A')['id'],'second')
            pump(250)
            open_user('Editar nombre')
            with patch('tkinter.simpledialog.askstring',return_value='Luna A'):
                button('Editar nombre').invoke()
            self.assertEqual(db.profile_name('A'),'Luna A')
            self.assertEqual(db.profile_name(None),'Luna')
            db.profile_name('B','Sol B')
            open_user('Cambiar de cuenta de Google')
            connect.return_value=(self.drive,dict(permissionId='B'))
            modal('Cambiar de cuenta de Google',lambda:button('Cancelar').invoke(),470)
            self.assertEqual(db.last_account(),'B')
            self.assertIsNone(db.root_for('B'))
            open_user('Cambiar de cuenta de Google')
            self.assertTrue(has('Sol B'))
            connect.return_value=self.conn
            self.drive.folder('homonym','Segunda')
            button('Cambiar de cuenta de Google').invoke()
            pump(600)
            self.assertIsNone(root.grab_current())
            self.assertEqual(db.last_account(),'A')
            self.assertEqual(db.root_for('A')['id'],'second')
            self.assertTrue(has('Luna A'))
            self.assertTrue(all(call[0]=='get' for call in self.drive.calls))
            error.assert_not_called()

    def test_first_name_atomic(self):
        import sqlite3
        db=ProfileDB()
        db.profile_name(None,'Luna')
        db.remember_account('A')
        self.assertTrue(db.name_prompt('A'))
        db.remember_account('B')
        self.assertFalse(db.name_prompt('A',answered=True,name='Wrong'))
        self.assertIsNone(db.profile_name('A'))
        db.profile_name('B','Sol')
        self.assertFalse(db.name_prompt('B'))
        db.remember_account('A')
        with db._connect() as conn:
            conn.execute("""CREATE TRIGGER fail_marker BEFORE INSERT ON meta
                            WHEN NEW.key LIKE 'profile_prompt/%'
                            BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.DatabaseError):
            db.name_prompt('A',answered=True,name='Luna A')
        self.assertIsNone(db.profile_name('A'))
        self.assertEqual(db.profile_name(None),'Luna')
        self.assertEqual(db.profile_name('B'),'Sol')
        self.assertTrue(ProfileDB().name_prompt('A'))

    def test_tk_background_reconnect_without_destination(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.remember_account('A')
        opened=[]
        def check():
            pane=root.grab_current()
            if pane:
                opened.append(pane.title())
                pane.destroy()
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch.object(app,'monitor_supported',return_value=False),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn) as connect):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.after(1300,check)
            end=time.monotonic()+1.5
            while time.monotonic()<end:
                root.update()
                time.sleep(.01)
            connect.assert_called_once_with(False,'A',allow_legacy=False)
            self.assertFalse(opened)
            self.assertIsNone(root.grab_current())
            self.assertIsNone(db.root_for('A'))
            self.assertFalse(self.drive.calls)
