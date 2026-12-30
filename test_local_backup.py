"""Offline profile fixtures only."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_recovery_protocol import Classifier as _Fixture
from recovery_protocol import local_backup as b
from perfil_db import ProfileDB

_fixture = _Fixture.fixture
del _Fixture


class LocalBackup(unittest.TestCase):
    fixture = _fixture

    def setup_store(self,multi=False):
        self.fixture(multi)
        self.cache = Path(self.g['cloud'])
        self.before = {p:p.read_bytes() for p in self.cache.iterdir()}
        self.old = self.g['id']

    def run_backup(self,name='A',expected=None,guard=lambda:True):
        return b.backup(self.db,name,expected=expected or self.db.restore_context(name),guard=guard)

    def restart(self):
        self.db = ProfileDB(self.db.path,self.home/'absent')

    def pending(self):
        with self.db._connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key GLOB ?",
                               (b.PREFIX+b.c.digest([self.db.device,'A'])+'/*',)).fetchone()
            return row and row[0]

    def preserved(self):
        self.assertEqual(self.before,{p:p.read_bytes() for p in self.before})

    def failed(self):
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER fail BEFORE UPDATE ON games BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.run_backup()
        with self.db._connect() as conn:conn.execute('DROP TRIGGER fail')
        self.assertEqual(self.old,self.db.load_games()['A']['id'])
        self.assertTrue(self.pending())
        self.preserved()
        new, = set(self.cache.glob('PG-*.zip'))-self.before.keys()
        return new

    def observed(self,expected=None,observed=True):
        return b.backup(self.db,'A',expected=expected or self.db.restore_context('A'),
                        guard=lambda:True,observed=observed)

    def test_exact_manual_flag(self):
        self.setup_store()
        peer=ProfileDB(self.db.path,self.home/'absent')
        games=peer.load_games()
        games['A']['pending_backup']=False
        peer.save_games(games)
        expected=self.db.restore_context('A')
        games['A']['pending_backup']=0
        peer.save_games(games)
        with self.assertRaises(ValueError):self.run_backup(expected=expected)
        with self.assertRaises(ValueError):self.run_backup()
        self.assertIsNone(self.pending())
        self.assertEqual(set(self.cache.iterdir()),set(self.before))
        malformed=peer.restore_context('A')
        games['A']['pending_backup']=False
        games['B']['device']='peer'
        peer.save_games(games)
        with self.assertRaises(ValueError):self.run_backup(expected=malformed)
        version,status=self.run_backup(expected=expected)
        self.assertEqual(status,'created')
        self.assertEqual(self.run_backup(),(version,'unchanged'))
        self.assertEqual(peer.load_games()['B'],games['B'])
        self.assertIs(peer.load_games()['A']['pending_backup'],False)

    def test_exact_manual_cas(self):
        self.setup_store()
        games=self.db.load_games()
        games['A']['pending_backup']=False
        self.db.save_games(games)
        read=self.db._restore_context
        cas=b._cas
        calls=[]
        def race(conn,name):
            calls.append(conn.in_transaction)
            if len(calls)==2:  # post-INSERT check, before commit
                row=dict(games[name],pending_backup=0)
                conn.execute('UPDATE games SET profile=? WHERE name=? AND device_id=?',
                             (b.c.encode(row),name,self.db.device))
            return read(conn,name)
        def intercept(*args,**kwargs):
            with patch.object(self.db,'_restore_context',race):
                return cas(*args,**kwargs)
        with patch.object(b,'_cas',intercept),self.assertRaises(ValueError):
            self.run_backup()
        self.assertEqual(calls,[True,True])
        self.assertEqual(b.c.encode(self.db.load_games()),b.c.encode(games))
        self.assertIsNone(self.pending())
        self.assertEqual(self.before,{p:p.read_bytes() for p in self.cache.iterdir()})

    def test_observed_requires_exact_pending(self):
        self.setup_store()
        games=self.db.load_games()
        for flag in (False,1,True):
            games['A']['pending_backup']=flag
            self.db.save_games(games)
            if flag is not True:
                with self.assertRaises(ValueError):self.observed()
        snapshot,owner=self.db.restore_context('A')
        with self.assertRaises(ValueError):self.run_backup()
        with self.assertRaises(ValueError):self.observed(observed=1)
        with self.assertRaises(ValueError):self.observed((snapshot,None))
        for change in (dict(device='stale'),dict(pending_backup=1)):
            with self.assertRaises(ValueError):self.observed((dict(snapshot,A=dict(snapshot['A'],**change)),owner))
        self.assertIsNone(self.pending())
        self.assertEqual(set(self.cache.iterdir()),set(self.before))
        version,status=self.observed()
        self.assertEqual(status,'created')
        self.assertEqual(self.db.load_games()['A']['base'],b.c.app.info(self.cache/version)['files'])
        self.assertEqual(self.observed(),(version,'unchanged'))
        self.assertIs(self.db.load_games()['A']['pending_backup'],True)

    def test_observed_prepared_retry(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        games['B'].update(save=str(self.home/'changed'),game_key='b'*64,mode='manual')
        for k in ('save','cloud'):Path(games['B'][k]).mkdir()
        (self.home/'changed'/'slot').write_text('B')
        self.db.save_games(games)
        expected=self.db.restore_context('A')
        with patch.object(b.archive,'_move',side_effect=OSError),self.assertRaises(OSError):
            self.observed()
        self.restart()
        self.files[1].write_text('level3')
        self.assertEqual(self.run_backup('B')[1],'created')
        self.assertEqual(self.db.load_games()['A'],expected[0]['A'])
        with self.assertRaises(ValueError):self.run_backup()
        version,status=self.observed(expected)
        self.assertEqual(status,'reconciled')
        game=self.db.load_games()['A']
        self.assertIs(game['pending_backup'],True)
        self.assertEqual(game['base'],b.c.app.info(self.cache/version)['files'])
        self.assertNotEqual(game['base'],b.c.app.local_files(game))
        self.assertEqual(self.files[1].read_text(),'level3')
        self.assertIsNone(self.pending())

    def complete(self,expected=None,guard=lambda:True):
        return b.complete_observation(self.db,'A',expected=expected or self.db.restore_context('A'),guard=guard)

    def test_completion_receipt(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        version,_=self.observed()
        expected=self.db.restore_context('A')
        rows,owner=expected
        binding=b._binding(self.db,owner,rows['A'])
        def finish(guard=lambda:True):
            return b.complete_observation(self.db,'A',expected=expected,guard=guard,receipt=True)
        with self.assertRaises(ValueError):finish(iter([True,True,False]).__next__)
        self.assertEqual(self.db.restore_context('A'),expected)
        cas=b._cas
        def race(*args,**kwargs):
            result=cas(*args,**kwargs)
            peer=ProfileDB(self.db.path,self.home/'absent')
            current=peer.load_games()
            self.assertEqual(current,dict(rows,A=dict(rows['A'],pending_backup=False)))
            current['A'].update(device='peer',pending_backup=True)
            current['B']['device']='peer'
            peer.save_games(current)
            peer.remember_account('different')
            return result
        with patch.object(b,'_cas',race):receipt=finish()
        self.assertEqual((receipt.version,receipt.outcome),(version,'completed'))
        self.assertEqual(receipt.row_json,b.c.encode(dict(rows['A'],pending_backup=False)))
        self.assertEqual(b.c.encode(receipt.owner),b.c.encode(owner))
        self.assertEqual(receipt.original_binding,binding)
        self.assertNotEqual(self.db.restore_context('A')[1],owner)
        self.assertIs(self.db.load_games()['A']['pending_backup'],True)
        with self.assertRaises(AttributeError):receipt.row_json='other'

    def test_completion_lost_ack(self):
        self.setup_store()
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        self.observed()
        cas=b._cas
        def lost(*args,**kwargs):
            cas(*args,**kwargs)
            raise sqlite3.OperationalError('lost ack')
        with patch.object(b,'_cas',lost),self.assertRaises(sqlite3.OperationalError):
            b.complete_observation(self.db,'A',expected=self.db.restore_context('A'),
                                   guard=lambda:True,receipt=True)
        self.assertIs(self.db.load_games()['A']['pending_backup'],False)

    def test_complete_observation(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        stale=self.db.restore_context('A')
        version,_=self.observed()
        expected=self.db.restore_context('A')
        games=self.db.load_games()
        games['B']['device']='peer'
        self.db.save_games(games)
        copies={p:p.read_bytes() for p in self.cache.iterdir()}
        with self.assertRaises(ValueError):self.complete(stale)
        with self.assertRaises(ValueError):self.complete((expected[0],None))
        with self.assertRaises(ValueError):self.complete(guard=lambda:1)
        with self.assertRaises(ValueError):self.complete(guard=iter([True,False]).__next__)
        self.assertEqual(self.db.load_games(),games)
        self.assertEqual(self.complete(expected),version)
        games['A']['pending_backup']=False
        self.assertEqual(self.db.load_games(),games)
        self.assertEqual(copies,{p:p.read_bytes() for p in self.cache.iterdir()})
        with self.assertRaises(ValueError):self.complete()

    def test_complete_rejects_intent_and_later_progress(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        with patch.object(b.archive,'_move',side_effect=OSError),self.assertRaises(OSError):
            self.observed()
        raw=self.pending()
        with self.assertRaises(ValueError):self.complete()
        self.assertEqual(self.pending(),raw)
        self.files[1].write_text('later')
        self.assertEqual(self.observed()[1],'reconciled')
        with self.assertRaises(ValueError):self.complete()
        self.assertIs(self.db.load_games()['A']['pending_backup'],True)
        version,_=self.observed()
        self.assertEqual(self.complete(),version)

    def test_complete_reopen_during_cas(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        version,_=self.observed()
        expected=self.db.restore_context('A')
        def contents():
            return {p:p.read_bytes() for p in [*self.files,*self.cache.iterdir()]}
        before=contents()
        cas,sources=b._cas,b._sources
        for cut in (0,1,2):  # CAS entry, inventory before UPDATE, inventory after UPDATE
            with self.subTest(cut=cut):
                closed=True
                calls=0
                def inventory(*args):
                    nonlocal calls,closed
                    calls+=1
                    if calls==cut:closed=False
                    return sources(*args)
                def race(*args,**kwargs):
                    nonlocal closed
                    if cut==0:closed=False
                    with patch.object(b,'_sources',inventory):
                        return cas(*args,**kwargs)
                with patch.object(b,'_cas',race),self.assertRaises(ValueError):
                    self.complete(expected,guard=lambda:closed)
                self.assertEqual(calls,cut)
                self.assertEqual(self.db.restore_context('A'),expected)
                self.assertIs(self.db.load_games()['A']['pending_backup'],True)
                self.assertEqual(contents(),before)
        self.assertEqual(self.complete(expected),version)
        self.assertIs(self.db.load_games()['A']['pending_backup'],False)
        self.assertEqual(contents(),before)

    def test_complete_late_inventory(self):
        self.setup_store()
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        self.observed()
        before=self.db.load_games()
        cas=b._cas
        def race(*args,**kwargs):
            (self.files[0].parent/'late').write_text('new')
            return cas(*args,**kwargs)
        with patch.object(b,'_cas',race),self.assertRaises(ValueError):self.complete()
        self.assertEqual(self.db.load_games(),before)

    def test_receipt_created_and_unchanged(self):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        expected=self.db.restore_context('A')
        cas=b._cas
        committed=[]
        def race(*args,**kwargs):
            cas(*args,**kwargs)
            if args[4] is None:
                peer=ProfileDB(self.db.path,self.home/'absent')
                rows=peer.load_games()
                committed.append(b.c.encode(rows['A']))
                for name in ('A','B'):rows[name]['device']='peer'
                peer.save_games(rows)
        with patch.object(b,'_cas',race):
            receipt=b.backup(self.db,'A',expected=expected,guard=lambda:True,observed=True,receipt=True)
        self.assertEqual(receipt.outcome,'created')
        self.assertEqual(committed,[receipt.row_json])
        self.assertEqual(b.c.encode(receipt.owner),b.c.encode(expected[1]))
        self.assertEqual(receipt.original_binding,b._binding(self.db,expected[1],expected[0]['A']))
        with self.assertRaises(AttributeError):receipt.version='other'
        current=self.db.restore_context('A')
        self.assertNotEqual(receipt.row_json,b.c.encode(current[0]['A']))
        self.assertEqual(current[0]['B']['device'],'peer')
        self.assertIs(current[0]['A']['pending_backup'],True)
        same=b.backup(self.db,'A',expected=current,guard=lambda:True,observed=True,receipt=True)
        self.assertEqual(same.row_json,b.c.encode(current[0]['A']))
        self.assertEqual((same.version,same.outcome),(receipt.version,'unchanged'))
        self.assertEqual(self.observed(),(same.version,'unchanged'))

    def test_receipt_reconciled_and_uncertain(self):
        self.setup_store()
        expected=self.db.restore_context('A')
        with patch.object(b.archive,'_move',side_effect=OSError),self.assertRaises(OSError):
            b.backup(self.db,'A',expected=expected,guard=lambda:True,receipt=True)
        self.files[0].write_text('later')
        self.restart()
        receipt=b.backup(self.db,'A',expected=expected,guard=lambda:True,receipt=True)
        row=self.db.load_games()['A']
        self.assertEqual(receipt.outcome,'reconciled')
        self.assertEqual(receipt.row_json,b.c.encode(row))
        self.assertEqual(row['base'],b.c.app.info(self.cache/receipt.version)['files'])
        self.assertNotEqual(row['base'],b.c.app.local_files(row))
        cas=b._cas
        def lost_ack(*args,**kwargs):
            cas(*args,**kwargs)
            if args[4] is None:raise sqlite3.OperationalError('lost ack')
        with patch.object(b,'_cas',lost_ack),self.assertRaises(sqlite3.OperationalError):
            b.backup(self.db,'A',expected=self.db.restore_context('A'),guard=lambda:True,receipt=True)

    def test_sql_failure_and_progress(self):
        for advanced in (False,True):
            self.setup_store(True)
            second = self.failed()
            saved = second.read_bytes()
            self.restart()
            if advanced:self.files[1].write_text('level3')
            self.assertEqual(self.run_backup(),(second.name,'reconciled'))
            g = self.db.load_games()['A']
            self.assertEqual(g['base'],b.c.app.info(second)['files'])
            self.assertEqual(b.c.app.info(second)['parent'],self.old)
            self.assertIsNone(self.pending())
            self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),3)
            third,status = self.run_backup()
            if advanced:
                self.assertEqual(self.files[1].read_text(),'level3')
                self.assertEqual(b.c.app.info(self.cache/third)['parent'],second.name)
            else:self.assertEqual(status,'unchanged')
            self.assertEqual(self.run_backup(),(third,'unchanged'))
            self.assertEqual(b.c.app.graph(self.db.load_games()['A'])[0],[third])
            self.assertEqual(second.read_bytes(),saved)
            self.preserved()

    def test_manual_head_and_normal_branch(self):
        for manual in (True,False):
            self.setup_store()
            games = self.db.load_games()
            games['A'] = dict(self.after)
            if manual:games['A']['category']='documents'
            self.db.save_games(games)
            if manual:
                version,_ = self.run_backup()
                self.assertEqual(b.c.app.info(self.cache/version)['parent'],self.old)
                self.assertNotIn('manual_restore',self.db.load_games()['A'])
            else:
                with self.assertRaises(ValueError):self.run_backup()
                self.assertFalse(self.pending())

    def test_b_independent_and_stale_collection(self):
        self.setup_store()
        old = self.db.restore_context('A')
        games = self.db.load_games()
        games['B'].update(save=str(self.home/'changed'),game_key='b'*64,mode='manual')
        for k in ('save','cloud'):Path(games['B'][k]).mkdir()
        (self.home/'changed'/'slot').write_text('B')
        self.db.save_games(games)
        self.run_backup(expected=old)
        self.assertEqual(self.db.load_games()['B'],games['B'])
        self.old = self.db.load_games()['A']['id']
        self.files[0].write_text('another')
        self.before = {p:p.read_bytes() for p in self.cache.iterdir()}
        self.failed()
        evidence = self.pending()
        self.assertEqual(self.run_backup('B')[1],'created')
        self.assertEqual(self.pending(),evidence)
        self.assertEqual(self.run_backup()[1],'reconciled')

    def test_bad_evidence(self):
        for case in ('owner','missing','changed','replaced','history','route','marker','child'):
            self.setup_store()
            new = self.failed()
            if case=='owner':self.db.remember_account('changed')
            if case=='missing':new.rename(self.home/'aside')
            if case=='changed':new.write_bytes(b'wrong')
            if case=='replaced':
                temp = self.home/'other'
                temp.write_bytes(new.read_bytes())
                temp.replace(new)
            if case=='history':(self.cache/self.old).write_bytes(b'other')
            if case=='route':
                games = self.db.load_games()
                self.files[0].parent.rename(self.home/'moved')
                games['A']['save'] = str(self.home/'moved')
                self.db.save_games(games)
            if case=='marker':self.marker.write_text('pending')
            if case=='child':(self.cache/'PG-20260101-010101-0123456789.zip').write_bytes(new.read_bytes())
            evidence = self.pending()
            with self.assertRaises((ValueError,OSError,b.zipfile.BadZipFile)):self.run_backup()
            self.assertEqual(self.pending(),evidence)
            self.assertEqual(self.db.load_games()['A']['id'],self.old)

    def test_collision_and_guard(self):
        self.setup_store()
        with self.assertRaises(ValueError):self.run_backup(guard=lambda:1)
        self.assertFalse(self.pending())
        move = b.archive._move
        def collision(src,dst):
            dst.write_bytes(b'foreign')
            move(src,dst)
        with patch.object(b.archive,'_move',collision),self.assertRaises(FileExistsError):
            self.run_backup()
        with self.assertRaises(ValueError):self.run_backup()
        self.assertTrue(self.pending())
        self.preserved()

    def crash_backup(self,cut):
        script = """
