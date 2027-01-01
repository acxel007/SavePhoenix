"""Synthetic process observations, real R2, SQLite and worker thread."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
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

    def restored(self,latest=False):
        from recovery_protocol import staging,continuation,retirement,prepared,archive,closure
        args=dict(guard=lambda:True,confirm=lambda _:True)
        db=self.db
        retirement.install_schema(db)
        version=self.old if latest else self.version
        staging.stage(db,staging.review(db,'A',version),**args)
        continuation.resume(db,'A',prepared.plan(db,'A'),**args)
        retirement.begin(db,'A',retirement.plan(db,'A'),**args)
        archived=archive.archive(db,'A',archive.plan(db,'A'),**args)
        closure.close(db,'A',archived,**args)
        self.session=Session(db)
        self.previous=archived.objects[0][1]/'slot'
        self.peer=db.load_games()['B']
        return version

    def cycle(self,outcome):
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            req,f=self.submit()
            f.exception(5)
            receipt=self.dispatch.finish(req,f)
        self.assertEqual(receipt.outcome,outcome)
        self.session.adopt_backup('A',receipt,ticket=req.ticket)
        self.assertEqual(self.db.load_games()['B'],self.peer)
        self.assertEqual(self.previous.read_text(),'unsaved')
        for p,data in self.before.items():self.assertEqual(p.read_bytes(),data)
        return receipt.version

    def check_cycles(self,latest):
        parent=self.restored(latest)
        self.assertEqual(self.cycle('unchanged'),parent)
        for i in range(2):
            self.files[0].write_text('advanced'+str(i))
            child=self.cycle('created')
            self.assertEqual(d.b.c.app.info(self.cache/child)['parent'],parent)
            self.session=Session(self.db)
            self.assertEqual(self.cycle('unchanged'),child)
            parent=child
        heads,_=d.b.c.app.archive_graph(self.cache.glob('PG-*.zip'))
        self.assertEqual(set(heads),{child} if latest else {child,self.old})
        self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),4)

    def test_historical_cycles(self):self.check_cycles(False)
    def test_latest_cycles(self):self.check_cycles(True)

    def test_historical_reconcile_and_ack(self):
        parent=self.restored()
        self.files[0].write_text('level2')
        with patch.object(d.b.archive,'_move',side_effect=OSError),self.assertRaises(OSError):
            self.cycle('created')
        self.assertTrue(self.pending())
        self.files[0].write_text('level3')
        self.session=Session(self.db)
        child=self.cycle('reconciled')
        self.assertEqual(d.b.c.app.info(self.cache/child)['parent'],parent)
        cas=d.b._cas
        def lost(*args,**kwargs):
            cas(*args,**kwargs)
            if args[4] is None:raise OSError('lost ack')
        with patch.object(d.b,'_cas',lost),self.assertRaisesRegex(OSError,'lost ack'):
            self.cycle('created')
        self.assertEqual(self.session.model['A']['id'],child)
        self.session=Session(self.db)
        tip=self.cycle('unchanged')
        self.assertEqual(d.b.c.app.info(self.cache/tip)['parent'],child)
        self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),4)

    def test_historical_observation(self):
        games=self.db.load_games()
        games['A']['observe']=True
        self.db.save_games(games)
        parent=self.restored()
        for progress in (None,'advanced'):
            self.session.commit('A',self.session.model['A'],kind='observe')
            if progress:self.files[0].write_text(progress)
            child=self.cycle('created' if progress else 'unchanged')
            with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
                req,job=self.complete()
                job.result(5)
                result=self.dispatch.finish(req,job)
            self.session.adopt_backup('A',result,ticket=req.ticket)
            self.assertIs(self.session.before['A']['pending_backup'],False)
        self.assertEqual(d.b.c.app.info(self.cache/child)['parent'],parent)

    def test_historical_drift(self):
        self.restored()
        self.files[0].write_text('level2')
        self.cycle('created')
        self.files[0].write_text('level3')
        before=self.db.load_games()
        # A new, valid child of the other branch invalidates the inventory.
        d.b.c.app.backup(dict(self.g))
        copies={p:p.read_bytes() for p in self.cache.iterdir()}
        with self.assertRaises(ValueError):self.cycle('created')
        self.assertEqual(before,self.db.load_games())
        self.assertIsNone(self.pending())
        self.assertEqual(copies,{p:p.read_bytes() for p in self.cache.iterdir()})

    def test_historical_selection_race(self):
        self.restored()
        self.files[0].write_text('level2')
        games=self.db.load_games()
        games['A'].update(id=self.old,base=self.g['base'])
        self.queued_change(lambda _:self.db.save_games(games),expected=games)

    def test_denied(self):
        raw = str(self.exe)
        for state in ({raw:True},{raw:None},{},{raw:0},PermissionError()):
            with self.subTest(state=state),patch.object(d.vigilancia,'snapshot',
                    side_effect=state if isinstance(state,Exception) else None,return_value=state):
                request,future = self.submit()
                error = future.exception(3)
                with self.assertRaises(BlockingIOError):self.submit()
                with self.assertRaises((ValueError,PermissionError)) as caught:
                    self.dispatch.finish(request,future)
                self.assertIs(caught.exception,error)
        def replace(paths):
            self.exe.rename(self.home/'old')
            self.exe.write_bytes(b'fixture')
            return {raw:False}
        with patch.object(d.vigilancia,'snapshot',replace):
            request,future = self.submit()
            future.exception(3)
            with self.assertRaises(ValueError):self.dispatch.finish(request,future)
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
            self.assertIs(self.dispatch.finish(request,future),receipt)
        self.assertIs(type(receipt),d.b.BackupReceipt)
        self.assertEqual(receipt.outcome,'created')
        self.assertEqual(receipt.row_json,d.b.c.encode(self.db.load_games()['A']))
        self.assertEqual(self.session.model['A']['id'],self.old)

    def queued_change(self,change,expected=None):
        before = expected or self.db.load_games()
        ready = Event()
        self.pool.submit(ready.wait,4)
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            request,future = self.submit()
            try:change(request)
            finally:ready.set()
            future.exception(5)
            with self.assertRaises(ValueError):self.dispatch.finish(request,future)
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
                first,cancelled = self.submit()
                with self.assertRaises(ValueError):self.dispatch.finish(first,cancelled)
                self.assertTrue(cancelled.cancel())
                with self.assertRaises(BlockingIOError):self.submit()
                with self.assertRaises(CancelledError):self.dispatch.finish(first,cancelled)
                request,future = self.submit()
                games = self.db.load_games()
                games['B']['device'] = 'peer'
                self.db.save_games(games)
            finally:ready.set()
            result = future.result(5)
            self.assertIs(self.dispatch.finish(request,future),result)
            self.assertEqual(self.db.load_games()['B'],games['B'])

    def test_submit_failure_and_invalidated_success(self):
        with patch.object(self.pool,'submit',side_effect=RuntimeError('shutdown')):
            with self.assertRaises(RuntimeError):self.submit()
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            request,future = self.submit()
            receipt = future.result(5)
        self.dispatch.invalidate(request)
        with self.assertRaises(BlockingIOError):self.submit()
        with self.assertRaises(d.InvalidatedBackup):self.dispatch.finish(request,future)
        self.assertIsNone(self.dispatch.finish(request,future))
        self.assertEqual(receipt.version,self.db.load_games()['A']['id'])

    def test_lost_ack_keeps_reservation_and_original_error(self):
        games = self.db.load_games()
        other = games['B']
        for field in ('save','cloud'):
            d.Path(other[field]).mkdir()
        (d.Path(other['save'])/'slot').write_bytes(b'other')
        other.update(exe=str(self.exe),game_key='b'*64,mode='manual')
        self.db.save_games(games)
        self.session = Session(self.db)
        cas = d.b._cas
        lost = OSError('lost ack')
        def commit(*args,**kwargs):
            cas(*args,**kwargs)
            if args[4] is None:raise lost
        with patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False}):
            with patch.object(d.b,'_cas',commit):
                request,future = self.submit()
                self.assertIs(future.exception(5),lost)
            head = self.db.load_games()['A']['id']
            self.assertNotEqual(head,self.old)
            self.assertTrue((self.cache/head).is_file())
            self.assertIsNone(self.pending())
            self.dispatch.invalidate(request)
            with self.assertRaises(BlockingIOError):self.submit()
            second,job = self.dispatch.submit(self.pool,self.session,'B')
            receipt = job.result(5)
            self.assertIsNone(self.dispatch.finish(request,job))
            self.assertIs(self.dispatch.finish(second,job),receipt)
            with self.assertRaises(OSError) as caught:self.dispatch.finish(request,future)
            self.assertIs(caught.exception,lost)
            self.assertIsNone(self.dispatch.finish(request,future))
            self.assertEqual(self.db.load_games()['A']['id'],head)
            self.assertEqual(self.session.model['A']['id'],self.old)

    def complete(self):
        return self.dispatch.submit(self.pool,self.session,'A',complete=True)

    def observed_backup(self):
        rows = self.db.load_games()
        rows['A']['pending_backup'] = True
        self.db.save_games(rows)
        self.session = Session(self.db)
        probe = patch.object(d.vigilancia,'snapshot',return_value={str(self.exe):False})
        probe.start()
        self.addCleanup(probe.stop)
        request,job = self.submit()
        job.result(5)
        receipt = self.dispatch.finish(request,job)
        self.assertEqual(receipt.outcome,'created')
        self.session.adopt_backup('A',receipt,ticket=request.ticket)
        self.assertIs(self.session.model['A']['pending_backup'],True)
        return request,job

    def test_completion_receipts(self):
        first,old = self.observed_backup()
        rows = self.db.load_games()
        rows['B']['device'] = 'peer'
        self.db.save_games(rows)
        with patch.object(d.b,'backup',side_effect=AssertionError):
            request,job = self.complete()
            result = job.result(5)
        self.assertNotEqual(first.ticket,request.ticket)
        self.assertIsNone(self.dispatch.finish(first,old))
        with self.assertRaises(BlockingIOError):self.submit()
        self.assertIs(self.dispatch.finish(request,job),result)
        self.assertEqual(result.outcome,'completed')
        self.session.adopt_backup('A',result,ticket=request.ticket)
        rows['A']['pending_backup'] = False
        self.assertEqual(self.db.load_games(),rows)
        self.assertEqual(self.session.model['A'],rows['A'])

    def test_completion_requires_pending(self):
        with patch.object(self.pool,'submit') as submit:
            for value in (True,1,0,None):
                with self.assertRaises(ValueError):
                    self.dispatch.submit(self.pool,self.session,'A',complete=value)
            submit.assert_not_called()

    def test_completion_invalidated_or_advanced(self):
        self.observed_backup()
        rows = self.db.load_games()
        archives = set(self.cache.iterdir())
        ready = Event()
        self.pool.submit(ready.wait,3)
        request,job = self.complete()
        self.dispatch.invalidate(request)
        ready.set()
        job.exception(5)
        with self.assertRaises(ValueError):self.dispatch.finish(request,job)
        self.files[0].write_text('advanced')
        with patch.object(d.b,'backup',side_effect=AssertionError):
            request,job = self.complete()
            job.exception(5)
            with self.assertRaises(ValueError):self.dispatch.finish(request,job)
        self.assertEqual(self.db.load_games(),rows)
        self.assertEqual(set(self.cache.iterdir()),archives)
        self.assertEqual(self.files[0].read_text(),'advanced')

    def test_completion_lost_ack(self):
        self.observed_backup()
        cas = d.b._cas
        def lost(*args,**kwargs):
            cas(*args,**kwargs)
            raise OSError('lost completion ack')
        with patch.object(d.b,'_cas',lost):
            request,job = self.complete()
            job.exception(5)
        with self.assertRaises(BlockingIOError):self.complete()
        with self.assertRaisesRegex(OSError,'lost completion ack'):
            self.dispatch.finish(request,job)
        self.assertIs(self.db.load_games()['A']['pending_backup'],False)
        self.assertIs(self.session.model['A']['pending_backup'],True)
