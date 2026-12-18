import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import Partidas as app
import intercambio
from test_drive import Drive
from perfil_db import ProfileDB


class Exchange(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        ctx=patch.dict('os.environ',LOCALAPPDATA=str(home))
        ctx.start()
        self.addCleanup(ctx.stop)
        self.db=ProfileDB(legacy_path=home/'absent.json')
        for d in ('save', 'cache', 'mirror', 'remote', 'other'):
            (home / d).mkdir()
        self.g = dict(save=str(home/'save'), cloud=str(home/'cache'), mirror=str(home/'mirror'))
        self.other = dict(save=str(home/'remote'), cloud=str(home/'other'), mirror=str(home/'mirror'))
        self.file = home/'save'/'slot'
        self.file.write_bytes(b'PC')

    def test_offline_then_two_devices(self):
        shared = Path(self.g['mirror'])
        shared.rmdir()
        app.backup(self.g)
        with self.assertRaises(OSError):
            intercambio.exchange(self.g,None,lambda:None)
        self.assertTrue(self.g['pending_upload'])
        shared.mkdir()
        for g in (self.g, self.g, self.other):
            intercambio.exchange(g,None,lambda:None)
        self.assertEqual(1,len(list(shared.iterdir())))
        app.apply_ready(self.other, self.g['id'], lambda:None)
        self.file.write_bytes(b'PC2')
        (Path(self.other['save'])/'slot').write_bytes(b'Legion')
        for g in (self.other,self.g):
            app.backup(g)
            intercambio.exchange(g,None,lambda:None)
        self.assertEqual(2,len(app.graph(self.g)[0]))
        with self.assertRaises(ValueError):
            app.candidate(self.g)
        self.assertEqual(b'PC2',self.file.read_bytes())

    def test_signed_out_or_different_account_never_reconnects_for_exchange(self):
        g=self.g
        g.pop('mirror')
        g.update(account='A',key='a'*64,drive_root='rootA')
        self.db.remember_account('A')
        self.db.save_root('A','rootA','A')
        self.db.save_games({'Demo':g})
        with patch('nube.connect') as oauth, patch('drive_folders.sync') as sync:
            for account in ('B',None):
                self.db.remember_account(account)
                self.assertFalse(ProfileDB().allows_drive('A'))
                if account=='B':
                    self.assertTrue(self.db.allows_drive('B','rootB'))
                    with self.assertRaises(ValueError):
                        intercambio.exchange(dict(g,account='B'),(Drive(),dict(permissionId='B')),
                                             lambda:None,db=self.db)
                with self.assertRaises(ValueError):
                    intercambio.exchange(g,None,lambda:None)
                with self.assertRaises(ValueError):
                    intercambio.exchange(g,(Drive(),dict(permissionId='B')),lambda:None,db=self.db)
                with self.assertRaises(ValueError):
                    intercambio.exchange(g,None,lambda:None,db=self.db)
            oauth.assert_not_called()
            sync.assert_not_called()
        self.assertTrue(app.backup(g))
        self.assertEqual(self.file.read_bytes(),b'PC')
        self.assertEqual(self.db.root_for('A')['id'],'rootA')
        self.assertIsNone(self.db.root_for('B'))
        self.assertEqual(self.db.load_games()['Demo']['account'],'A')

    def test_guard_stops_before_next_upload(self):
        g = self.g
        g.pop('mirror')
        g.update(account='a',key='a'*64)
        drive = Drive()
        app.backup(g)
        self.file.write_bytes(b'next')
        app.backup(g)
        def guard():
            if drive.uploads:
                raise ValueError()
        conn = drive, dict(permissionId='a')
        with self.assertRaises(ValueError):
            intercambio.exchange(g,conn,guard)
        self.assertEqual(1,drive.uploads)
        with patch('nube.connect', return_value=conn):
            intercambio.exchange(g,None,lambda:None)
        self.assertEqual(2,drive.uploads)
        self.assertTrue(intercambio.due(dict(g,mode='manual'),100,90))
        self.assertFalse(intercambio.due(dict(g,mode='off'),100,90))
        self.assertFalse(intercambio.due(dict(g,trial=True),100,90))
