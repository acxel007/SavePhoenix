import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import nube


class OAuthTests(unittest.TestCase):
    def test_browser_callback(self):
        import concurrent.futures
        import contextlib
        import http.client
        import io
        from urllib.parse import urlsplit
        try:
            from oauthlib.oauth2 import AccessDeniedError, MismatchingStateError
        except ImportError:
            self.skipTest('OAuth dependency unavailable')

        def visit(url, **kwargs):
            dest=urlsplit(flow.redirect_uri)
            self.assertEqual(dest.hostname,'127.0.0.1')
            self.assertGreater(dest.port,0)
            def request():
                with contextlib.closing(http.client.HTTPConnection(dest.hostname,dest.port,timeout=3)) as conn:
                    conn.request('GET','/?'+query)
                    response=conn.getresponse()
                    self.assertEqual(response.getheader('Cache-Control'),'no-store')
                    self.assertEqual(response.getheader('Content-Type'),'text/html; charset=utf-8')
                    self.assertIn("default-src 'none'",response.getheader('Content-Security-Policy'))
                    return response.status,response.read().decode()
            visits.append(pool.submit(request))
            return True

        for query,error in [('state=demo-state&code=private-value',None),
                            ('state=demo-state&error=access_denied&error_description=private-value',AccessDeniedError),
                            ('state=wrong&code=private-value',MismatchingStateError)]:
            with self.subTest(query=query), concurrent.futures.ThreadPoolExecutor() as pool, \
                    patch('webbrowser.get') as browser, contextlib.redirect_stderr(io.StringIO()) as logs:
                flow=self.flow.from_client_config.return_value
                flow.reset_mock()
                self.vault.reset_mock()
                flow.authorization_url.return_value=('https://example.invalid','demo-state')
                flow.credentials=self.personal
                visits=[]
                browser.return_value.open.side_effect=visit
                if error:
                    with self.assertRaises(error):
                        nube.connect(True)
                    flow.fetch_token.assert_not_called()
                    self.vault.set_password.assert_not_called()
                else:
                    nube.connect(True)
                    flow.fetch_token.assert_called_once_with(
                        authorization_response=flow.redirect_uri.replace('http:', 'https:')+'?'+query)
                    self.vault.set_password.assert_called_once()
                flow.authorization_url.assert_called_once_with(prompt='select_account consent')
                status,html=visits[0].result()
                self.assertEqual(status,400 if error else 200)
                self.assertIn('SavePhoenix',html)
                self.assertNotIn('private-value',html+logs.getvalue())
                self.assertNotIn('demo-state',html+logs.getvalue())
                self.assertNotIn('fake@example.invalid',html)

        with patch('webbrowser.get'), self.assertRaises(TimeoutError):
            nube._browser_login(flow,timeout=0.01)

    def test_return_languages(self):
        for lang,word in [('es','confirmar la conexión'),('en','confirm the connection'),('pt','confirmar a conexão'),('fr','confirmer la connexion'),('de','Verbindung zu bestätigen'),('zh-CN','确认连接'),('ja','接続を確認')]:
            with patch('idiomas.current',lang):
                self.assertIn(f'<html lang="{lang}">',nube._return_page(False,'demo').decode())
                self.assertIn(word,nube._return_page(False,'demo').decode())
                self.assertNotIn(word,nube._return_page(True,'demo').decode())

    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.client=Path(t.name)/'credentials.json'
        self.client.write_text(json.dumps({'installed':{'client_id':'demo.apps.googleusercontent.com',
                                                       'client_secret':'not-a-real-value'}}))
        self.vault=MagicMock()
        self.flow=MagicMock()
        self.session=MagicMock()
        self.request=MagicMock()
        self.credentials=MagicMock()
        self.response=self.session.return_value.get.return_value
        self.response.json.return_value={'user':{'permissionId':'A','emailAddress':'fake@example.invalid'}}
        self.personal=self.credentials.return_value
        self.personal.refresh_token='dummy-refresh'
        ctxs=[patch.object(nube,'credentials_path',return_value=self.client),
              patch.object(nube,'_oauth_components',return_value=(
                  self.vault,self.flow,self.session,self.request,self.credentials))]
        for c in ctxs:
            c.start()
            self.addCleanup(c.stop)

    def test_explicit_browser_consent_then_vault(self):
        browser=patch.object(nube,"_browser_login",return_value=self.personal)
        browser.start()
        self.addCleanup(browser.stop)
        _, user=nube.connect(True)
        self.assertEqual(user['permissionId'],'A')
        args=self.flow.from_client_config.call_args
        self.assertEqual(args.args[1],[nube.DRIVE_SCOPE])
        self.assertTrue(args.kwargs['autogenerate_code_verifier'])
        self.assertEqual(self.vault.set_password.call_args.args[1:],('drive:A','dummy-refresh'))

    def test_login_failure_categories(self):
        try:
            from oauthlib.oauth2 import AccessDeniedError
            from google.auth.exceptions import RefreshError, TransportError
            from requests.exceptions import ConnectionError, Timeout, HTTPError
        except ImportError:
            self.skipTest('Optional Google Drive libraries unavailable')
        self.assertEqual(nube.login_failure(AccessDeniedError()), 'cancelled')
        for error in (TransportError(), ConnectionError(), Timeout()):
            self.assertEqual(nube.login_failure(error), 'network')
        self.assertEqual(nube.login_failure(RefreshError('private', {'error':'invalid_grant'})),
                         'authorization')
        self.assertEqual(nube.login_failure(HTTPError(response=MagicMock(status_code=401))),
                         'authorization')
        self.assertEqual(nube.login_failure(RefreshError('private', {'error':'invalid_client'})),
                         'unknown')

    def test_startup_refresh_is_account_scoped_and_no_browser(self):
        self.vault.get_password.return_value='dummy-refresh'
        _, user=nube.connect(False,'A')
        self.assertEqual(user['permissionId'],'A')
        self.assertEqual(self.vault.get_password.call_args.args[1],'drive:A')
        self.personal.refresh.assert_called_once()
        self.flow.assert_not_called()
        self.flow.from_client_config.assert_not_called()

    def test_wrong_legacy_account_is_never_adopted(self):
        self.vault.get_password.side_effect=[None,'old-dummy']
        with self.assertRaises(ValueError): nube.connect(False,'B')
        self.vault.set_password.assert_not_called()
        self.session.return_value.close.assert_called_once()
        self.flow.from_client_config.assert_not_called()

    def test_import_copies_only_valid_desktop_configuration(self):
        target=self.client.parent/'user'/'credentials.json'
        with patch.object(nube,'user_credentials_path',return_value=target):
            nube.import_client(self.client)
            self.assertEqual(target.read_bytes(),self.client.read_bytes())
            before=target.read_bytes()
            self.client.write_text('{"web":{}}')
            with self.assertRaises(ValueError):nube.import_client(self.client)
            self.assertEqual(target.read_bytes(),before)

    def test_desktop_export_boundary_and_fingerprint(self):
        import hashlib
        data=json.loads(self.client.read_bytes())
        data['installed'].update(project_id='qa-123', auth_uri='https://accounts.google.com/o/oauth2/auth',
            token_uri='https://oauth2.googleapis.com/token',
            auth_provider_x509_cert_url='https://www.googleapis.com/oauth2/v1/certs',
            redirect_uris=['urn:ietf:wg:oauth:2.0:oob','http://localhost'])
        raw=json.dumps(data).encode('utf-8-sig').ljust(65536)
        self.client.write_bytes(raw)
        target=self.client.parent/'user'/'credentials.json'
        with patch.object(nube,'user_credentials_path',return_value=target):
            nube.import_client(self.client)
            with patch.object(Path,'replace',side_effect=AssertionError):
                nube.import_client(self.client)
            self.assertEqual(nube.client_service(target),'PartidasPG-'+hashlib.sha256(raw).hexdigest())
            self.client.write_bytes(raw+b' ')
            with self.assertRaises(ValueError):nube.import_client(self.client)
            self.assertEqual(target.read_bytes(),raw)
            self.assertEqual(self.client.read_bytes(),raw+b' ')
            self.assertFalse(self.vault.mock_calls)

    def test_reject_mixed_or_ambiguous_before_writing(self):
        import diagnostico
        target=self.client.parent/'user'/'credentials.json'
        data=json.loads(self.client.read_bytes())
        raw=json.dumps(data)
        bad=[raw.replace('{','{"installed":{},',1),raw.replace('"client_id"', '"client_id":"x","client_id"'),
             '{"installed":',json.dumps(dict(data,web={})),json.dumps(dict(data,type='service_account'))]
        for key in ('refresh_token','access_token','private_key','token_uri','redirect_uris','extra'):
            bad.append(json.dumps(dict(installed=dict(data['installed'],**{key:'private-fixture'}))))
        with patch.object(nube,'user_credentials_path',return_value=target):
            for item in bad:
                self.client.write_text(item)
                with self.assertRaises(ValueError) as err:nube.import_client(self.client)
                self.assertNotIn('private-fixture',str(err.exception))
                self.assertFalse(target.parent.exists())
                with self.assertRaises(ValueError):nube.connect(False,'A')
            self.assertFalse(self.vault.mock_calls)
            self.assertNotIn('private-fixture',diagnostico.report_text('QA'))

    def test_protect_destination_and_failed_publication(self):
        import errno, os
        target=self.client.parent/'user'/'credentials.json'
        target.parent.mkdir()
        with patch.object(nube,'user_credentials_path',return_value=target):
            target.write_bytes(b'unrelated')
            import idiomas
            with patch.object(idiomas,'current','es'), self.assertRaisesRegex(ValueError,'cliente OAuth anterior'):
                nube.import_client(self.client)
            self.assertEqual(target.read_bytes(),b'unrelated')
            prior=self.client.read_bytes()+b' '
            target.write_bytes(prior)
            alias=self.client.parent/'alias'
            os.link(target,alias)
            with self.assertRaises(OSError):nube.import_client(self.client)
            alias.unlink()
            for owner,name in [(os,'fsync'),(Path,'replace')]:
                with patch.object(owner,name,side_effect=OSError(errno.ENOSPC,'fixture')):
                    with self.assertRaises(OSError):nube.import_client(self.client)
                self.assertEqual(target.read_bytes(),prior)
                self.assertEqual(list(target.parent.iterdir()),[target])

    @unittest.skipIf(nube.os.name=='nt','requires symlink privilege')
    def test_redirected_target_or_ancestor(self):
        root=self.client.parent
        link=root/'link'
        link.symlink_to(root,target_is_directory=True)
        alias=root/'alias'
        alias.symlink_to(self.client)
        for target in (link/'user'/'credentials.json',alias):
            with patch.object(nube,'user_credentials_path',return_value=target):
                with self.assertRaises(OSError):nube.import_client(self.client)
        self.assertFalse((root/'user').exists())
        self.assertTrue(alias.is_symlink())

    def test_tk_import_without_game(self):
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
        import idiomas, Partidas
        from test_main_window import descendants
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        home=self.client.parent
        with (patch.dict(nube.os.environ,LOCALAPPDATA=str(home)),patch.object(Path,'home',return_value=home),
              patch.object(idiomas,'current','es'),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(nube,'credentials_path',side_effect=nube.user_credentials_path),
              patch.object(nube,'connect') as connect,
              patch.object(messagebox,'showerror') as error,patch.object(messagebox,'askyesno',return_value=True) as ask,
              patch.object(filedialog,'askopenfilename',return_value=str(self.client)) as select):
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            root.update()
            def button(parent,label):
                return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w['text']==label)
            def choose():
                visible=[]
                def click():
                    pane=root.grab_current()
                    try:
                        control=button(pane,'Importar cliente OAuth de Google')
                        visible.append(control.winfo_ismapped() and control.winfo_rooty()+control.winfo_height()
                                       <=root.winfo_screenheight())
                        control.invoke()
                    finally:
                        if pane and pane.winfo_exists():pane.destroy()
                root.after(100,click)
                button(root,'Configuración').invoke()
                self.assertEqual(visible,[True])
            target=nube.user_credentials_path()
            raw=self.client.read_bytes()
            self.client.write_text('{"web":{}}')
            choose()
            error.assert_called_once()
            self.assertFalse(target.exists())
            self.client.write_bytes(raw)
            # Simulate startup retry callbacks in both nested native dialog loops.
            target.parent.mkdir(exist_ok=True)
            previous=raw+b' '
            target.write_bytes(previous)
            attempts=[]
            def nested(value):
                def callback(*args,**kwargs):
                    attempts.append(value)
                    root.after_idle(button(root,'Reintentar conexión').invoke)
                    root.update()
                    if isinstance(value,Exception):raise value
                    return value
                return callback
            with patch('threading.Thread') as worker:
                select.side_effect=nested('')
                choose()
                worker.assert_not_called()
                select.side_effect=nested(str(self.client))
                for answer in (False,OSError('fixture')):
                    ask.side_effect=nested(answer)
                    choose()
                    worker.assert_not_called()
                    self.assertEqual(target.read_bytes(),previous)
                self.assertEqual(len(attempts),5)
                self.assertEqual(error.call_count,2)
                ask.side_effect=nested(True)
                choose()
                worker.assert_not_called()
                self.assertEqual(len(attempts),7)
            select.side_effect=ask.side_effect=None
            ask.reset_mock()
            error.reset_mock()
            self.assertEqual(target.read_bytes(),raw)
            before=target.stat()
            choose()
            ask.assert_called_once()
            select.return_value=''
            choose()
            self.assertTrue(nube.os.path.samestat(before,target.stat()))
            error.assert_not_called()
            connect.assert_not_called()

    def test_startup_shows_current_user_only_after_verified_refresh(self):
        import os
        import tkinter as tk
        from tkinter import ttk
        import idiomas, Partidas
        from perfil_db import ProfileDB

        home=self.client.parent
        with patch.dict(os.environ,LOCALAPPDATA=str(home)), patch.object(Path,'home',return_value=home), \
             patch.object(idiomas,'current','es'), patch('arcade.GameLibrary'), patch('arcade.shell') as shell, \
             patch.multiple(tk,Tk=MagicMock(),Listbox=MagicMock(),BooleanVar=MagicMock()), \
             patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),
                            Button=MagicMock(),Checkbutton=MagicMock(),Combobox=MagicMock()), \
             patch('threading.Thread') as worker:
            worker.side_effect=lambda target,**kw: MagicMock(start=target)
            for remembered,secret in ((False,None),(True,None),(True,'dummy-refresh')):
                self.vault.get_password.return_value=secret
                if remembered:
                    db=ProfileDB()
                    db.remember_account('A')
                    db.close()
                window=tk.Tk.return_value
                window.after.side_effect=lambda delay,callback: callback() if delay in (700,300) else None
                ttk.Label.reset_mock()
                with patch('first_use.pending', return_value=(False, False)):
                    Partidas.main()
                texts=[c.kwargs.get('text') for c in ttk.Label.return_value.config.call_args_list]
                expected=('No se encontró la sesión guardada. Elegí «Conectar con Google».'
                          if remembered else 'Modo local')
                self.assertEqual(sum(c.kwargs.get('text')=='Usuario actual'
                                     for c in ttk.Label.call_args_list),1)
                if remembered:
                    self.assertIn('Reconectando con Google…',texts)
                if secret:
                    self.personal.refresh.assert_called_once()
                    self.assertLess(texts.index('Reconectando con Google…'),texts.index('fake@example.invalid'))
                else:
                    self.assertNotIn('fake@example.invalid',texts)
                    self.assertEqual(texts[-1],expected)
                with patch.object(nube,'connect') as connect:
                    shell.return_value.profile.choose('robot')
                    connect.assert_not_called()
                self.assertEqual(ProfileDB().avatar('A' if remembered else None),'robot')
                self.vault.get_password.assert_called()
                self.flow.from_client_config.assert_not_called()

    def test_logout_waits_for_login_and_upload_then_survives_vault_failure(self):
        import os
        import tkinter as tk
        from tkinter import messagebox, ttk
        import idiomas, Partidas
        from perfil_db import ProfileDB

        home=self.client.parent
        save,cache=home/'save',home/'cache'
        save.mkdir()
        cache.mkdir()
        buttons,timers,workers={},{},{}
        window=MagicMock()
        window.grab_current.return_value=None
        window.after.side_effect=lambda ms,fn:timers.update({ms:fn})
        def button(*args,**kw):
            buttons[kw['text']]=kw['command']
            return MagicMock()
        def thread(*,target,name,daemon):
            return MagicMock(start=lambda:workers.update({name:target}))
        with patch.dict(os.environ,LOCALAPPDATA=str(home)), patch.object(Path,'home',return_value=home), \
             patch.object(idiomas,'current','es'), patch('arcade.GameLibrary'), patch('arcade.shell'), \
             patch.object(Partidas,'monitor_supported',return_value=True), \
             patch.multiple(tk,Tk=lambda:window,Listbox=MagicMock(),BooleanVar=MagicMock()), \
             patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),
                            Button=button,Checkbutton=button,Combobox=MagicMock()), \
             patch('threading.Thread',side_effect=thread), patch('intercambio.exchange') as exchange, \
             patch.object(messagebox,'askyesno',return_value=True) as confirm, \
             patch.object(messagebox,'showerror') as error, patch.object(messagebox,'showwarning') as warning:
            db=ProfileDB()
            db.remember_account('A')
            db.save_games({'Demo':dict(account='A',key='a'*64,save=str(save),cloud=str(cache),
                                      mode='manual',pending_upload=True)})
            self.vault.get_password.return_value='dummy-refresh'
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            timers[700]()
            buttons['Cerrar sesión']()
            confirm.assert_not_called()
            workers['SavePhoenix-OAuth']()
            timers[300]()
            timers[500]()
            buttons['Cerrar sesión']()
            buttons['Cambiar de cuenta de Google']()
            self.assertEqual(error.call_count,3)
            confirm.assert_not_called()
            self.session.return_value.close.assert_not_called()
            workers['SavePhoenix-Sync']()
            exchange.assert_called_once()
            timers[3500]()
            self.vault.delete_password.side_effect=OSError('private')
            buttons['Cerrar sesión']()
            self.session.return_value.close.assert_called_once()
            warning.assert_called_once()
            self.assertNotIn('private',str(warning.call_args))
            self.assertFalse(ProfileDB().allows_drive())
            timers.clear()
            workers.clear()
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            self.assertNotIn(700,timers)
            timers[500]()
            self.assertFalse(workers)
            self.flow.from_client_config.assert_not_called()

    def test_missing_credentials_never_opens_browser_at_startup(self):
        self.client.unlink()
        self.assertIsNone(nube.connect(False,'A'))
        self.flow.from_client_config.assert_not_called()

    def test_forget_only_current_account_and_never_read_legacy_on_switch(self):
        browser=patch.object(nube,"_browser_login",return_value=self.personal)
        browser.start()
        self.addCleanup(browser.stop)
        session,_=nube.connect(True)
        service=self.vault.set_password.call_args.args[0]
        self.vault.get_password.side_effect=['stored',None]
        nube.forget_account('A',session)
        self.vault.delete_password.assert_called_once_with(service,'drive:A')
        self.vault.get_password.reset_mock()
        self.vault.get_password.side_effect=[None,'legacy']
        self.assertIsNone(nube.connect(False,'B',allow_legacy=False))
        self.vault.get_password.assert_called_once_with(service,'drive:B')
        self.personal.refresh.assert_not_called()

    def test_changed_client_cannot_refresh_previous_session(self):
        store={}
        self.vault.set_password.side_effect=lambda service,key,value:store.update({(service,key):value})
        self.vault.get_password.side_effect=lambda service,key:store.get((service,key))
        browser=patch.object(nube,"_browser_login",return_value=self.personal)
        browser.start()
        self.addCleanup(browser.stop)
        nube.connect(True)
        self.client.write_bytes(self.client.read_bytes().replace(b'demo.apps',b'other.apps'))
        self.assertIsNone(nube.connect(False,'A'))
        self.personal.refresh.assert_not_called()
        self.flow.from_client_config.assert_called_once()


