"""Portable diagnostics with an isolated profile and no Google session."""
import os
from pathlib import Path
import sqlite3
import tempfile
import tkinter
import unittest
from unittest.mock import Mock, patch

from build_windows import boot_savephoenix as boot
from version_savephoenix import VERSION


class SelfTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=tmp.name))
        self.path = self.home / 'SavePhoenix' / 'self-test.txt'
        if os.name == 'nt':
            self.dialog = self.enterContext(patch.object(boot.ctypes.windll.user32, 'MessageBoxW'))
        else:
            self.dialog = self.enterContext(patch.object(boot.ctypes, 'windll', create=True)).user32.MessageBoxW
        self.startup = boot._startup
        self.enterContext(patch.object(boot, '_startup'))
        self.enterContext(patch('vigilancia.snapshot', return_value={boot.sys.executable: True}))
        self.enterContext(patch('perfil_db.default_path', side_effect=AssertionError('real profile')))

    def test_windows_backend_without_credential_access(self):
        import nube
        import sys
        from types import SimpleNamespace

        access = Mock()
        class Vault:
            priority = 5
            get_password = set_password = delete_password = access

        modules = {name: Mock() for name in (
            'google_auth_oauthlib.flow', 'google.auth.transport.requests',
            'google.oauth2.credentials', 'google_auth_oauthlib', 'requests', 'keyring')}
        modules['keyring.backends.Windows'] = SimpleNamespace(WinVaultKeyring=Vault)
        with (patch.dict(sys.modules, modules),
              patch.object(boot, 'sys', SimpleNamespace(platform='win32', maxsize=2**63-1)),
              patch.object(nube, 'os', SimpleNamespace(name='nt')),
              patch.object(boot, '_startup', self.startup), patch.object(boot, '_tk'),
              patch.object(boot, '_monitor'), patch.object(nube, 'connect') as connect):
            self.assertEqual(boot.run_self_test(), 0)
            self.assertIn('Status: PASS', self.path.read_text())
            for failure in (patch.object(Vault, 'priority', 0),
                            patch.object(Vault, '__init__', side_effect=RuntimeError('private')),
                            patch.object(nube, '_oauth_components', return_value=(None,)),
                            patch.object(nube, '_oauth_components', return_value=(Mock(priority=0),)),
                            patch.dict(sys.modules, {'keyring.backends.Windows': None})):
                with failure:
                    self.assertEqual(boot.run_self_test(), 1)
                    self.assertTrue(self.path.read_text().endswith('Status: FAIL STARTUP\n'))
            access.assert_not_called()
            connect.assert_not_called()
            modules['keyring'].get_keyring.assert_not_called()
            modules['google.auth.transport.requests'].AuthorizedSession.assert_not_called()

    def test_tk_and_temporary_backup(self):
        try:
            boot._tk()
        except tkinter.TclError as exc:
            if 'display' in str(exc):
                self.skipTest(str(exc))
            raise
        self.assertEqual(boot.run_self_test(), 0)
        text = self.path.read_text()
        self.assertEqual(VERSION, 'Beta privada - Exportacion 01')
        self.assertIn('Version: ' + VERSION, text)
        self.assertRegex(text, r'UTC: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z\nStatus: PASS\n$')
        self.dialog.assert_not_called()

    def test_old_success_and_new_failure(self):
        self.path.parent.mkdir()
        self.path.write_text('SavePhoenix · self-test passed\nPython 3.12 / win32 x64\n'
                             'Tcl/Tk 8.6\nSSL OpenSSL 3\nSQLite 3: temporary profile migrated\n'
                             'Credential backend fake\nNo account connected. No game data accessed.\n',
                             encoding='utf-8')
        for code, target, error in (
            ('STARTUP', 'build_windows.boot_savephoenix._startup', ImportError('private')),
            ('MONITOR', 'vigilancia.snapshot', OSError('private')),
            ('SQLITE', 'perfil_db.ProfileDB.load_games', sqlite3.OperationalError('private')),
            ('BACKUP', 'Partidas.backup', OSError('private')),
            ('TK', 'tkinter.Tk', tkinter.TclError('private')),
        ):
            with self.subTest(code=code), patch(target, side_effect=error):
                self.assertEqual(boot.run_self_test(), 1)
                text = self.path.read_text()
                self.assertTrue(text.endswith('Status: FAIL '+code+'\n'), text)
                self.assertNotIn('private', text)
                self.assertNotIn(str(self.home), text)
                self.assertNotIn('PASS', text)
            with patch.object(boot, '_tk'):
                self.assertEqual(boot.run_self_test(), 0)

    def test_interrupted_or_unwritable(self):
        with patch.object(boot, '_tk'):
            self.assertEqual(boot.run_self_test(), 0)
        old = self.path.read_bytes()
        with patch.object(boot.os, 'replace', side_effect=PermissionError):
            self.assertEqual(boot.run_self_test(), 1)
            self.assertEqual(self.path.read_bytes(), old)
            self.assertIn('Disregard', self.dialog.call_args.args[1])
        with patch.object(boot, '_monitor', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                boot.self_test()
        self.assertTrue(self.path.read_text().endswith('Status: STARTED\n'))
        replace = os.replace
        def fail_final(src, dst):
            if b'STARTED' not in Path(src).read_bytes():
                raise OSError('private')
            replace(src, dst)
        with patch.object(boot.os, 'replace', side_effect=fail_final), patch.object(boot, '_tk'):
            self.assertEqual(boot.run_self_test(), 1)
        self.assertTrue(self.path.read_text().endswith('Status: STARTED\n'))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_changed_destination_is_preserved(self):
        def replace_report():
            self.path.write_bytes(b'unrelated')
        with patch.object(boot, '_tk', side_effect=replace_report):
            self.assertEqual(boot.run_self_test(), 1)
        self.assertEqual(self.path.read_bytes(), b'unrelated')
        self.assertIn('Disregard', self.dialog.call_args.args[1])

    def test_unrelated_and_hardlinked(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b'other')
        self.assertEqual(boot.run_self_test(), 1)
        self.assertEqual(self.path.read_bytes(), b'other')
        self.path.unlink()
        with patch.object(boot, '_tk'):
            self.assertEqual(boot.run_self_test(), 0)
        other = self.home / 'other'
        os.link(self.path, other)
        old = other.read_bytes()
        self.assertEqual(boot.run_self_test(), 1)
        self.assertTrue(other.samefile(self.path))
        self.assertEqual(other.read_bytes(), old)

    @unittest.skipIf(os.name == 'nt', 'Symlink privileges vary')
    def test_redirected_file_and_directory(self):
        other = self.home / 'other'
        other.mkdir()
        self.path.parent.symlink_to(other, target_is_directory=True)
        self.assertEqual(boot.run_self_test(), 1)
        self.assertEqual(list(other.iterdir()), [])
        self.path.parent.unlink()
        self.path.parent.mkdir()
        target = other / 'keep'
        target.write_bytes(b'other')
        self.path.symlink_to(target)
        self.assertEqual(boot.run_self_test(), 1)
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_bytes(), b'other')