import os,sys
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import local_backup as b
db = ProfileDB(Path(sys.argv[1]),Path(sys.argv[1]).parent/'absent')
cut = sys.argv[2]
cas,move,write = b._cas,b.archive._move,b._write
def stop(at):
    if cut==at:os._exit(79)
def intercept(*args,**kwargs):
    phase = 'commit' if args[4] is None else 'prepare' if args[3] else 'reserve'
    stop('before-'+phase)
    cas(*args,**kwargs)
    stop(phase)
def publish(*args):
    move(*args)
    stop('published')
def build(*args):
    write(*args)
    stop('built')
b._cas,b.archive._move,b._write = intercept,publish,build
b.backup(db,'A',expected=db.restore_context('A'),guard=lambda:True)
"""
        result = subprocess.run([sys.executable,'-B','-c',script,self.db.path,cut],timeout=15)
        self.assertEqual(result.returncode,79)

    def test_cuts(self):
        for cut in ('before-reserve','reserve','built','before-prepare','prepare','published','before-commit','commit'):
            with self.subTest(cut=cut):
                self.setup_store()
                self.crash_backup(cut)
                self.restart()
                self.preserved()
                self.assertEqual(self.files[0].read_text(),'unsaved')
                if cut in ('reserve','built','before-prepare'):
                    self.assertTrue(self.pending())
                    with self.assertRaises(ValueError):self.run_backup()
                    self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),2)
                else:
                    expected = {'before-reserve':'created','commit':'unchanged'}.get(cut,'reconciled')
                    self.assertEqual(self.run_backup()[1],expected)
                    self.assertEqual(self.run_backup()[1],'unchanged')
                    self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),3)
                    self.assertFalse(self.pending())

    def test_no_v2_schema_first_save_and_upload(self):
        self.setup_store()
        with self.db._connect() as conn:conn.execute('DROP TABLE recovery_v2')
        games = self.db.load_games()
        g = games['B']
        g.update(mode='manual',game_key='b'*64,account='owner')
        for key in ('cloud','save'):Path(g[key]).mkdir()
        (Path(g['save'])/'slot').write_text('first')
        self.db.save_games(games)
        version,status = self.run_backup('B')
        self.assertEqual(status,'created')
        self.assertIsNone(b.c.app.info(Path(g['cloud'])/version)['parent'])
        self.assertTrue(self.db.load_games()['B']['pending_upload'])
        self.assertEqual(self.db.load_games()['A'],games['A'])

    def test_lock_and_dual_entry(self):
        self.setup_store()
        expected = self.db.restore_context('A')
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with self.assertRaises(sqlite3.OperationalError):self.run_backup(expected=expected)
            conn.rollback()
        self.assertIsNone(self.pending())
        with b.coordination.exclusive(self.db,b.c.digest(b.PREFIX+b.c.digest([self.db.device,'A']))[:32]):
            with self.assertRaises(OSError):self.run_backup()
        self.assertEqual(self.run_backup()[1],'created')
        with self.assertRaises(ValueError):self.run_backup(expected=expected)

    def test_owner_changes_at_final_cas(self):
        self.setup_store()
        original = b._cas
        def race(*args,**kwargs):
            if args[4] is None:self.db.remember_account('different')
            original(*args,**kwargs)
        with patch.object(b,'_cas',race),self.assertRaises(ValueError):self.run_backup()
        self.assertTrue(self.pending())
        self.assertEqual(self.db.load_games()['A']['id'],self.old)
        self.db.remember_account('owner')
        self.assertEqual(self.run_backup()[1],'reconciled')
        self.preserved()

    def test_marker_and_automation_veto(self):
        self.setup_store()
        self.marker.write_text('pending')
        with self.assertRaises(ValueError):self.run_backup()
        self.assertIsNone(self.pending())
        self.preserved()
        import test_recovery_lineage as f
        f.Lineage.setup_history(self)
        with self.assertRaises(ValueError):self.run_backup()
        self.assertIsNone(self.pending())

    def test_rollback_side_effect_on_b(self):
        self.setup_store()
        before = self.db.load_games()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER steal AFTER UPDATE ON games WHEN NEW.name='A' "
                         "BEGIN DELETE FROM games WHERE name='B'; END")
        with self.assertRaises(ValueError):self.run_backup()
        self.assertEqual(self.db.load_games(),before)
        self.assertTrue(self.pending())
        with self.db._connect() as conn:conn.execute('DROP TRIGGER steal')
        self.assertEqual(self.run_backup()[1],'reconciled')
        self.assertEqual(self.db.load_games()['B'],before['B'])

    def test_reserved_incomplete_and_tamper(self):
        self.setup_store()
        with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
            self.run_backup()
        with self.assertRaises(b.ReviewRequired):self.run_backup()
        self.preserved()
        self.setup_store()
        self.failed()
        with self.db._connect() as conn:
            conn.execute("UPDATE meta SET value=substr(value,1,10) WHERE key GLOB 'local-backup/v1/*'")
        with self.assertRaises(ValueError):self.run_backup()
        self.assertEqual(self.db.load_games()['A']['id'],self.old)
        self.preserved()

    def test_orphan_intersections(self):
        for kind in ('save','cloud'):
            for relation in ('child','parent','moved','disjoint','malformed'):
                with self.subTest(kind=kind,relation=relation):
                    self.setup_store()
                    games = self.db.load_games()
                    parent = self.home/'container'
                    parent.mkdir()
                    root = Path(games['A'][kind]).rename(parent/'root')
                    games['A'][kind] = str(root)
                    self.db.save_games(games)
                    with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
                        self.run_backup()
                    games.pop('A')
                    g = games['B']
                    g.update(game_key='b'*64,mode='manual')
                    if relation=='moved':g['save'] = str(root.rename(self.home/'renamed'))
                    if relation=='parent':g['save'] = str(parent)
                    if relation=='child':g['save'] = str(root/'sub')
                    for key in ('save','cloud'):Path(g[key]).mkdir(exist_ok=True)
                    (Path(g['save'])/'new').write_text('B')
                    self.db.save_games(games)
                    if relation=='malformed':
                        with self.db._connect() as conn:
                            conn.execute("UPDATE meta SET value='{}' WHERE key GLOB 'local-backup/v1/*'")
                    if relation=='disjoint':
                        self.assertEqual(self.run_backup('B')[1],'created')
                    else:
                        with self.assertRaises(ValueError):self.run_backup('B')
                        self.assertFalse(list(Path(g['cloud']).iterdir()))
                    self.assertTrue(self.pending())

    def test_late_marker(self):
        self.setup_store()
        original = b._cas
        def inject(*args,**kwargs):
            if args[4] is None:b.c.app.restore_marker(self.files[0].parent).write_text('pending')
            original(*args,**kwargs)
        with patch.object(b,'_cas',inject),self.assertRaises(ValueError):self.run_backup()
        self.assertTrue(self.pending())
        self.assertEqual(self.db.load_games()['A']['id'],self.old)
        self.preserved()

    def test_missing_required_file(self):
        self.setup_store(True)
        self.files[1].rename(self.home/'aside')
        with self.assertRaises(ValueError):self.run_backup()
        self.assertIsNone(self.pending())
        self.preserved()

    def test_invalid_parents(self):
        import json,zipfile
        for parents in ('duplicate','contradiction'):
            self.setup_store()
            head = self.cache/self.old
            with zipfile.ZipFile(head) as z:
                data = {k:z.read(k) for k in z.namelist()}
            idx = json.loads(data['index.json'])
            idx['parents'] = [self.version]*2 if parents=='duplicate' else []
            data['index.json'] = json.dumps(idx).encode()
            with zipfile.ZipFile(head,'w') as z:
                for k,v in data.items():z.writestr(k,v)
            with self.assertRaises(ValueError):self.run_backup()
            self.assertIsNone(self.pending())

    def test_same_name_or_renamed_subset(self):
        for name in ('A','renamed'):
            self.setup_store(True)
            with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
                self.run_backup()
            games = self.db.load_games()
            games.pop('A')
            folder = self.home/'fresh-cache'
            folder.mkdir()
            games[name] = dict(save=self.g['save'],cloud=str(folder),mode='manual',game_key='c'*64)
            self.db.save_games(games)
            with patch.object(b.c.app,'local_files',side_effect=AssertionError), self.assertRaises(ValueError):
                self.run_backup(name)
            self.assertFalse(list(folder.iterdir()))

    def test_disappearance_during_preparation(self):
        self.setup_store(True)
        write = b._write
        def interrupt(*args):
            write(*args)
            self.files[1].rename(self.home/'away')
        with patch.object(b,'_write',interrupt),self.assertRaises(ValueError):
            self.run_backup()
        self.assertTrue(self.pending())
        self.assertEqual(self.db.load_games()['A']['id'],self.old)
        self.preserved()

    def test_disappearance_after_publication(self):
        self.setup_store(True)
        candidate = self.failed()
        self.files[1].rename(self.home/'away')
        self.assertEqual(self.run_backup(),(candidate.name,'reconciled'))
        self.assertEqual(self.db.load_games()['A']['base'],b.c.app.info(candidate)['files'])
        with self.assertRaises(ValueError):self.run_backup()
        self.assertFalse(self.pending())

    def test_marker_before_publish(self):
        self.setup_store()
        original = b._cas
        def inject(*args,**kwargs):
            original(*args,**kwargs)
            if args[3] is not None:
                self.marker.write_text('pending')
        with patch.object(b,'_cas',inject),patch.object(b.archive,'_move',side_effect=AssertionError),self.assertRaises(ValueError):
            self.run_backup()
        self.assertTrue(self.pending())
        self.assertEqual(set(self.cache.glob('PG-*.zip')),set(self.before))
        self.preserved()

    def test_b_cache_or_mirror_claim(self):
        for field in ('cloud','mirror'):
            self.setup_store()
            with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
                self.run_backup()
            games = self.db.load_games()
            games.pop('A')
            g = games['B']
            g.update(game_key='b'*64,mode='manual')
            g[field] = str(self.cache/'inside')
            for key in {'save','cloud',field}:Path(g[key]).mkdir()
            (Path(g['save'])/'slot').write_text('B')
            self.db.save_games(games)
            with patch.object(b,'_history',side_effect=AssertionError),self.assertRaises(ValueError):
                self.run_backup('B')

    def prepared_cut(self,mode,*,crash=False):
        self.setup_store(mode=='multi')
        if mode=='file':
            root = self.home/'direct'
            root.mkdir()
            leaf = root/'save.dat'
            leaf.write_text('initial')
            self.files = [leaf]
            self.cache = self.home/'direct-cache'
            self.cache.mkdir()
            games = self.db.load_games()
            self.g = games['A'] = dict(save=str(leaf),cloud=str(self.cache),
                locations=[dict(path=str(leaf),kind='file')],game_key='a'*64,mode='manual')
            b.c.app.backup(self.g)
            self.old = self.g['id']
            self.before = {p:p.read_bytes() for p in self.cache.iterdir()}
            self.db.save_games(games)
            leaf.write_text('unsaved')
        if crash:
            self.crash_backup('prepare')
        else:
            with patch.object(b.archive,'_move',side_effect=PermissionError),self.assertRaises(PermissionError):
                self.run_backup()
        self.restart()
        tmp, = self.cache.glob('*.partial')
        return tmp

    def test_durable_snapshot_survives_game_progress(self):
        for mode in ('multi','file','folder'):
            for missing in (False,True):
                with self.subTest(mode=mode,missing=missing):
                    tmp = self.prepared_cut(mode,crash=True)
                    saved = tmp.read_bytes()
                    leaf = self.files[-1]
                    if missing:
                        leaf.rename(self.home/'away')
                    else:
                        new = self.home/'replacement'
                        new.write_text('advanced')
                        new.replace(leaf)
                    with patch.object(b.c.app,'local_files',side_effect=AssertionError), \
                         patch.object(b.c.app,'source_files',side_effect=AssertionError):
                        version,status = self.run_backup()
                    self.assertEqual(status,'reconciled')
                    self.assertFalse(self.pending())
                    self.assertFalse(tmp.exists())
                    self.assertEqual((self.cache/version).read_bytes(),saved)
                    self.assertEqual(self.db.load_games()['A']['base'],b.c.app.info(self.cache/version)['files'])
                    self.assertEqual(b.c.app.info(self.cache/version)['parent'],self.old)
                    if missing:
                        self.assertFalse(leaf.exists())
                        with self.assertRaises(ValueError):self.run_backup()
                        self.assertFalse(self.pending())
                        leaf.write_text('advanced')
                    self.assertEqual(leaf.read_text(),'advanced')
                    child,_ = self.run_backup()
                    self.assertEqual(b.c.app.info(self.cache/child)['parent'],version)
                    self.assertEqual(self.run_backup(),(child,'unchanged'))
                    self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),len(self.before)+2)
                    self.preserved()

    def test_durable_snapshot_rejects_unsafe_progress(self):
        for case in ('hardlink','parent','directory','symlink','marker','tamper','collision'):
            with self.subTest(case=case):
                tmp = self.prepared_cut('file')
                leaf, = self.files
                original = leaf.rename(self.home/'away')
                if case=='parent':
                    leaf.parent.rename(self.home/'moved')
                    leaf.parent.mkdir()
                elif case=='hardlink':leaf.hardlink_to(original)
                elif case=='directory':leaf.mkdir()
                elif case=='symlink':leaf.symlink_to(original)
                elif case=='marker':b.c.app.restore_marker(leaf).write_text('pending')
                elif case=='tamper':tmp.write_bytes(b'bad')
                else:
                    import json
                    intent,_ = json.loads(self.pending())
                    stamp = b.datetime.fromisoformat(intent['created']).strftime('%Y%m%d-%H%M%S')
                    target = self.cache/f"PG-{stamp}-{intent['operation'][:10]}.zip"
                    target.write_bytes(b'foreign')
                evidence = self.pending()
                with self.assertRaises((ValueError,OSError,b.zipfile.BadZipFile)):self.run_backup()
                self.assertEqual(evidence,self.pending())
                self.assertTrue(tmp.exists())
                self.assertEqual(original.read_text(),'unsaved')
                self.assertEqual(self.db.load_games()['A']['id'],self.old)
                if case=='collision':self.assertEqual(target.read_bytes(),b'foreign')
                self.preserved()

    def test_transition_guard(self):
        for phase,sql,denied in [('reserve',None,False),('reserve','INSERT INTO meta',1),
                                 ('prepare','UPDATE meta',False),('final',None,False),
                                 ('final','UPDATE games',1),('final','DELETE FROM meta',OSError)]:
            with self.subTest(phase=phase,sql=sql):
                self.setup_store()
                expected = self.db.restore_context('A')
                original,read = b._cas,self.db._restore_context
                invalid = []
                def guard():
                    if not invalid:return True
                    if denied is OSError:raise OSError('probe failed')
                    return denied
                def trace(statement):
                    if statement.startswith(sql):invalid.append(statement)
                def hook(conn,name):
                    if conn.in_transaction:conn.set_trace_callback(trace)
                    return read(conn,name)
                def race(*args,**kwargs):
                    current = 'final' if args[4] is None else 'prepare' if args[3] else 'reserve'
                    if current!=phase:return original(*args,**kwargs)
                    if sql is None:
                        invalid.append(current)
                        return original(*args,**kwargs)
                    with patch.object(self.db,'_restore_context',hook):
                        return original(*args,**kwargs)
                def run():
                    with patch.object(b,'_cas',race),self.assertRaises(OSError if denied is OSError else ValueError):
                        b.backup(self.db,'A',expected=expected,guard=guard,receipt=True)
                    self.assertTrue(invalid)
                    self.assertEqual(expected,self.db.restore_context('A'))
                    self.preserved()
                run()
                if phase=='reserve':
                    self.assertIsNone(self.pending())
                    self.assertEqual(set(self.cache.iterdir()),set(self.before))
                elif phase=='prepare':
                    self.assertIn('"phase":"reserved"',self.pending())
                else:
                    raw = self.pending()
                    self.assertIn('"phase":"prepared"',raw)
                    target, = set(self.cache.iterdir())-set(self.before)
                    payload = target.read_bytes()
                    invalid.clear()
                    run()  # same CAS on reconciliation
                    self.assertEqual(self.pending(),raw)
                    self.assertEqual(self.run_backup(),(target.name,'reconciled'))
                    self.assertEqual(target.read_bytes(),payload)
