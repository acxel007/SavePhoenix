"""Empty-intent cancellation with disposable SQLite and real process exits."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_recovery_protocol as fixtures
from recovery_protocol import abandon as a, classifier as c, closure, pending
from recovery_protocol import registry as r, retirement, staging as s


CUT = """
import os,sys
from contextlib import contextmanager
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import abandon as a, registry as r
db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
mode = sys.argv[3]
write = r._write
@contextmanager
def cut(db):
    with write(db) as conn:
        yield conn
        assert conn.total_changes==2
        if mode=='before':os._exit(71)
    if mode=='after':os._exit(72)
r._write = cut
try:
    a.cancel(db,a.review(db,'A'),guard=lambda:True,confirm=lambda _:True)
except OSError:
    if mode=='busy':os._exit(73)
    raise
"""


class Empty(unittest.TestCase):
    fixture = fixtures.Classifier.fixture

    def child(self,mode):
        return subprocess.run([sys.executable,'-B','-c',CUT,str(self.db.path),
                               self.db.device,mode],timeout=15).returncode

    def disk(self):
        return {p:(p.stat().st_ino,p.read_bytes() if p.is_file() else None)
                for p in self.home.rglob('*') if p!=self.db.path}

    def start(self,case='',intercept=None):
        self.fixture()
        retirement.install_schema(self.db)
        if case=='null':
            self.items[0][0].rename(self.home/'elsewhere')
        if case=='manual':
            self.g['category']='documents'
        if case=='multi':
            alt = self.home/'alt'
            alt.mkdir()
            extra = alt/'extra'
            extra.write_text('second')
            self.g['locations'] = [dict(path=self.g['save'],kind='folder',label='z'),
                                   dict(path=str(extra),kind='file',label='a')]
            c.app.backup(self.g)
            self.version = self.g['id']
        if case in ('manual','multi'):
            self.db.save_games({'A':self.g,'B':self.db.load_games()['B']})
        self.games = self.db.restore_context('A')
        self.before = self.disk()
        self.view = s.review(self.db,'A',self.version)
        self.op = self.view.operation
        self.tmp,self.stages = r.staging(self.view.items,self.op)
        with patch.object(s,'_copy',side_effect=intercept or OSError),self.assertRaises(s.InspectPending):
            s.stage(self.db,self.view,guard=lambda:True,confirm=lambda _:True)
        self.assertEqual(self.before,self.disk())
        self.assertEqual(pending.inspect(self.db).reasons['A'],{'staging'})

    def cancel(self):
        return a.cancel(self.db,a.review(self.db,'A'),guard=lambda:True,confirm=lambda _:True)

    def verify(self):
        self.assertEqual(self.before,self.disk())
        self.assertEqual(self.games,self.db.restore_context('A'))
        self.assertEqual(closure.outcome(self.db,self.op),'retired')
        index = pending.inspect(self.db)
        self.assertFalse(index.blocked('A'))
        self.assertTrue(index.automation_blocked('A'))
        self.assertFalse(index.automation_blocked('B'))
        with self.assertRaises(ValueError):self.cancel()
        with self.assertRaises(ValueError):r.proposal(self.db,'A',self.op,self.version)

    def test_exact_profile(self):
        for case in ('','null','manual','multi'):
            self.start(case)
            self.assertEqual(self.cancel(),self.op)
            self.verify()

    def test_crash(self):
        for mode,code in (('before',71),('after',72)):
            self.start()
            self.assertEqual(self.child(mode),code)
            if mode=='before':
                self.assertEqual(pending.inspect(self.db).reasons['A'],{'staging'})
                self.cancel()
            self.verify()

    def test_live_writer(self):
        results = []
        def pause(*args):
            results.append(self.child('busy'))
            with s._exclusive('e'*32):
                results.append(pending.inspect(self.db).blocked('B'))
            raise OSError
        self.start(intercept=pause)
        self.assertEqual(results,[73,False])
        self.cancel()
        self.verify()

    def test_refusal_and_rest(self):
        self.start()
        view = a.review(self.db,'A')
        with self.assertRaises(ValueError):a.cancel(self.db,view,guard=lambda:True)
        with self.assertRaises(ValueError):a.cancel(self.db,view,guard=lambda:False,confirm=lambda _:True)
        for path in [self.marker,self.tmp,*self.stages,*self.old,c.journal(self.items)]:
            path.write_bytes(b'unknown')
            with self.assertRaises(ValueError):self.cancel()
            self.assertEqual(path.read_bytes(),b'unknown')
            path.rename(self.home/('kept'+path.name))
        self.files_active_change(view)

    def files_active_change(self,view):
        def advance(_):
            (self.home/'save'/'slot').write_text('later')
            return True
        with self.assertRaises(ValueError):
            a.cancel(self.db,view,guard=lambda:True,confirm=advance)
        self.assertEqual(pending.inspect(self.db).reasons['A'],{'staging'})

    def test_history(self):
        self.start('multi')
        self.cancel()
        games = self.db.load_games()
        game = games.pop('A')
        first,second = game['locations']
        first['label'],second['label'] = 'a','z'
        games['renamed'] = game
        self.assertFalse(pending.inspect(self.db,proposed=games).rejected)
        self.db.save_games(games)
        self.assertTrue(pending.inspect(self.db).automation_blocked('renamed'))
        for path in [self.tmp,*self.stages]:
            path.write_bytes(b'again')
            index = pending.inspect(self.db)
            self.assertIn('retired-stage',index.reasons['renamed'])
            self.assertFalse(index.blocked('B'))
            with self.assertRaises(ValueError):
                r.proposal(self.db,'renamed','3'*32,self.version)
            path.rename(self.home/('kept'+path.name))
        self.db.save_games({'B':games['B']})
        candidate = dict(game,save=str(self.home/'alt'))
        candidate.pop('locations')
        self.assertTrue(pending.inspect(self.db,proposed={'B':games['B'],'C':candidate}).rejected)

    def test_rollback_and_ack(self):
        self.start()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER fail BEFORE DELETE ON recovery_v2 BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(closure.UncertainClose):self.cancel()
        with self.db._connect() as conn:
            self.assertFalse(conn.execute('SELECT * FROM retirement_v2').fetchall())
            conn.execute('DROP TRIGGER fail')
        commit = a._commit
        def lost(*args):
            commit(*args)
            raise OSError
        with patch.object(a,'_commit',lost),self.assertRaises(closure.UncertainClose) as err:
            self.cancel()
        self.assertEqual(err.exception.phase,'retired')
        self.verify()

    def test_prepared_never_cancelled(self):
        self.fixture()
        retirement.install_schema(self.db)
        view = s.review(self.db,'A',self.version)
        s.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        before = self.disk()
        with self.assertRaises(ValueError):self.cancel()
        self.assertEqual(before,self.disk())
        self.assertEqual(pending.inspect(self.db).reasons['A'],{'prepared'})

    def test_owner_and_source(self):
        for case in ('owner','source'):
            self.start()
            view = a.review(self.db,'A')
            def change(_):
                if case=='owner':
                    self.db.remember_account('other')
                else:
                    source = Path(self.g['cloud'])/self.version
                    source.rename(self.home/'original')
                    source.write_bytes((self.home/'original').read_bytes())
                return True
            with self.assertRaises(ValueError):
                a.cancel(self.db,view,guard=lambda:True,confirm=change)
            self.assertEqual(c.read(self.db,'A')[2][0][3],'staging')

    def test_receipt_corruption(self):
        self.start()
        self.cancel()
        with self.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET seal='bad'")
        self.assertTrue(pending.inspect(self.db).review)
        with self.assertRaises(ValueError):
            s.review(self.db,'A',self.version)
