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

    def queued_change(self,change):
        before = self.db.load_games()
        ready = Event()
        self.pool.submit(ready.wait,4)
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            request,future = self.submit()
            try:change(request)
            finally:ready.set()
            with self.assertRaises(ValueError):future.result(5)
        self.assertEqual(before,self.db.load_games())
        self.assertIsNone(self.pending())
        self.assertEqual(self.before,{p:p.read_bytes() for p in self.cache.iterdir()})

    def test_root_swap(self):
        root = self.home/'save'
        def swap(_):
            root.rename(self.home/'prior')
            root.mkdir()
            (root/'foreign-slot').write_bytes(b'foreign')
        self.queued_change(swap)
        self.assertEqual((root/'foreign-slot').read_bytes(),b'foreign')
        self.assertEqual((self.home/'prior'/'slot').read_text(),'unsaved')

    def test_other_owner_root(self):
        self.queued_change(lambda _:self.db.save_root('other','foreign','changed'))

    def test_invalidate(self):
        self.queued_change(self.dispatch.invalidate)

    def test_unchanged_until_consumed(self):
        self.files[0].write_text('latest')
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            request,future = self.submit()
            receipt = future.result(5)
            self.assertEqual(receipt.outcome,'unchanged')
            with self.assertRaises(BlockingIOError):self.submit()
            self.assertIs(self.dispatch.finish(request,future),receipt)
            second,next_future = self.submit()
            self.assertIsNone(self.dispatch.finish(request,future))
            self.dispatch.invalidate(request)
            with self.assertRaises(BlockingIOError):self.submit()
            result = next_future.result(5)
            self.assertIs(self.dispatch.finish(second,next_future),result)

    def test_cancel_retry_disjoint(self):
        ready = Event()
        self.pool.submit(ready.wait,4)
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            try:
                _,cancelled = self.submit()
                self.assertTrue(cancelled.cancel())
                request,future = self.submit()
                games = self.db.load_games()
                games['B']['device'] = 'peer'
                self.db.save_games(games)
            finally:ready.set()
            result = future.result(5)
            self.assertIs(self.dispatch.finish(request,future),result)
            self.assertEqual(self.db.load_games()['B'],games['B'])
