"""Synthetic SQLite, local files, process cuts and real cooperative locks."""
from pathlib import Path
import json
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import test_partial_backup as f
import test_recovery_lineage as lineage
from recovery_protocol import operations as o


class Operations(unittest.TestCase):
    fixture = f.PartialBackup.fixture
    setup_store = f.PartialBackup.setup_store
    run_backup = f.PartialBackup.run_backup
    pending = f.PartialBackup.pending
    reserve = f.PartialBackup.reserve
    partial = f.PartialBackup.partial
    retain = f.PartialBackup.retain
    crash_backup = f.PartialBackup.crash_backup
    other = f.PartialBackup.other
    setup_history = lineage.Lineage.setup_history
    register = lineage.fixtures.Classifier.register

    def test_policy_and_lifetime(self):
        self.setup_store()
        v = self.db.review_game('A')
        for action in ('history','backup','restore','usb','transfer','edit','diagnose'):
            self.assertTrue(v.allows(action))
        for action in ('automatic','drive','reconcile','unknown'):
            self.assertFalse(v.allows(action))
        with o.admit(self.db,v,'history') as check:
            self.assertTrue(check(self.cache/self.version))
        with self.assertRaises(ValueError):check()

    def test_pending_presence_only(self):
        self.setup_store(True)
        self.other()
        for path in [self.marker,o.c.paths(self.items)[1][0],o.c.app.restore_marker(self.items[0][0])]:
            path.write_bytes(b'broken')
            with patch.object(Path,'open',side_effect=AssertionError),patch.object(Path,'iterdir',side_effect=AssertionError):
                v = self.db.review_game('A')
                self.assertTrue(v.allows('rescue'))
                self.assertFalse(v.allows('backup'))
                self.assertTrue(self.db.review_game('B').allows('backup'))
            path.unlink()
        self.register()
        self.assertEqual(self.db.review_game('A').reasons,{'prepared'})
        self.db.save_games({'B':self.db.load_games()['B']})
        self.assertEqual(self.db.review_game('B').reasons,{'orphan'})

    def test_parent_veto(self):
        self.setup_history()
        v = self.db.review_game('A')
        self.assertIn('parent-review',v.reasons)
        self.assertFalse(v.allows('edit'))
        self.assertTrue(v.allows('rescue'))

    def test_reservations(self):
        for cut in ('reserve','prepare'):
            self.setup_store()
            self.other()
            self.crash_backup(cut)
            with patch.object(Path,'open',side_effect=AssertionError):
                v = self.db.review_game('A')
                self.assertTrue(v.operation)
                self.assertFalse(v.allows('reconcile','wrong'))
                self.assertEqual(v.allows('reconcile',v.operation),cut=='prepare')
                self.assertFalse(v.allows('backup'))
                self.assertTrue(self.db.review_game('B').allows('edit'))
            games = self.db.load_games()
            self.db.save_games({'B':dict(games['B'],save=str(self.home/'save'))})
            self.assertFalse(self.db.review_game('B').allows('edit'))

    def test_partial_exclusion(self):
        self.retain(self.partial())
        other = self.other()
        self.assertTrue(self.db.review_game('A').allows('backup'))
        moved = Path(other['cloud'])/self.version
        self.tmp.rename(moved)
        with patch.object(Path,'open',side_effect=AssertionError):
            self.assertFalse(self.db.review_game('A').allows('history'))
            v = self.db.review_game('B')
            with o.admit(self.db,v,'history') as check:
                with self.assertRaises(ValueError):check(moved)
                with self.assertRaises(ValueError):check(self.cache/self.version)
            with o.admit(self.db,v,'backup') as check:
                self.assertTrue(check(Path(other['save'])/'slot'))

    def test_stale_and_independent_updates(self):
        self.setup_store()
        self.other()
        a,b = [self.db.review_game(n) for n in ('A','B')]
        self.db.commit_game_edit(b,{'observe':False})
        games = self.db.load_games()
        self.db.commit_game_edit(a,{'observe':False})
        self.assertEqual(self.db.load_games(),dict(games,A=dict(games['A'],observe=False)))
        with self.assertRaises(ValueError):self.db.commit_game_edit(a,{'observe':False})
        fresh = self.db.review_game('A')
        self.db.remember_account('other')
        with self.assertRaises(ValueError):self.db.commit_game_edit(fresh,{'observe':False})

    def test_route_change_and_rename(self):
        self.setup_store()
        self.other()
        v = self.db.review_game('B')
        for path in (self.cache,self.home/'save'):
            with self.assertRaises(ValueError):self.db.commit_game_edit(v,{'save':str(path)})
        folder = self.home/'new'
        folder.mkdir()
        self.db.commit_game_edit(v,{'save':str(folder)})
        v = self.db.review_game('B')
        folder.rename(self.home/'elsewhere')
        folder.mkdir()
        with self.assertRaises(ValueError):self.db.commit_game_edit(v,{'observe':False})
        games = self.db.load_games()
        v = self.db.review_game('B')
        games['C'] = games.pop('B')
        self.db.save_games(games)
        with self.assertRaises(ValueError):self.db.commit_game_edit(v,{'observe':False})

    def test_busy_and_malformed(self):
        self.setup_store()
        with self.db._connect() as conn:
            conn.execute('BEGIN EXCLUSIVE')
            start = time.monotonic()
            self.assertEqual(self.db.review_game('A').reasons,{'busy'})
            self.assertLess(time.monotonic()-start,.5)
            conn.execute('INSERT INTO meta VALUES (?,?)',(o.b.PREFIX+'bad','bad'))
        self.assertFalse(self.db.review_game('A').allows('edit'))

    def test_rollback(self):
        self.setup_store()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER side AFTER UPDATE ON games BEGIN DELETE FROM games WHERE name='B'; END")
        games = self.db.load_games()
        with self.assertRaises(ValueError):self.db.commit_game_edit(self.db.review_game('A'),{'observe':False})
        self.assertEqual(self.db.load_games(),games)

    def test_contention(self):
        self.setup_store()
        self.other()
        script = """
import sys
from pathlib import Path
import json
from types import SimpleNamespace
from recovery_protocol import operations as o
db = SimpleNamespace(path=Path(sys.argv[1]),device=sys.argv[2])
with o.b._interlock(db):
    print('ready',flush=True)
    sys.stdin.readline()
"""
        v = self.db.review_game('B')
        with subprocess.Popen([sys.executable,'-B','-c',script,str(self.db.path),self.db.device],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            self.assertEqual(child.stdout.readline().strip(),'ready')
            with self.assertRaises(BlockingIOError),o.admit(self.db,v,'history'):self.fail()
            child.communicate('\n',timeout=4)
        with o.admit(self.db,v,'history') as check:check()

    def test_receipt_and_unrelated_game(self):
        import test_recovery_retirement as t
        self.install = lineage.fixtures.Classifier.install.__get__(self)
        t.Retirement.ready(self)
        t.Retirement.begin(self)
        self.other()
        v = self.db.review_game('A')
        self.assertIn('archive-open',v.reasons)
        self.assertFalse(v.allows('restore'))
        self.assertTrue(self.db.review_game('B').allows('edit'))
        with self.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET seal='bad'")
        self.assertFalse(self.db.review_game('B').allows('backup'))

    def test_late_marker_rollback(self):
        self.setup_store(True)
        before = self.db.load_games()
        v = self.db.review_game('A')
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER late AFTER UPDATE ON games BEGIN SELECT mark(); END")
        connect = o.sqlite3.connect
        def injected(path,**kwargs):
            conn = connect(path,**kwargs)
            if str(path).endswith('?mode=rw'):
                conn.create_function('mark',0,self.marker.touch)
            return conn
        with patch.object(o.sqlite3,'connect',injected),self.assertRaises(ValueError):
            self.db.commit_game_edit(v,{'observe':False})
        self.assertTrue(self.marker.exists())
        self.assertEqual(before,self.db.load_games())

    def test_lease_rechecks_live_owner(self):
        self.setup_store()
        v = self.db.review_game('A')
        with self.assertRaises(ValueError),o.admit(self.db,v,'transfer') as check:
            check(self.cache/self.version)
            self.db.remember_account(None)
            check(self.cache/self.version)
            self.fail('stale checkpoint')

    def prepared_fixture(self,legacy):
        self.setup_store(True)
        other = self.other()
        self.crash_backup('prepare')
        raw = self.pending()
        intent,_ = json.loads(raw)
        if legacy:
            # bc4bd560 used the same sealed fields except for source_ids.
            del intent['source_ids']
            with self.db._connect() as conn:
                self.assertEqual(conn.execute('UPDATE meta SET value=? WHERE value=?',
                    (o.b._encode(intent),raw)).rowcount,1)
        return intent,other

    def test_legacy_reconcile_disjoint_and_overlap(self):
        intent,other = self.prepared_fixture(True)
        before = self.pending()
        games = self.db.load_games()
        with patch.object(Path,'open',side_effect=AssertionError):
            a = self.db.review_game('A')
            self.assertTrue(a.allows('reconcile',intent['operation']))
            self.assertFalse(a.allows('backup'))
            self.db.commit_game_edit(self.db.review_game('B'),{'observe':False})
        self.assertEqual(self.db.load_games()['A'],games['A'])
        self.assertEqual(self.pending(),before)
        updated = self.db.load_games()
        self.db.save_games(dict(updated,B=dict(other,save=games['A']['save'])))
        self.assertFalse(self.db.review_game('B').allows('backup'))
        self.assertFalse(self.db.review_game('A').allows('reconcile',intent['operation']))
        self.db.save_games(updated)
        self.assertEqual(self.run_backup('B')[1],'created')
        self.assertEqual(self.pending(),before)
        self.assertEqual(self.run_backup()[1],'reconciled')

    def test_retained_identity_only_vetoes_unproven_or_matching_sources(self):
        for legacy in (True,False):
            intent,other = self.prepared_fixture(legacy)
            before = self.pending()
            with patch.object(o.b,'_write',side_effect=OSError),self.assertRaises(OSError):
                self.run_backup('B')
            with self.db._connect() as conn:
                raw, = conn.execute('SELECT value FROM meta WHERE key GLOB ?',
                    (o.b.PREFIX+o.c.digest([self.db.device,'B'])+'/*',)).fetchone()
            tmp,_ = o.b._paths(Path(other['cloud']),json.loads(raw)[0])
            tmp.write_bytes(b'unverified')
            self.retain(f.e.review_partial(self.db,'B'))
            with patch.object(Path,'open',side_effect=AssertionError):
                a = self.db.review_game('A')
                self.assertEqual(a.allows('reconcile',intent['operation']),not legacy)
                self.assertTrue(self.db.review_game('B').allows('backup'))
            self.assertEqual(self.run_backup('B')[1],'created')
            self.assertEqual(self.pending(),before)
            if legacy:
                with self.assertRaises(ValueError):self.run_backup()
                self.assertEqual(self.pending(),before)
            else:
                clash = o.b._encode(dict(intent,source_ids=sorted(a.excluded)))
                with self.db._connect() as conn:
                    conn.execute('UPDATE meta SET value=? WHERE value=?',(clash,before))
                self.assertFalse(self.db.review_game('A').allows('reconcile',intent['operation']))
                with self.db._connect() as conn:
                    conn.execute('UPDATE meta SET value=? WHERE value=?',(before,clash))
                self.assertEqual(self.run_backup()[1],'reconciled')
            self.assertEqual(tmp.read_bytes(),b'unverified')

    def test_present_ids_cannot_downgrade_to_legacy(self):
        intent,_ = self.prepared_fixture(False)
        ident = intent['source_ids'][0]
        for ids in (None,True,[],{},ident,[1],['bad'],[ident,ident],['f'*64,'a'*64]):
            raw = self.pending()
            with self.db._connect() as conn:
                conn.execute('UPDATE meta SET value=? WHERE value=?',
                             (o.b._encode(dict(intent,source_ids=ids)),raw))
            self.assertEqual(self.db.review_game('A').reasons,{'unverified'})
