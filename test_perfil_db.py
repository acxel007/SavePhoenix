import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from perfil_db import ProfileDB, default_path


class ProfilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.db_file = self.home / 'data' / 'settings.sqlite3'
        self.old = self.home / '.partidas-pg.json'

    def db(self, **kw):
        return ProfileDB(self.db_file, self.old, **kw)

    def test_avatars_persist_separately_for_local_and_remembered_accounts(self):
        db=self.db()
        self.assertEqual(db.avatar(None),'phoenix')
        db.save_avatar(None,'ghost')
        db.remember_account('A')
        db.save_avatar(db.last_account(),'robot')
        db.save_avatar('B','pad')
        reopened=self.db()
        self.assertEqual(reopened.avatar(reopened.last_account()),'robot')
        self.assertEqual(reopened.avatar('B'),'pad')
        self.assertEqual(reopened.avatar(None),'ghost')
        self.assertEqual(reopened.avatar('C'),'phoenix')
        with self.assertRaises(ValueError):reopened.save_avatar('A','invalid')

    def test_non_destructive_migration_runs_once(self):
        profiles = {'Pokémon': {'save': 'P:/juego', 'locations': [{'kind': 'folder', 'path': 'P:/juego'}],
                                'folder_id': 'drive-folder', 'game_key': 'ID123', 'pending': True},
                    'Otra': {'save': 'P:/otro', 'account': 'google'}}
        raw = json.dumps(profiles, ensure_ascii=False).encode('utf-8')
        self.old.write_bytes(raw)
        first = self.db()
        self.assertEqual(first.load_games(), profiles)
        self.assertEqual(list(first.load_games()), list(profiles))
        self.assertEqual(self.old.read_bytes(), raw)
        first.save_games({'Nueva': {'mode': 'manual', 'account': 'google'}})
        reopened = self.db()
        self.assertEqual(reopened.load_games(), {'Nueva': {'mode': 'manual', 'account': 'google'}})
        self.assertEqual(first.device, reopened.device)
        self.assertEqual(self.old.read_bytes(), raw)

    def test_root_preferences_and_login_are_scoped(self):
        first, other = self.db(device='uno'), self.db(device='dos')
        first.save_root('cuenta-a', 'F1', 'Copias A')
        first.save_root('cuenta-b', 'F2', 'Copias B')
        first.remember_account('cuenta-a')
        other.remember_account('cuenta-b')
        self.assertEqual(self.db(device='uno').last_account(), 'cuenta-a')
        self.assertEqual(other.last_account(), 'cuenta-b')
        self.assertEqual(first.root_for('cuenta-a'), {'id': 'F1', 'name': 'Copias A'})
        self.assertEqual(first.root_for('cuenta-b'), {'id': 'F2', 'name': 'Copias B'})
        self.assertIsNone(first.root_for('cuenta-desconocida'))
        first.remember_account(None)
        self.assertIsNone(first.last_account())
        self.assertEqual(first.root_for('cuenta-a')['id'], 'F1')
        self.assertEqual(other.last_account(), 'cuenta-b')

    def test_games_are_separate_between_local_devices_and_keep_offline_profiles(self):
        pc, go = self.db(device='PC'), self.db(device='Go')
        shared_path = {'Demo': {'save': 'P:/demo', 'account': 'cuenta'}}
        pc.save_games(shared_path)
        self.assertEqual(go.load_games(), {})
        go.save_games({'Demo': {'save': 'G:/demo', 'account': 'cuenta'}})
        pc.remember_account(None)
        self.assertEqual(pc.load_games(), shared_path)
        self.assertEqual(go.load_games()['Demo']['save'], 'G:/demo')

    def test_secrets_do_not_appear_in_the_database(self):
        profile = {'account': 'google', 'refresh_token': 'not_for_sqlite_1',
                   'metadata': {'clientSecret': 'not_for_sqlite_2', 'folder_name': 'Juegos'},
                   'devices': [{'accessToken': 'not_for_sqlite_3', 'name': 'Go'}]}
        db = self.db()
        db.save_games({'Demo': profile})
        self.assertEqual(db.load_games()['Demo'], {'account': 'google',
                         'metadata': {'folder_name': 'Juegos'}, 'devices': [{'name': 'Go'}]})
        self.assertNotIn(b'not_for_sqlite', self.db_file.read_bytes())
        with sqlite3.connect(self.db_file) as conn:
            self.assertEqual(conn.execute('SELECT account_id FROM games').fetchone(), ('google',))

    def test_validation_does_not_erase_existing_preferences(self):
        db = self.db()
        db.save_games({'Demo': {'mode': 'automatic'}})
        with self.assertRaises(ValueError):
            db.save_games({'Corrupt': []})
        self.assertEqual(db.load_games(), {'Demo': {'mode': 'automatic'}})

    def test_defaults_use_local_appdata_per_windows_user(self):
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.home)}):
            self.assertEqual(default_path(), self.home / 'SavePhoenix' / 'settings.sqlite3')


if __name__ == '__main__':
    unittest.main()
