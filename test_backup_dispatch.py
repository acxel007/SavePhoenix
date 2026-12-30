"""Synthetic process observations, real R2, SQLite and worker thread."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import unittest
from unittest.mock import patch

from recovery_protocol import dispatch as d
from recovery_protocol.session import Session
import test_local_backup as fixtures


class Dispatch(unittest.TestCase):
    fixture = fixtures.LocalBackup.fixture
    setup_store = fixtures.LocalBackup.setup_store
    pending = fixtures.LocalBackup.pending

    def setUp(self):
        self.setup_store()
        self.exe = self.home/'Juego ficticio.exe'
        self.exe.write_bytes(b'fixture')
        games = self.db.load_games()
        games['A']['exe'] = str(self.exe)
        self.db.save_games(games)
        self.session = Session(self.db)
        self.dispatch = d.Dispatcher()
        self.pool = ThreadPoolExecutor(1)
        self.addCleanup(self.pool.shutdown)

    def submit(self):
        return self.dispatch.submit(self.pool,self.session,'A')

    def test_denied(self):
        raw = str(self.exe)
        for state in ({raw:True},{raw:None},{},{raw:0},PermissionError()):
            with self.subTest(state=state),patch.object(d.vigilancia,'snapshot',
                    side_effect=state if isinstance(state,Exception) else None,return_value=state):
                with self.assertRaises((ValueError,PermissionError)):self.submit()[1].result(3)
                self.pool.submit(bool).result(3)  # wait for the release callback
        def replace(paths):
            self.exe.rename(self.home/'old')
            self.exe.write_bytes(b'fixture')
            return {raw:False}
        with patch.object(d.vigilancia,'snapshot',replace):
            with self.assertRaises(ValueError):self.submit()[1].result(3)
        self.assertIsNone(self.pending())
        self.assertEqual(set(self.before),set(self.cache.iterdir()))

    def test_closed_single_flight(self):
        ready = Event()
        self.pool.submit(ready.wait,3)
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            request,future = self.submit()
            try:
                with self.assertRaises(BlockingIOError):self.submit()
                request.expected()[0]['A'].clear()
            finally:ready.set()
            receipt = future.result(5)
        self.assertIs(type(receipt),d.b.BackupReceipt)
        self.assertEqual(receipt.outcome,'created')
        self.assertEqual(receipt.row_json,d.b.c.encode(self.db.load_games()['A']))
        self.assertEqual(self.session.model['A']['id'],self.old)
