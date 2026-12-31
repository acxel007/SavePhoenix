"""Only synthetic PG files, disposable SQLite and real process boundaries."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_recovery_protocol as fixtures
from perfil_db import ProfileDB
from recovery_protocol import classifier as c, continuation, pending, prepared, registry as r, staging as s


CUT = """
import os,sys
from pathlib import Path
from contextlib import contextmanager
from perfil_db import ProfileDB
from recovery_protocol import staging as s, registry as r

db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
version,cut = sys.argv[3:]
view = s.review(db,'A',version)
print(view.operation, flush=True)
write,copy,fsync = r._write,s._copy,os.fsync
def stop(point):
    if point==cut: os._exit(73)
@contextmanager
def transaction(db):
    with write(db) as conn:
        yield conn
        phase = conn.execute('SELECT phase FROM recovery_v2').fetchone()[0]
        stop('before-'+phase)
    stop('after-'+phase)
def extract(*args):
    result = copy(*args)
    stop('staged')
    return result
def sync(fd):
    fsync(fd)
    stop('first-file')
r._write,s._copy,os.fsync = transaction,extract,sync
s.stage(db,view,guard=lambda:True,confirm=lambda _:True)
"""


class Staging(unittest.TestCase):
    fixture = fixtures.Classifier.fixture

    def start(self,multi=False,missing=False):
        self.fixture(multi)
        if missing:
            self.items[0][0].rename(self.home/'removed')
        self.games = self.db.restore_context('A')
        self.source = Path(self.g['cloud'])/self.version
        self.prior = [c.state(p,k) for p,k in self.items]
        self.zip = self.source.read_bytes()

    def verify(self,phase):
        self.assertEqual([c.state(p,k) for p,k in self.items],self.prior)
        self.assertEqual(self.db.restore_context('A'),self.games)
        self.assertEqual(self.source.read_bytes(),self.zip)
        self.assertFalse(any(p.exists() for p in [self.marker,*self.old]))
        index = pending.inspect(self.db)
        self.assertFalse(index.blocked('B'))
        self.assertEqual(index.reasons['A'],{phase} if phase else set())

    def test_real_cuts(self):
        for cut in ('before-staging','after-staging','first-file','staged',
                    'before-prepared','after-prepared'):
            with self.subTest(cut=cut):
                self.start(True)
                proc = subprocess.run([sys.executable,'-B','-c',CUT,str(self.db.path),
                                       self.db.device,self.version,cut],capture_output=True,text=True,timeout=20)
                self.assertEqual(proc.returncode,73,proc.stderr)
                op = proc.stdout.strip()
                self.db = ProfileDB(self.db.path,self.home/'absent')
                temp, stages = r.staging(self.items,op)
                phase = {'before-staging':None,'after-prepared':'prepared'}.get(cut,'staging')
                self.verify(phase)
                self.assertEqual(temp.exists(),cut in ('before-prepared','after-prepared'))
                self.assertEqual(any(p.exists() for p in stages),cut not in ('before-staging','after-staging'))
                if phase=='staging':
                    with self.assertRaises(ValueError):
                        prepared.plan(self.db,'A')
                    with self.assertRaises(ValueError):
                        s.review(self.db,'A',self.version)
                    self.verify('staging')
                if phase=='prepared':
                    self.assertEqual(prepared.plan(self.db,'A').operation,op)

    def test_ready_and_separate_continuation(self):
        for multi in (False,True):
            for missing in (False,True):
                self.start(multi,missing)
                view = s.review(self.db,'A',self.version)
                plan = s.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
                self.verify('prepared')
                self.assertEqual(plan.notice,'temporary')
                self.assertEqual(plan.slots[0][-1],'prior-null' if missing else 'origin')
                self.assertEqual(continuation.resume(self.db,'A',plan,guard=lambda:True,
                                                     confirm=lambda _:True),view.operation)
                self.assertEqual(c.classify(self.db,'A'),c.COMMITTED)

    def test_cancel_and_contention(self):
        self.start()
        view = s.review(self.db,'A',self.version)
        with self.assertRaises(ValueError):
            s.stage(self.db,view,guard=lambda:True)
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with self.assertRaises(s.InspectPending):
                s.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        self.verify(None)
        def guard():
            return not pending.inspect(self.db).blocked('A')
        with self.assertRaises(s.InspectPending):
            s.stage(self.db,view,guard=guard,confirm=lambda _:True)
        self.verify('staging')

    def test_occupied_and_space(self):
        self.start()
        view = s.review(self.db,'A',self.version)
        temp, stages = r.staging(self.items,view.operation)
        for path in (temp,*stages):
            path.write_bytes(b'other')
            with self.assertRaises(ValueError):
                s.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
            self.assertEqual(path.read_bytes(),b'other')
            path.rename(self.home/('other'+path.name))
        with patch.object(s.shutil,'disk_usage') as usage, self.assertRaises(ValueError):
            usage.return_value.free = 0
            s.review(self.db,'A',self.version)
        self.verify(None)

    def test_source_changed(self):
        self.start()
        view = s.review(self.db,'A',self.version)
        def confirm(_):
            self.source.rename(self.home/'original')
            self.source.write_bytes(self.zip)
            return True
        with self.assertRaises(ValueError):
            s.stage(self.db,view,guard=lambda:True,confirm=confirm)
        self.verify(None)
        self.source.write_bytes(b'bad')
        with self.assertRaises(s.zipfile.BadZipFile):
            s.review(self.db,'A',self.version)

    def test_guard_at_cas_boundaries(self):
        for sql in ('UPDATE','INSERT'):
            for point in ('entry','BEFORE','AFTER','last-check','post-commit','lost-ack'):
                with self.subTest(sql=sql,point=point):
                    self.start()
                    view = s.review(self.db,'A',self.version)
                    temp,stages = r.staging(self.items,view.operation)
                    final = sql=='UPDATE'
                    allowed = True
                    cas,write,unused = s._cas,r._validated_write,r._unused

                    def cancel():
                        nonlocal allowed
                        allowed = 1 if point=='AFTER' else False

                    def enter(*args,**kwargs):
                        if point=='entry' and temp.exists()==final:cancel()
                        return cas(*args,**kwargs)

                    def validate(conn,*args):
                        unused(conn,*args)
                        if point=='last-check' and temp.exists()==final and conn.total_changes:
                            cancel()

                    @contextmanager
                    def transaction(*args):
                        target = temp.exists()==final
                        with write(*args) as conn:
                            if target and point in ('BEFORE','AFTER'):
                                conn.create_function('cancel_stage',0,cancel)
                                conn.execute(f'CREATE TEMP TRIGGER flip {point} {sql} ON recovery_v2 '
                                             'BEGIN SELECT cancel_stage(); END')
                            yield conn
                        if target and point in ('post-commit','lost-ack'):
                            cancel()
                            if point=='lost-ack':raise OSError('lost ack')

                    with patch.object(s,'_cas',enter), patch.object(r,'_validated_write',transaction), \
                            patch.object(r,'_unused',validate), self.assertRaises(s.InspectPending):
                        s.stage(self.db,view,guard=lambda:allowed,confirm=lambda _:True)
                    self.assertIsNot(allowed,True)
                    phase = 'staging' if final else None
                    if point in ('post-commit','lost-ack'):phase = 'prepared' if final else 'staging'
                    self.verify(phase)
                    self.assertEqual(temp.exists(),final)
                    self.assertEqual(stages[0].exists(),final)
                    if final:
                        self.assertEqual((stages[0]/'slot').read_text(),'first')
                        self.assertTrue(temp.read_bytes())

    def test_failed_transition_no_bypass(self):
        self.start()
        view = s.review(self.db,'A',self.version)
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER fail BEFORE UPDATE ON recovery_v2 BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(s.InspectPending) as error:
            s.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        self.assertIsInstance(error.exception.__cause__,sqlite3.IntegrityError)
        with self.assertRaises(ValueError):
            r.proposal(self.db,'A',view.operation,self.version)
        self.verify('staging')

    def test_replacement_after_admission_and_late_guard(self):
        for case in ('file','occupied','owner','cancel','tampered'):
            with self.subTest(case=case):
                self.start()
                view = s.review(self.db,'A',self.version)
                temp,stages = r.staging(self.items,view.operation)
                copy = s._copy
                def inject(*args):
                    if case=='file':
                        self.source.rename(self.home/'original')
                        self.source.write_bytes(self.zip)
                    if case=='occupied':
                        stages[0].write_text('foreign')
                    return copy(*args)
                def guard():
                    if temp.exists():
                        if case=='owner':
                            self.db.remember_account('changed')
                        if case=='tampered':
                            (stages[0]/'slot').write_text('changed')
                        if case=='cancel':
                            return False
                    return True
                with patch.object(s,'_copy',inject), self.assertRaises(s.InspectPending):
                    s.stage(self.db,view,guard=guard,confirm=lambda _:True)
                if case=='occupied':
                    self.assertEqual(stages[0].read_text(),'foreign')
                if case=='owner':
                    self.assertEqual(self.db.last_account(),'changed')
                    self.assertEqual(c.read(self.db,'A')[2][0][3],'staging')
                else:
                    self.verify('staging')

    def test_independent_profile_and_competing_stage(self):
        self.start()
        view = s.review(self.db,'A',self.version)
        other = s.review(self.db,'A',self.version)
        def guard():
            if pending.inspect(self.db).blocked('A'):
                with self.assertRaises(ValueError):
                    s.stage(self.db,other,guard=lambda:True,confirm=lambda _:True)
                return False
            return True
        with self.assertRaises(s.InspectPending):
            s.stage(self.db,view,guard=guard,confirm=lambda _:True)
        self.verify('staging')
        self.assertTrue(r.retired_stages_clear(r.staging(self.items,other.operation)[1]))
