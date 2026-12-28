from pathlib import Path
import time
import unittest
from unittest.mock import patch

import test_recovery_protocol as fixtures
from recovery_protocol.pending import inspect
from recovery_protocol import classifier as c


class Pending(unittest.TestCase):
    fixture = fixtures.Classifier.fixture
    register = fixtures.Classifier.register
    install = fixtures.Classifier.install

    def setUp(self):
        self.fixture(True)

    def test_row_without_marker_and_independent_edit(self):
        self.register()
        games = self.db.load_games()
        result = inspect(self.db)
        self.assertEqual(result.reasons['A'], {'prepared'})
        self.assertFalse(result.blocked('B'))
        self.assertTrue(result.blocked('unknown'))
        for change in ({'A':dict(self.g, save=str(self.home/'new'))},
                       {'A':dict(self.g, account='different')}, {'C':self.g}, {}):
            self.assertTrue(inspect(self.db, proposed=dict(change,B=games['B'])).rejected)
        self.assertTrue(inspect(self.db, owner=None).rejected)
        self.assertTrue(inspect(self.db, expected_owner='other').rejected)
        self.assertTrue(inspect(self.db, expected={}).rejected)
        games['B']['save'] = str(self.home/'new')
        self.assertFalse(inspect(self.db, proposed=games, expected_owner='owner').rejected)

    def test_committed_without_files(self):
        self.install(True)
        self.marker.unlink()
        for i,p in enumerate(self.old):
            p.rename(self.home/f'kept{i}')
        self.assertEqual(inspect(self.db).reasons['A'], {'committed'})

    def test_presence_no_content_or_writes(self):
        self.marker.write_bytes(b'bad')
        self.old[0].mkdir()
        before = self.db.path.read_bytes()
        with patch.object(Path,'open',side_effect=AssertionError), patch.object(Path,'iterdir',side_effect=AssertionError), \
             patch.object(c,'state',side_effect=AssertionError), patch.object(c,'source',side_effect=AssertionError):
            result = inspect(self.db)
        self.assertEqual(result.reasons['A'], {'notice','previous'})
        self.assertFalse(result.blocked('B'))
        self.assertEqual(before,self.db.path.read_bytes())

    def test_legacy_orders_and_durable_only(self):
        for p in c.aliases(self.g,self.items):
            p.write_text('broken')
            self.assertEqual(inspect(self.db).reasons['A'], {'legacy-marker'})
            p.unlink()
        self.db.marker_evidence(c.app._marker_key(p), prepare='abc')
        self.assertEqual(inspect(self.db).reasons['A'], {'legacy-proof'})
        self.db.save_games({'B':self.db.load_games()['B']})
        self.assertEqual(inspect(self.db).review,'orphan')

    def test_orphan_is_global_until_reinspection(self):
        self.register()
        games = self.db.load_games()
        self.db.save_games({'B':games['B']})
        result = inspect(self.db)
        self.assertEqual(result.review,'orphan')
        self.assertTrue(result.blocked('B'))
        self.db.save_games(games)
        self.assertFalse(inspect(self.db).blocked('B'))

    def test_reserved_overlap_and_alias(self):
        games = self.db.load_games()
        for p in (self.home/'.SAVEPHOENIX-V2-orphan'/'x',self.marker,self.old[1],
                  self.files[0],self.home/'cache'/'..'/'save', self.home/'x.previa-01234567'):
            candidate = dict(games,B=dict(games['B'],save=str(p)))
            self.assertTrue(inspect(self.db,proposed=candidate).rejected,p)
        games['B']['save'] = str(self.old[0])
        games['C'] = dict(save=str(self.home/'independent'))
        self.db.save_games(games)
        result = inspect(self.db)
        self.assertTrue(result.blocked('A'))
        self.assertTrue(result.blocked('B'))
        self.assertFalse(result.blocked('C'))

    def test_missing_schema_vs_malformed(self):
        with self.db._connect() as conn:
            conn.execute('DROP TABLE recovery_v2')
        before = self.db.path.read_bytes()
        result = inspect(self.db)
        self.assertEqual(result.schema,'absent')
        self.assertFalse(result.blocked('A'))
        self.assertEqual(before,self.db.path.read_bytes())
        with self.db._connect() as conn:
            conn.execute('CREATE TABLE recovery_v2(profile TEXT)')
        self.assertEqual(inspect(self.db).review,'unverified')
        self.db.path.rename(self.home/'other.db')
        self.assertEqual(inspect(self.db).review,'missing')
        self.assertFalse(self.db.path.exists())

    def test_busy_and_retry(self):
        with self.db._connect() as conn:
            conn.execute('BEGIN EXCLUSIVE')
            start = time.monotonic()
            self.assertEqual(inspect(self.db).review,'busy')
            self.assertLess(time.monotonic()-start,1)
        self.assertFalse(inspect(self.db).blocked('A'))

    def test_renamed_table_is_not_absence(self):
        self.register()
        with self.db._connect() as conn:
            conn.execute('ALTER TABLE recovery_v2 RENAME TO displaced')
        self.assertEqual(inspect(self.db).review,'unverified')

    def test_owner_changes_during_inspection(self):
        original = c.namespace
        def changed(*args,**kwargs):
            self.db.remember_account('unrelated')
            return original(*args,**kwargs)
        with patch.object(c,'namespace',changed):
            self.assertEqual(inspect(self.db).review,'stale')
        self.assertEqual(inspect(self.db).owner,'unrelated')

    def test_stale_save_and_legacy_history(self):
        import json
        with self.db._connect() as conn:
            conn.execute('INSERT INTO meta VALUES (?,?)', ('restore/'+json.dumps([self.db.device,'A']),'history'))
        self.assertFalse(inspect(self.db).blocked('A'))
        games = self.db.load_games()
        games['A']['save'] = str(self.home/'original')
        self.db.save_games(games)
        c.app.restore_marker(self.home/'original').touch()
        self.assertEqual(inspect(self.db).reasons['A'], {'legacy-marker'})

    def test_deleted_profile_reservations_still_excluded(self):
        candidate = {'C':dict(save=str(self.home))}
        self.assertTrue(inspect(self.db,proposed=candidate).rejected)