class PortableDesktopTests(unittest.TestCase):
    def test_owner_export_and_advanced_override(self):
        import os
        from build_windows.portable_build import desktop_resource
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,LOCALAPPDATA=td,
                SAVEPHOENIX_PORTABLE_HOME=td,SAVEPHOENIX_PROJECT_ID='qa'), \
                patch.object(nube,'__file__',str(Path(td)/'nube.py')):
            source=Path(td)/'input.json'
            os.environ['SAVEPHOENIX_DESKTOP_JSON']=str(source)
            with self.assertRaises(ValueError):desktop_resource()
            data=dict(project_id='qa',client_id='123-test.apps.googleusercontent.com',
                      client_secret='test-only',auth_uri='https://example.invalid')
            for invalid in ({'web':data},{'installed':dict(data,project_id='other')},
                            {'installed':dict(data,client_id='invalid')}):
                source.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):desktop_resource()
            source.write_text(json.dumps({'installed':data}))
            resource=Path(td)/'credentials.desktop.json'
            resource.write_bytes(desktop_resource())
            self.assertEqual(nube.credentials_path(),resource)
            self.assertEqual(set(json.loads(resource.read_bytes())['installed']),{'client_id','client_secret'})
            self.assertFalse(nube.user_credentials_path().exists())
            with self.assertRaises(ValueError):nube.import_client(source)
            data['auth_uri']='https://accounts.google.com/o/oauth2/auth'
            source.write_text(json.dumps({'installed':data}))
            nube.import_client(source)
            self.assertEqual(nube.credentials_path(),nube.user_credentials_path())

if __name__=='__main__': unittest.main()
