"""Only fixtures simulate installation, loss and future tombstones."""
import json
from zipfile import BadZipFile
import sqlite3
import time
import unittest
from unittest.mock import patch

import test_recovery_protocol as fixtures
import test_recovery_registry as store
from recovery_protocol import classifier as c, registry as r, retirement as t, pending


class Retirement(unittest.TestCase):
    fixture = fixtures.Classifier.fixture
    register = fixtures.Classifier.register
    install = fixtures.Classifier.install
    restart = store.Registry.restart
    disk = store.Registry.disk
    row = store.Registry.row
    setup_operation = store.Registry.setup_operation

    def ready(self, multi=True):
        self.fixture(multi)
        self.install(True)
        t.install_schema(self.db)
        self.plan = t.plan(self.db,'A')

    def begin(self, guard=lambda:True, confirm=lambda _:True):
        return t.begin(self.db,'A',self.plan,confirm=confirm,guard=guard)

    def receipts(self):
        with self.db._connect() as conn:
            return conn.execute('SELECT * FROM retirement_v2').fetchall()

    def test_restart_no_fs_changes_or_duplicate(self):
        for multi in (False,True):
            self.ready(multi)
            for p in self.files:
                p.write_text('advanced')
            before = self.disk(),self.row(),self.db.load_games()
            self.assertEqual(self.begin(),self.op)
            receipt, = self.receipts()
            self.assertEqual(json.loads(receipt[4])['row'],list(self.row()[0]))
            self.assertNotIn(str(self.home),receipt[4])
            self.restart()
            t.install_schema(self.db)
            self.assertEqual(c.classify(self.db,'A'),c.COMMITTED)
            result = pending.inspect(self.db)
            self.assertIn('archive-open',result.reasons['A'])
            self.assertFalse(result.blocked('B'))
            with self.assertRaises(ValueError):self.begin()
            self.assertEqual(self.receipts(),[receipt])
            self.assertEqual(before,(self.disk(),self.row(),self.db.load_games()))

    def test_null_prior_still_reserves_destination(self):
        self.fixture()
        self.files[0].rename(self.home/'held')
        self.files[0].parent.rmdir()
        self.record['prior'] = [None]
        self.temp.write_bytes(c.notice(self.op,self.record))
        self.temp.rename(self.marker)
        self.stages[0].rename(self.items[0][0])
        self.register(True)
        t.install_schema(self.db)
        self.plan = t.plan(self.db,'A')
        _,dst,present = self.plan.objects[0]
        self.assertFalse(present)
        dst.touch()
        with self.assertRaises(ValueError): self.begin()
        self.assertFalse(self.receipts())
        dst.unlink()
        self.begin()

    def test_consent_closed_and_expiry(self):
        self.ready()
        for response in (False,None,1):
            with self.assertRaises(ValueError): self.begin(confirm=lambda _:response)
        with patch.object(t,'monotonic',return_value=self.plan.issued+121):
            with self.assertRaises(ValueError): self.begin()
        calls = iter([True,False])
        with self.assertRaises(ValueError): self.begin(guard=lambda:next(calls))
        self.assertFalse(self.receipts())

    def test_callbacks_and_tree_reads_outside_write_lock(self):
        self.ready()
        state = c.state
        def unlocked(*args):
            with self.db._connect() as conn:
                conn.execute('PRAGMA busy_timeout=0')
                conn.execute('BEGIN IMMEDIATE')
            return True
        def checked(*args):
            unlocked()
            return state(*args)
        with patch.object(c,'state',checked):
            self.begin(guard=unlocked,confirm=unlocked)

    def test_occupied_alias_owner_source_previous_and_stage(self):
        for what in ('target','alias','owner','source','previous','stage','marker','binding'):
            with self.subTest(what=what):
                self.ready(False)
                dst = self.plan.objects[-1][1]
                def change(plan):
                    if what=='target':dst.touch()
                    if what=='alias':c.journal([(self.items[0][0],'file')]).touch()
                    if what=='owner':self.db.remember_account('different')
                    if what=='source':(self.home/'cache'/self.version).write_bytes(b'changed')
                    if what=='previous':(self.old[0]/'slot').write_text('changed')
                    if what=='stage':r.staging(self.items,self.op)[0].touch()
                    if what=='marker':self.marker.write_bytes(b'changed')
                    if what=='binding':
                        games = self.db.load_games()
                        games['B']['save'] = str(dst/'child')
                        self.db.save_games(games)
                    return True
                with self.assertRaises(BadZipFile if what=="source" else ValueError): self.begin(confirm=change)
                self.assertFalse(self.receipts())

    def test_rollback_and_busy_retry(self):
        self.ready()
        before = self.row(),self.disk(),self.db.load_games()
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            start = time.monotonic()
            with self.assertRaises(sqlite3.OperationalError): self.begin()
            self.assertLess(time.monotonic()-start,1)
        with self.db._connect() as conn:
            conn.execute("""CREATE TRIGGER collision AFTER INSERT ON retirement_v2
                BEGIN DELETE FROM games WHERE name='B'; END""")
        with self.assertRaises(ValueError): self.begin()
        self.assertEqual(before,(self.row(),self.disk(),self.db.load_games()))
        self.assertFalse(self.receipts())
        with self.db._connect() as conn:conn.execute('DROP TRIGGER collision')
        self.begin()

    def test_cas_after_review(self):
        from contextlib import contextmanager
        original = r._write
        for change in ('DB','FS'):
            self.ready()
            @contextmanager
            def interpose(db):
                if change=='DB':db.remember_account('other')
                else:self.plan.objects[0][1].touch()
                with original(db) as conn:yield conn
            with patch.object(r,'_write',interpose), self.assertRaises(ValueError):self.begin()
            self.assertFalse(self.receipts())

    def test_wrong_schema_or_other_store(self):
        self.fixture()
        with self.db._connect() as conn:conn.execute('CREATE TABLE retirement_v2(other TEXT)')
        for i in range(3):
            if i:
                self.db.path.rename(self.home/f'kept{i}')
                with sqlite3.connect(self.db.path) as conn:
                    if i==1:conn.execute('CREATE TABLE unrelated(x)')
            before = self.db.path.read_bytes()
            with self.assertRaises(ValueError):t.install_schema(self.db)
            self.assertEqual(before,self.db.path.read_bytes())

    def test_open_orphan_and_tamper(self):
        self.ready()
        self.begin()
        with self.db._connect() as conn:conn.execute('DELETE FROM recovery_v2')
        self.assertTrue(pending.inspect(self.db).review)
        with self.db._connect() as conn:
            with self.assertRaises(ValueError):r._unused(conn,'f'*32,*c.keys(self.owner,self.items))
        with self.assertRaises(ValueError): self.prepare_other(self.op)
        self.assertFalse(self.row())
        self.register(True)
        with self.db._connect() as conn:conn.execute("UPDATE retirement_v2 SET phase='retired'")
        self.assertTrue(pending.inspect(self.db).review)

    def test_future_tombstone_fixture(self):
        self.ready(False)
        self.begin()
        values = list(self.receipts()[0][:-1])
        values[3] = 'retired'
        with self.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET phase='retired',seal=?",(c.digest(values),))
        self.assertTrue(pending.inspect(self.db).review)
        with self.db._connect() as conn:conn.execute('DELETE FROM recovery_v2')
        for path in [*self.old,self.marker]:path.rename(self.home/('kept-'+path.name))
        games = self.db.load_games()
        games['A']['mode']='auto'
        self.assertFalse(pending.inspect(self.db,proposed=games).rejected)
        with self.db._connect() as conn:
            with self.assertRaises(ValueError):r._unused(conn,self.op,'a','b')
            r._unused(conn,'f'*32,*c.keys(self.owner,self.items))
        with self.assertRaises(ValueError): self.prepare_other(self.op)
        self.assertFalse(self.row())

    def stage_other(self,op):
        games = self.db.load_games()
        other = games['B']
        other.update(game_key='b'*64, mode='manual')
        (self.home/'other').mkdir(exist_ok=True)
        (self.home/'other-cache').mkdir(exist_ok=True)
        (self.home/'other'/'slot').write_text('other')
        c.app.backup(other)
        self.db.save_games(games)
        notice, stages = r.staging(c.roots(other),op)
        stages[0].mkdir()
        (stages[0]/'slot').write_text('other')
        proposal = r.proposal(self.db,'B',op,other['id'])
        notice.write_bytes(c.notice(op,json.loads(proposal)))
        return 'B',op,other['id'],proposal,c.physical_path(notice)

    def prepare_other(self,op):
        r.prepare(self.db,*self.stage_other(op))

    def test_b_can_prepare_with_open_a(self):
        self.ready()
        self.begin()
        self.prepare_other('f'*32)
        self.assertEqual(pending.inspect(self.db).reasons['B'],{'prepared'})
        self.assertEqual(len(self.row()),2)

    def test_binding_changed_with_open_receipt(self):
        self.ready()
        self.begin()
        self.db.remember_account('other')
        self.assertTrue(pending.inspect(self.db).review)

    def test_prepared_is_not_committed(self):
        self.setup_operation()
        t.install_schema(self.db)
        r.prepare(self.db,*self.args)
        with self.assertRaises(ValueError):t.plan(self.db,'A')
        self.assertFalse(self.receipts())

    def retire_fixture(self):
        values = list(self.receipts()[0][:-1])
        values[3] = 'retired'
        with self.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET phase='retired',seal=?", (c.digest(values),))
            conn.execute('DELETE FROM recovery_v2')
        for path in [*self.old,self.marker]:
            path.rename(self.home/('kept-'+path.name))

    def test_same_global_veto_before_insert(self):
        for case, sql in [
            ('seal',"UPDATE retirement_v2 SET seal='bad'"),
            ('evidence',"UPDATE retirement_v2 SET evidence='bad'"),
            ('committed',"UPDATE recovery_v2 SET seal='bad'"),
            ('account',"UPDATE settings SET last_account='different'"),
            ('retired',"UPDATE retirement_v2 SET seal='bad'"),
            ('rename',"ALTER TABLE retirement_v2 RENAME TO unknown_receipts"),
            ('orphan',"DELETE FROM recovery_v2")]:
            with self.subTest(case=case):
                self.ready(False)
                self.begin()
                if case=='retired':self.retire_fixture()
                with self.db._connect() as conn:conn.execute(sql)
                args = self.stage_other('f'*32)
                with self.db._connect() as conn:
                    conn.execute("""CREATE TRIGGER no_insert BEFORE INSERT ON recovery_v2
                        BEGIN SELECT RAISE(ABORT,'insert attempted'); END""")
                before = self.db.path.read_bytes(),self.disk()
                self.assertTrue(pending.inspect(self.db).review)
                with self.assertRaises(ValueError):r.prepare(self.db,*args)
                self.assertEqual(before,(self.db.path.read_bytes(),self.disk()))

    def test_retired_allows_new_id_and_owner(self):
        self.ready(False)
        self.begin()
        self.retire_fixture()
        self.db.remember_account('different')
        games = self.db.load_games()
        games['renamed'] = games.pop('A')
        self.db.save_games(games)
        self.prepare_other('f'*32)
        self.assertEqual(pending.inspect(self.db).reasons['B'],{'prepared'})

    def test_receipt_change_before_write(self):
        from contextlib import contextmanager
        self.ready()
        self.begin()
        args = self.stage_other('f'*32)
        original = r._write
        @contextmanager
        def race(db):
            with db._connect() as conn:
                conn.execute("UPDATE retirement_v2 SET seal='bad'")
            with original(db) as conn:yield conn
        with patch.object(r,'_write',race), self.assertRaises(ValueError):
            r.prepare(self.db,*args)
        self.assertEqual(len(self.row()),1)
        self.assertEqual(self.receipts()[0][-1],'bad')

    def test_commit_rechecks_other_receipt(self):
        self.ready(False)
        self.begin()
        args = self.stage_other('f'*32)
        r.prepare(self.db,*args)
        items = c.roots(self.db.load_games()['B'])
        marker, previous = c.paths(items)
        notice, stages = r.staging(items,args[1])
        notice.rename(marker)
        items[0][0].rename(previous[0])
        stages[0].rename(items[0][0])
        self.assertEqual(c.classify(self.db,'B'),c.INSTALLED)
        with self.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET seal='bad'")
        before = self.db.path.read_bytes(),self.disk()
        with self.assertRaises(ValueError):r.commit(self.db,*args)
        self.assertEqual(before,(self.db.path.read_bytes(),self.disk()))

    def test_resealed_object_names_veto_before_insert(self):
        for case in ('foreign','duplicate','reverse','single','notice','retired-duplicate'):
            with self.subTest(case=case):
                self.ready(case!='single')
                self.begin()
                if case=='retired-duplicate':
                    self.retire_fixture()
                args = self.stage_other('f'*32)
                values = list(self.receipts()[0][:-1])
                evidence = json.loads(values[-1])
                objects = evidence['objects']
                if case.endswith('duplicate'):
                    objects[0][:2] = objects[1][:2]
                elif case=='reverse':
                    objects[0],objects[1] = objects[1],objects[0]
                elif case=='notice':
                    # Another real slot, but not the canonical notice root.
                    other = next(p for p in self.old if p.name[-64:]!=self.marker.name[-64:])
                    objects[-1][0] = '.savephoenix-v2-notice-'+other.name[-64:]
                else:
                    objects[0][:2] = ['.savephoenix-v2-previous-'+'f'*64,
                                      f'.savephoenix-v2-archive-{self.op}-'+'f'*64]
                values[-1] = c.encode(evidence)
                with self.db._connect() as conn:
                    conn.execute('UPDATE retirement_v2 SET evidence=?,seal=?',
                                 (values[-1],c.digest(values)))
                    conn.execute("""CREATE TRIGGER no_insert BEFORE INSERT ON recovery_v2
                        BEGIN SELECT RAISE(ABORT,'insert attempted'); END""")
                before = self.db.path.read_bytes(),self.disk()
                result = pending.inspect(self.db)
                with self.assertRaises(ValueError):r.prepare(self.db,*args)
                self.assertTrue(result.review)
                self.assertEqual(before,(self.db.path.read_bytes(),self.disk()))
