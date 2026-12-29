"""Synthetic PG archives and real process termination, never application profiles."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from perfil_db import ProfileDB
import test_recovery_prepared as fixtures
from recovery_protocol import archive, classifier as c, continuation as x, prepared, registry


CUT = """
import os, sys
from pathlib import Path
from contextlib import contextmanager
from perfil_db import ProfileDB
from recovery_protocol import continuation as x, prepared, registry, archive
db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
index, after = map(int,sys.argv[3:])
move,write = archive._move,registry._write
count = 0
def cut(src,dst):
    global count
    if count==index and not after: os._exit(79)
    move(src,dst)
    if count==index: os._exit(79)
    count += 1
@contextmanager
def transaction(db):
    with write(db) as conn:
        yield conn
        if index==-1 and not after: os._exit(79)
    if index==-1: os._exit(79)
archive._move,registry._write = cut,transaction
x.resume(db,'A',prepared.plan(db,'A'),guard=lambda:True,confirm=lambda _:True)
"""


class Continuation(unittest.TestCase):
    fixture = fixtures.Prepared.fixture
    setup_operation = fixtures.Prepared.setup_operation
    start = fixtures.Prepared.start
    disk = fixtures.Prepared.disk

    def resume(self, guard=lambda:True, confirm=lambda _:True):
        return x.resume(self.db,'A',prepared.plan(self.db,'A'),guard=guard,confirm=confirm)

    def test_cuts(self):
        for multi in (False,True):
            for missing in (False,True):
                moves = 3 + 2*multi - missing
                for i in range(-1,moves):
                    for after in (0,1):
                        with self.subTest(multi=multi,missing=missing,index=i,after=after):
                            self.start(multi,missing)
                            before = self.db.restore_context('A')[0]['B']
                            cut = subprocess.run([sys.executable,'-B','-c',CUT,str(self.db.path),
                                                  self.db.device,str(i),str(after)],timeout=30)
                            self.assertEqual(cut.returncode,79)
                            self.db = ProfileDB(self.db.path,self.home/'absent')
                            if i==-1 and after:
                                with self.assertRaises(prepared.ReviewRequired):
                                    self.resume()
                            else:
                                self.assertEqual(self.resume(),self.op)
                            self.assertEqual(c.classify(self.db,'A'),c.COMMITTED)
                            self.assertEqual(self.db.restore_context('A')[0]['B'],before)
                            self.assertEqual([c.state(p,k) for p,(_,k) in zip(self.old,self.items)],
                                             json.loads(self.args[3])['prior'])
                            self.assertTrue(all(p.read_text()=='first' for p in self.files))
                            self.assertTrue(self.marker.exists())

    def test_consent_and_cooperation(self):
        self.start()
        plan = prepared.plan(self.db,'A')
        before = self.disk(), self.db.path.read_bytes()
        for guard,confirm in ((True,None),(True,lambda _:False),(False,lambda _:True)):
            with self.assertRaises(ValueError):
                x.resume(self.db,'A',plan,guard=lambda:guard,confirm=confirm)
        with patch.object(x,'monotonic',return_value=plan.issued+121), self.assertRaises(ValueError):
            x.resume(self.db,'A',plan,guard=lambda:True,confirm=lambda _:True)
        def competing(_):
            with self.assertRaises(BlockingIOError):
                self.resume()
            return False
        with self.assertRaises(ValueError):
            self.resume(confirm=competing)
        self.assertEqual(before,(self.disk(),self.db.path.read_bytes()))

    def test_change_on_confirmation(self):
        for case in ('account','stage','missing','active','source','identity','notice'):
            with self.subTest(case=case):
                self.start()
                def change(_):
                    slot = self.staged[0]/'slot'
                    if case=='account':
                        self.db.remember_account('another')
                    elif case=='active':
                        self.files[0].write_text('advance')
                    elif case=='identity':
                        slot.rename(self.home/'original')
                        slot.write_text('first')
                    elif case=='source':
                        (Path(self.g['cloud'])/self.version).write_text('changed')
                    elif case=='missing':
                        slot.rename(self.home/'lost')
                    elif case=='notice':
                        self.notice.write_text('invalid')
                    else:
                        slot.write_text('different')
                    return True
                with patch.object(archive,'_move') as move, self.assertRaises(prepared.ReviewRequired):
                    self.resume(confirm=change)
                move.assert_not_called()
                self.assertTrue(self.notice.exists())

    def test_stop_and_review(self):
        self.start()
        with self.assertRaises(x.UnverifiedRestore):
            self.resume(guard=lambda:not self.old[0].exists())
        self.assertEqual(prepared.plan(self.db,'A').slots[0][-1],'displaced')
        self.assertEqual((self.old[0]/'slot').read_text(),'unsaved')
        self.assertEqual(self.resume(),self.op)

    def test_no_replace(self):
        self.start()
        move = archive._move
        def occupy(src,dst):
            if dst == self.old[0]:
                dst.write_text('foreign')
            move(src,dst)
        with patch.object(archive,'_move',occupy), self.assertRaises(x.UnverifiedRestore):
            self.resume()
        self.assertEqual(self.old[0].read_text(),'foreign')
        self.assertEqual(self.files[0].read_text(),'unsaved')
        self.assertTrue(self.staged[0].exists())

    def test_late_change_and_sync_failure(self):
        self.start()
        with patch.object(archive,'_sync',side_effect=OSError), self.assertRaises(x.UnverifiedRestore):
            self.resume()
        self.assertEqual(prepared.plan(self.db,'A').notice,'final')
        def late():
            if not self.staged[0].exists():
                self.files[0].write_text('later')
            return True
        with self.assertRaises(x.UnverifiedRestore):
            self.resume(guard=late)
        self.assertEqual(self.files[0].read_text(),'later')
        self.assertEqual(c.read(self.db,'A')[2][0][3],'prepared')
        self.assertTrue(self.marker.exists())

    def test_rollback_then_lost_ack(self):
        self.start()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER fail BEFORE UPDATE ON recovery_v2 BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(x.UnverifiedRestore):
            self.resume()
        self.assertEqual(c.classify(self.db,'A'),c.INSTALLED)
        self.assertEqual(self.db.restore_context('A')[0]['A'],self.g)
        with self.db._connect() as conn:
            conn.execute('DROP TRIGGER fail')
        before = self.disk()
        commit = registry.commit
        def lost(*args,**kwargs):
            commit(*args,**kwargs)
            raise OSError
        with patch.object(registry,'commit',lost), self.assertRaises(x.UnverifiedRestore):
            self.resume()
        self.assertEqual(c.classify(self.db,'A'),c.COMMITTED)
        self.assertEqual(before,self.disk())
