"""Synthetic files and SQLite only. Never starts the application."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_recovery_archive as fixtures
import test_recovery_retirement as receipt_fixtures
from recovery_protocol import archive as a, classifier as c, closure as close, pending
from recovery_protocol import registry as r, retirement as t


CUT = """
import os,sys
from pathlib import Path
from contextlib import contextmanager
from perfil_db import ProfileDB
from recovery_protocol import archive, closure, registry as r
db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
write = r._write
@contextmanager
def crash(db):
    with write(db) as conn:
        yield conn
        assert conn.total_changes==2
        if sys.argv[3]=='before':os._exit(81)
    os._exit(82)
r._write = crash
closure.close(db,'A',archive.plan(db,'A'),guard=lambda:True,confirm=lambda _:True)
"""


class Closure(unittest.TestCase):
    fixture = fixtures.Archive.fixture
    register = fixtures.Archive.register
    install = fixtures.Archive.install
    ready = fixtures.Archive.ready
    begin = fixtures.Archive.begin
    disk = fixtures.Archive.disk
    setup_open = fixtures.Archive.setup_open
    run_plan = fixtures.Archive.run_plan

    def setup_archive(self,multi=True):
        self.setup_open(multi)
        self.archived = self.run_plan()
        for p in self.files:p.write_bytes(b'advanced after archive')

    def finish(self,guard=lambda:True,confirm=lambda _:True):
        return close.close(self.db,'A',self.archived,guard=guard,confirm=confirm)

    def check_phase(self,phase):
        self.assertEqual(close.outcome(self.db,self.op),phase)
        with self.db._connect() as conn:
            self.assertEqual(conn.execute('SELECT phase FROM recovery_v2').fetchall(),
                             [('committed',)] if phase=='open' else [])
        index = pending.inspect(self.db)
        self.assertEqual(index.blocked('A'),phase=='open')
        self.assertFalse(index.blocked('B'))

    def test_hard_exit_both_sides_of_commit(self):
        for cut,code in [('before',81),('after',82)]:
            self.setup_archive()
            before = self.disk(),self.db.load_games()
            cmd = [sys.executable,'-B','-c',CUT,str(self.db.path),self.db.device,cut]
            self.assertEqual(subprocess.run(cmd,timeout=30).returncode,code)
            # A normal read/write open lets SQLite recover its own hot journal.
            with self.db._connect() as conn:conn.execute('SELECT * FROM settings').fetchall()
            self.check_phase('open' if cut=='before' else 'retired')
            if cut=='before':
                self.archived = a.plan(self.db,'A')
                self.assertEqual(self.finish(),self.op)
            self.check_phase('retired')
            with self.assertRaises(ValueError):self.finish()
            self.assertEqual(before,(self.disk(),self.db.load_games()))

    def test_rollback_trigger_and_busy(self):
        self.setup_archive(False)
        before = self.disk(),self.db.load_games()
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with self.assertRaises(close.UncertainClose): self.finish()
        for command in ("DELETE FROM games WHERE name='B'", "SELECT RAISE(ABORT,'rollback')"):
            with self.db._connect() as conn:
                conn.execute(f'CREATE TRIGGER fail AFTER DELETE ON recovery_v2 BEGIN {command}; END')
            with self.assertRaises(close.UncertainClose) as err:self.finish()
            self.assertEqual(err.exception.phase,'open')
            self.check_phase('open')
            self.assertEqual(before,(self.disk(),self.db.load_games()))
            with self.db._connect() as conn:conn.execute('DROP TRIGGER fail')
        self.finish()
        self.check_phase('retired')

    def test_partial_cancel_and_sync_failure(self):
        self.setup_open()
        self.archived = self.review
        with self.assertRaises(ValueError):self.finish()
        self.archived = self.run_plan()
        before = self.disk(),self.db.path.read_bytes()
        for response in (False,None,1):
            with self.assertRaises(ValueError):self.finish(confirm=lambda _:response)
            with self.assertRaises(ValueError):self.finish(guard=lambda:response)
        with patch.object(a,'_sync',side_effect=OSError()),self.assertRaises(OSError):
            self.finish()
        self.assertEqual(before,(self.disk(),self.db.path.read_bytes()))
        self.check_phase('open')

    def test_race_after_last_inspection(self):
        original = r._write
        for case in ('B','owner','profile','receipt','zip','nested','working','stage','legacy','notice'):
            with self.subTest(case=case):
                self.setup_archive()
                @contextmanager
                def inject(db):
                    if case=='B':
                        games = db.load_games()
                        games['B']['save'] = str(self.old[0])
                        db.save_games(games)
                    if case=='owner':db.remember_account('different')
                    if case=='profile':
                        games = db.load_games()
                        games['A']['mode']='changed'
                        db.save_games(games)
                    if case=='receipt':
                        with db._connect() as conn:conn.execute("UPDATE retirement_v2 SET seal='bad'")
                    if case=='zip':(self.home/'cache'/self.version).write_bytes(b'changed')
                    if case=='nested':(self.archived.objects[1][1]/'slot').write_bytes(b'modified')
                    if case=='working':self.old[1].mkdir()
                    if case=='stage':r.staging(self.items,self.op)[1][0].touch()
                    if case=='legacy':c.journal([self.items[0]]).touch()
                    if case=='notice':self.archived.objects[-1][1].write_bytes(b'changed')
                    self.expected = self.disk(),db.load_games()
                    with original(db) as conn:yield conn
                with patch.object(r,'_write',inject),self.assertRaises(close.UncertainClose):
                    self.finish()
                self.assertEqual(self.expected,(self.disk(),self.db.load_games()))
                with self.db._connect() as conn:
                    self.assertEqual(conn.execute('SELECT phase FROM recovery_v2').fetchone(),('committed',))
                    self.assertEqual(conn.execute('SELECT phase FROM retirement_v2').fetchone(),('open',))

    def test_guard_inside_close(self):
        original = r._write
        for event,value in [('entry',False),('BEFORE UPDATE ON retirement_v2',False),
                            ('AFTER UPDATE ON retirement_v2',1),('BEFORE DELETE ON recovery_v2',None),
                            ('AFTER DELETE ON recovery_v2',False),('AFTER DELETE ON recovery_v2',OSError())]:
            with self.subTest(event=event,value=value):
                self.setup_archive()
                before = self.disk(),self.db.load_games(),c.read(self.db,'A')
                fired = []
                def guard():
                    if not fired:return True
                    if isinstance(value,Exception):raise value
                    return value
                @contextmanager
                def race(db):
                    with original(db) as conn:
                        if event=='entry':fired.append(True)
                        else:
                            conn.create_function('reopen',0,lambda:fired.append(True))
                            conn.execute('CREATE TEMP TRIGGER race '+event+' BEGIN SELECT reopen(); END')
                        yield conn
                with patch.object(r,'_write',race),self.assertRaises(close.UncertainClose) as err:
                    self.finish(guard=guard)
                self.assertTrue(fired)
                self.assertEqual(err.exception.phase,'open')
                self.check_phase('open')
                self.assertEqual(before,(self.disk(),self.db.load_games(),c.read(self.db,'A')))
                self.archived = a.plan(self.db,'A')
                self.assertEqual(self.finish(),self.op)

    def test_change_before_ack(self):
        original = r._write
        for case in ('guard','nested','zip','owner','notice'):
            with self.subTest(case=case):
                self.setup_archive()
                before = self.db.load_games()
                committed = []
                @contextmanager
                def race(db):
                    with original(db) as conn:yield conn
                    committed.append(True)
                def guard():
                    if committed:
                        if case=='guard':return False
                        if case=='owner':self.db.remember_account('changed')
                        if case=='nested':(self.archived.objects[1][1]/'slot').write_bytes(b'changed')
                        if case=='zip':(self.home/'cache'/self.version).write_bytes(b'changed')
                        if case=='notice':self.archived.objects[-1][1].write_bytes(b'changed')
                    return True
                with patch.object(r,'_write',race),self.assertRaises(close.UncertainClose) as err:
                    self.finish(guard=guard)
                self.assertEqual(err.exception.phase,'retired')
                self.assertEqual(before,self.db.load_games())
                self.check_phase('retired')

    def test_lost_acknowledgement_and_reappearance(self):
        self.setup_archive()
        original = r._write
        @contextmanager
        def lost(db):
            with original(db) as conn:yield conn
            raise sqlite3.OperationalError()
        with patch.object(r,'_write',lost),self.assertRaises(close.UncertainClose) as err:
            self.finish()
        self.assertEqual(err.exception.phase,'retired')
        self.check_phase('retired')
        tmp,stages = r.staging(self.items,self.op)
        for p in [tmp,*stages,self.marker,*self.old]:
            p.touch()
            self.assertTrue(pending.inspect(self.db).blocked('A'))
            p.unlink()
        with self.db._connect() as conn:
            with self.assertRaises(ValueError):r._unused(conn,self.op,'any','any')
            r._unused(conn,'f'*32,*c.keys(self.owner,self.items))
        games = self.db.load_games()
        games['renamed'] = games.pop('A')
        self.assertFalse(pending.inspect(self.db,proposed=games,owner='other').rejected)
        self.db.save_games(games)
        self.db.remember_account('other')
        self.assertEqual(close.outcome(self.db,self.op),'retired')

    def test_null_prior(self):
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
        self.archived = self.run_plan(a.plan(self.db,'A'))
        src,dst,_ = self.archived.objects[0]
        for p in (src,dst):
            p.touch()
            with self.assertRaises(ValueError):self.finish()
            p.unlink()
        self.finish()
        self.check_phase('retired')

    def test_no_hash_or_consent_in_writer(self):
        self.setup_archive()
        original = c.app.hash_file
        def unlocked(*args):
            with self.db._connect() as conn:
                conn.execute('PRAGMA busy_timeout=0')
                conn.execute('BEGIN IMMEDIATE')
            return True
        def probe(p,*args,**kwargs):
            unlocked()
            self.assertNotIn(Path(p),self.files)
            return original(p,*args,**kwargs)
        with patch.object(c.app,'hash_file',probe),patch.object(a,'_move',side_effect=AssertionError):
            self.finish(confirm=unlocked)
        self.check_phase('retired')

    def test_new_operation_same_profile_without_old_archives(self):
        self.setup_archive(False)
        self.finish()
        for _,dst,_ in self.archived.objects:
            dst.rename(self.home/('kept-'+dst.name))
        self.check_phase('retired')
        op = 'f'*32
        notice, stages = r.staging(self.items,op)
        stages[0].mkdir()
        (stages[0]/'slot').write_text('first')
        raw = r.proposal(self.db,'A',op,self.version)
        import json
        notice.write_bytes(c.notice(op,json.loads(raw)))
        r.prepare(self.db,'A',op,self.version,raw,c.physical_path(notice))
        self.assertEqual(close.outcome(self.db,self.op),'retired')
        self.assertIn('prepared',pending.inspect(self.db).reasons['A'])
        with self.assertRaises(ValueError):self.finish()

    def next_operation(self,phase,name='A'):
        import json
        op = 'f'*32
        notice, stages = r.staging(self.items,op)
        stages[0].mkdir()
        (stages[0]/'slot').write_text('first')
        args = (self.db,name,op,self.version)
        if phase=='proposal':
            return lambda:r.proposal(*args)
        raw = r.proposal(*args)
        notice.write_bytes(c.notice(op,json.loads(raw)))
        args += (raw,c.physical_path(notice))
        if phase=='prepare':
            return lambda:r.prepare(*args)
        r.prepare(*args)
        notice.rename(self.marker)
        self.items[0][0].rename(self.old[0])
        stages[0].rename(self.items[0][0])
        return lambda:r.commit(*args)

    def test_retired_stage_blocks_before_content(self):
        for phase in ('proposal','prepare','commit'):
            for folder in (False, True):
                with self.subTest(phase=phase,folder=folder):
                    self.setup_archive(False)
                    self.finish()
                    games = self.db.load_games()
                    name = 'renamed' if folder else 'A'
                    if folder:
                        games[name] = games.pop('A')
                        self.db.save_games(games)
                    action = self.next_operation(phase,name)
                    tmp, stages = r.staging(self.items,self.op)
                    if folder:stages[0].mkdir()
                    else:tmp.touch()
                    self.assertIn('retired-stage',pending.inspect(self.db).reasons[name])
                    before = self.db.path.read_bytes(),self.disk()
                    with patch.object(c,'source',wraps=c.source) as source, patch.object(c,'state',wraps=c.state) as state:
                        with self.assertRaises(ValueError):action()
                        source.assert_not_called()
                        state.assert_not_called()
                    self.assertEqual(before,(self.db.path.read_bytes(),self.disk()))

    def test_retired_stage_at_lock_and_sql_trigger(self):
        original = r._write
        for phase in ('prepare','commit'):
            for trigger in (False,True):
                with self.subTest(phase=phase,trigger=trigger):
                    self.setup_archive(False)
                    self.finish()
                    action = self.next_operation(phase)
                    tmp,_ = r.staging(self.items,self.op)
                    if trigger:
                        event = 'INSERT' if phase=='prepare' else 'UPDATE'
                        with self.db._connect() as conn:
                            conn.execute(f"""CREATE TRIGGER inject AFTER {event} ON recovery_v2
                                BEGIN SELECT reappear(); END""")
                    @contextmanager
                    def race(db):
                        if not trigger:tmp.touch()
                        with original(db) as conn:
                            conn.create_function('reappear',0,tmp.touch)
                            yield conn
                    before = self.db.path.read_bytes()
                    with patch.object(r,'_write',race),self.assertRaises(ValueError):action()
                    self.assertTrue(tmp.is_file())
                    self.assertEqual(before,self.db.path.read_bytes())

    def test_retired_stage_only_blocks_matching_slots(self):
        self.setup_archive(False)
        self.finish()
        r.staging(self.items,self.op)[0].touch()
        self.other.rename(self.home/'held-other')
        args = receipt_fixtures.Retirement.stage_other(self,'e'*32)
        r.prepare(self.db,*args)
        result = pending.inspect(self.db)
        self.assertEqual(result.reasons['B'],{'prepared'})
        self.assertEqual(result.reasons['A'],{'retired-stage'})

    def reordered(self):
        import json
        import shutil
        self.fixture(False)
        alt = self.home/'alt'
        alt.mkdir()
        extra = alt/'extra'
        extra.write_text('slot two')
        g = self.g
        g['locations'] = [dict(path=g['save'],kind='folder',label='z'),
                          dict(path=str(extra),kind='file',label='a')]

        def stage(name,op):
            c.app.backup(g)
            self.db.save_games({name:g,'B':self.db.load_games()['B']})
            items = c.roots(g)
            notice, paths = r.staging(items,op)
            for (src,kind),dst in zip(items,paths):
                (shutil.copytree if kind=='folder' else shutil.copyfile)(src,dst)
            return (self.db,name,op,g['id'])

        def prepare_args(args):
            raw = r.proposal(*args)
            notice = r.staging(c.roots(g),args[2])[0]
            notice.write_bytes(c.notice(args[2],json.loads(raw)))
            return (*args,raw,c.physical_path(notice))

        op = '2'*32
        args = prepare_args(stage('A',op))
        items = c.roots(g)
        temp,old = r.staging(items,op)
        self.assertEqual(old[0].parent,alt)
        self.assertEqual(old[1].parent,self.home)
        r.prepare(*args)
        self.publish_stages(items,op)
        r.commit(*args)
        t.install_schema(self.db)
        self.plan = t.plan(self.db,'A')
        self.begin()
        self.archived = self.run_plan(a.plan(self.db,'A'))
        self.finish()
        g.update(self.db.load_games()['A'])
        first,second = g['locations']
        first['label'],second['label'] = 'a','z'
        self.assertEqual(c.roots(g),items[::-1])
        self.assertFalse(pending.inspect(self.db,proposed={'renamed':g,'B':self.db.load_games()['B']}).rejected)
        new = stage('renamed','f'*32)
        return old, new, prepare_args

    def publish_stages(self,items,op):
        marker,previous = c.paths(items)
        notice,stages = r.staging(items,op)
        notice.rename(marker)
        for (active,_),stage,prior in zip(items,stages,previous):
            active.rename(prior)
            stage.rename(active)

    def test_original_indices_survive_label_and_profile_rename(self):
        old,new,prepare_args = self.reordered()
        args = prepare_args(new)
        for phase in ('proposal','prepare','commit'):
            if phase=='commit':
                r.prepare(*args)
                self.publish_stages(c.roots(self.g),new[2])
            for path in old:
                with self.subTest(phase=phase,path=path):
                    path.mkdir()
                    try:
                        before = self.db.path.read_bytes(),self.disk()
                        result = pending.inspect(self.db)
                        self.assertIn('retired-stage',result.reasons['renamed'])
                        self.assertFalse(result.blocked('B'))
                        with patch.object(c,'state',side_effect=AssertionError), self.assertRaises(ValueError):
                            getattr(r,phase)(*(new if phase=='proposal' else args))
                        self.assertEqual(before,(self.db.path.read_bytes(),self.disk()))
                    finally:
                        path.rmdir()
        r.commit(*args)
        self.assertEqual(c.classify(self.db,'renamed'),c.COMMITTED)

    def test_original_indices_at_write_and_independent_b(self):
        old,new,prepare_args = self.reordered()
        args = prepare_args(new)
        original = r._write
        @contextmanager
        def race(db):
            old[0].touch()
            with original(db) as conn:yield conn
        before = self.db.path.read_bytes()
        with patch.object(r,'_write',race),self.assertRaises(ValueError):r.prepare(*args)
        self.assertEqual(before,self.db.path.read_bytes())
        r.prepare(self.db,*receipt_fixtures.Retirement.stage_other(self,'e'*32))
        self.assertEqual(pending.inspect(self.db).reasons['B'],{'prepared'})

    def test_unmatched_retired_key_veto_scoped_to_slots(self):
        import json
        old,new,_ = self.reordered()
        with self.db._connect() as conn:
            values = list(conn.execute('SELECT * FROM retirement_v2').fetchone()[:-1])
            evidence = json.loads(values[-1])
            objects = evidence['objects']
            # Keep the canonical notice key in the set to preserve structural validity.
            other = next(obj for obj in objects[:-1] if obj[0][-64:]!=objects[-1][0][-64:])
            other[:2] = [part[:-64]+'b'*64 for part in other[:2]]
            values[-1] = c.encode(evidence)
            conn.execute('UPDATE retirement_v2 SET evidence=?,seal=?',(values[-1],c.digest(values)))
        result = pending.inspect(self.db)
        self.assertIn('retired-layout',result.reasons['renamed'])
        self.assertFalse(result.blocked('B'))
        with patch.object(c,'source',side_effect=AssertionError),self.assertRaises(ValueError):
            r.proposal(*new)
        r.prepare(self.db,*receipt_fixtures.Retirement.stage_other(self,'e'*32))
