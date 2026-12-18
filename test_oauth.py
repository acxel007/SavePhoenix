import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import nube


class OAuthTests(unittest.TestCase):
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
        self.flow.from_client_config.return_value.run_local_server.return_value=self.personal
        _, user=nube.connect(True)
        self.assertEqual(user['permissionId'],'A')
        args=self.flow.from_client_config.call_args
        self.assertEqual(args.args[1],[nube.DRIVE_SCOPE])
        self.assertTrue(args.kwargs['autogenerate_code_verifier'])
        run=self.flow.from_client_config.return_value.run_local_server.call_args.kwargs
        self.assertIsNone(run['authorization_prompt_message'])
        self.assertEqual(run['host'],'127.0.0.1')
        self.assertEqual(run['prompt'],'select_account consent')
        self.assertEqual(self.vault.set_password.call_args.args[1:],('drive:A','dummy-refresh'))

    def test_login_failure_categories(self):
        try:
            from google.auth.exceptions import RefreshError, TransportError
            from requests.exceptions import ConnectionError, Timeout, HTTPError
        except ImportError:
            self.skipTest('Optional Google Drive libraries unavailable')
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

    def test_startup_without_vault_secret_only_prompts_remembered_account(self):
        import os
        import tkinter as tk
        from tkinter import ttk
        import idiomas, Partidas
        from perfil_db import ProfileDB

        self.vault.get_password.return_value=None
        home=self.client.parent
        with patch.dict(os.environ,LOCALAPPDATA=str(home)), patch.object(Path,'home',return_value=home), \
             patch.object(idiomas,'current','es'), patch('arcade.shell'), \
             patch.multiple(tk,Tk=MagicMock(),Listbox=MagicMock(),BooleanVar=MagicMock()), \
             patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),
                            Button=MagicMock(),Checkbutton=MagicMock(),Combobox=MagicMock()), \
             patch('threading.Thread') as worker:
            worker.side_effect=lambda target,**kw: MagicMock(start=target)
            for remembered in (False,True):
                if remembered:
                    db=ProfileDB()
                    db.remember_account('A')
                    db.close()
                window=tk.Tk.return_value
                window.after.side_effect=lambda delay,callback: callback() if delay in (700,300) else None
                ttk.Label.return_value.config.reset_mock()
                Partidas.main()
                texts=[c.kwargs.get('text') for c in ttk.Label.return_value.config.call_args_list]
                expected=('No se encontró la sesión guardada. Elegí «Vincular Google Drive».'
                          if remembered else 'Modo local')
                self.assertEqual(texts[-1],expected)
                self.vault.get_password.assert_called()
                self.flow.from_client_config.assert_not_called()

    def test_missing_credentials_never_opens_browser_at_startup(self):
        self.client.unlink()
        self.assertIsNone(nube.connect(False,'A'))
        self.flow.from_client_config.assert_not_called()

if __name__=='__main__': unittest.main()
