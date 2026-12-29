"""Disposable files only. Subprocesses exit at the actual rename boundaries."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from recovery_protocol import archive as a, classifier as c, pending, retirement as t
import test_recovery_retirement as fixtures


CUT = """
import os,sys
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import archive as a
db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
index,after = map(int,sys.argv[3:])
move = a._move
count = 0
def cut(src,dst):
    global count
    if count==index and not after:os._exit(79)
    move(src,dst)
    if count==index:os._exit(79)
    count+=1
a._move = cut
a.archive(db,'A',a.plan(db,'A'),guard=lambda:True,confirm=lambda _:True)
"""


class Archive(unittest.TestCase):
    fixture = fixtures.Retirement.fixture
    register = fixtures.Retirement.register
    install = fixtures.Retirement.install
    ready = fixtures.Retirement.ready
    begin = fixtures.Retirement.begin
    disk = fixtures.Retirement.disk

    def setup_open(self,multi=True):
        self.ready(multi)
        self.begin()
        self.other = self.home/'other'
        self.other.mkdir()
        (self.other/'progress').write_bytes(b'B')
        self.review = a.plan(self.db,'A')

    def run_plan(self,review=None,guard=lambda:True,confirm=lambda _:True):
        return a.archive(self.db,'A',review or self.review,guard=guard,confirm=confirm)

    def snapshot(self):
        return self.db.path.read_bytes(),self.disk()

    def test_real_process_exits(self):
        for index in range(3):
            for after in (0,1):
                with self.subTest(index=index,after=after):
                    self.setup_open()
                    before = self.db.path.read_bytes()
                    expected = [(p.stat().st_ino,c.state(p,k)) for p,(_,k) in zip(self.old,self.items)]
                    notice = self.marker.stat().st_ino,self.marker.read_bytes()
                    cmd = [sys.executable,'-B','-c',CUT,str(self.db.path),self.db.device,str(index),str(after)]
                    self.assertEqual(subprocess.run(cmd,timeout=30).returncode,79)
                    for p in self.files:p.write_bytes(b'new active')
                    review = a.plan(self.db,'A')
                    n = index+after
                    self.assertEqual([s for _,_,s in review.objects],['archived']*n+['origin']*(3-n))
                    if n:
                        with self.assertRaises(ValueError):self.run_plan()
                    result = self.run_plan(review)
                    self.assertEqual(result,self.run_plan(result))
                    for (src,dst,status),(_,kind),proof in zip(result.objects,self.items,expected):
                        self.assertFalse(src.exists())
                        self.assertEqual(status,'archived')
                        self.assertEqual((dst.stat().st_ino,c.state(dst,kind)),proof)
                    archived = result.objects[-1][1]
                    self.assertEqual((archived.stat().st_ino,archived.read_bytes()),notice)
                    self.assertTrue(all(p.read_bytes()==b'new active' for p in self.files))
                    self.assertEqual((self.other/'progress').read_bytes(),b'B')
                    self.assertEqual(self.db.path.read_bytes(),before)
                    result = pending.inspect(self.db)
                    self.assertEqual(result.reasons['A'],{'committed','archive-open'})
                    self.assertFalse(result.blocked('B'))

    def test_invalid_plans_preserve_everything(self):
        for case in ('both','missing','order','notice-first','notice','identity','content','zip',
                     'owner','other','alias','stage','receipt','active-type','legacy'):
            with self.subTest(case=case):
                self.setup_open()
                src,dst,_ = self.review.objects[0]
                if case=='both':dst.write_bytes(b'other')
                if case=='missing':src.rename(self.home/'held')
                if case in ('order','notice-first'):
                    s,d,_ = self.review.objects[1 if case=='order' else 2]
                    s.rename(d)
                if case=='notice':self.marker.write_bytes(b'not a notice')
                if case=='identity':
                    src.rename(self.home/'held')
                    src.write_bytes((self.home/'held').read_bytes())
                if case=='content':(self.old[1]/'slot').write_text('later')
                if case=='zip':(self.home/'cache'/self.version).rename(self.home/'held')
                if case=='owner':self.db.remember_account('different')
                if case=='other':
                    games = self.db.load_games()
                    games['B']['save'] = str(dst/'inner')
                    self.db.save_games(games)
                if case=='alias':dst.symlink_to(self.other)
                if case=='stage':a.r.staging(self.items,self.op)[0].touch()
                if case=='receipt':
                    with self.db._connect() as conn:conn.execute("UPDATE retirement_v2 SET seal='bad'")
                if case=='active-type':
                    self.files[1].rename(self.home/'held')
                    self.files[1].mkdir()
                if case=='legacy':c.journal([self.items[0]]).touch()
                before = self.snapshot()
                with self.assertRaises((OSError,ValueError)):a.plan(self.db,'A')
                with self.assertRaises((OSError,ValueError)):self.run_plan()
                self.assertEqual(before,self.snapshot())

    def test_null_prior_and_single(self):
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
        self.begin()
        review = a.plan(self.db,'A')
        src,dst,status = review.objects[0]
        self.assertEqual(status,'absent')
        for p in (src,dst):
            p.touch()
            with self.assertRaises(ValueError):self.run_plan(review)
            p.unlink()
        self.assertEqual([s for _,_,s in self.run_plan(review).objects],['absent','archived'])
        self.assertFalse(src.exists() or dst.exists())

    def test_denial_cancel_and_context_change(self):
        self.setup_open(False)
        before = self.snapshot()
        for response in (False,None,1):
            with self.assertRaises(ValueError):self.run_plan(confirm=lambda _:response)
            with self.assertRaises(ValueError):self.run_plan(guard=lambda:response)
        self.assertEqual(before,self.snapshot())
        def change(_):
            games = self.db.load_games()
            games['B']['cloud'] = str(self.home/'different')
            self.db.save_games(games)
            return True
        with self.assertRaises(ValueError):self.run_plan(confirm=change)
        self.assertEqual(before[1],self.disk())

    def test_no_replace_at_move(self):
        self.setup_open(False)
        real = a._move
        def occupied(src,dst):
            dst.write_bytes(b'not ours')
            real(src,dst)
        with patch.object(a,'_move',occupied), self.assertRaises(a.UnverifiedArchive):
            self.run_plan()
        src,dst,_ = self.review.objects[0]
        self.assertEqual(dst.read_bytes(),b'not ours')
        self.assertEqual((src/'slot').read_text(),'unsaved')
        self.assertTrue(self.marker.exists())

    def test_failure_and_new_review(self):
        for case in ('permission','sync','cancel','owner','receipt','prior'):
            with self.subTest(case=case):
                self.setup_open()
                real = a._move
                def interrupt(src,dst):
                    if case=='permission':raise PermissionError()
                    real(src,dst)
                    if case=='owner':self.db.remember_account('changed')
                    if case=='receipt':
                        with self.db._connect() as conn:conn.execute("DELETE FROM retirement_v2")
                    if case=='prior':(self.old[1]/'slot').write_text('later')
                def guard():
                    return case!='cancel' or self.old[0].exists()
                with patch.object(a,'_move',interrupt), patch.object(a,'_sync',
                        side_effect=OSError() if case=='sync' else None), self.assertRaises(a.UnverifiedArchive):
                    self.run_plan(guard=guard)
                self.assertTrue(self.marker.exists() and self.old[1].exists())
                self.assertTrue(all(p.read_text()=='first' for p in self.files))
                if case in ('owner','receipt','prior'):
                    with self.assertRaises(ValueError):a.plan(self.db,'A')
                else:
                    self.run_plan(a.plan(self.db,'A'))

    def test_reentrant_writer_and_active_never_hashed(self):
        self.setup_open()
        original = c.app.hash_file
        def checked(path,*args,**kwargs):
            self.assertNotIn(Path(path),self.files)
            return original(path,*args,**kwargs)
        def confirm(plan):
            with self.assertRaises((ValueError,OSError)):
                self.run_plan()
            return True
        with patch.object(c.app,'hash_file',checked):
            self.run_plan(confirm=confirm)

    def test_archived_content_changed_before_retry(self):
        self.setup_open()
        src,dst,_ = self.review.objects[0]
        src.rename(dst)
        review = a.plan(self.db,'A')
        dst.write_text('altered')
        before = self.snapshot()
        with self.assertRaises(ValueError):self.run_plan(review)
        self.assertEqual(self.snapshot(),before)
