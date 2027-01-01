"""Disposable local backup reservations, real SQLite and process cuts."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

import test_local_backup as f
from recovery_protocol import empty_backup as e, local_backup as b


class EmptyBackup(unittest.TestCase):
    fixture = f.LocalBackup.fixture
    setup_store = f.LocalBackup.setup_store
    run_backup = f.LocalBackup.run_backup
    pending = f.LocalBackup.pending
    restart = f.LocalBackup.restart
    preserved = f.LocalBackup.preserved
    crash_backup = f.LocalBackup.crash_backup

    def reserve(self,multi=False):
        self.setup_store(multi)
        with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
            self.run_backup()
        self.raw = self.pending()
        self.intent,_ = json.loads(self.raw)
        self.tmp,self.final = b._paths(self.cache,self.intent)
        return e.review(self.db,'A')

    def cancel(self,view,guard=lambda:True,confirm=lambda _:True):
        return e.cancel(self.db,view,guard=guard,confirm=confirm)

    def observed_cut(self,partial):
        self.setup_store(True)
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        def cut(game,tmp,*args):
            if partial:tmp.write_bytes(b'unverified')
            raise OSError()
        with patch.object(b,'_write',cut),self.assertRaises(OSError):
            f.LocalBackup.observed(self)
        self.restart()
        self.raw=self.pending()
        self.tmp,_=b._paths(self.cache,json.loads(self.raw)[0])
        inspect,finish=(e.review_partial,e.retain) if partial else (e.review,e.cancel)
        with self.assertRaises(b.ReviewRequired):inspect(self.db,'A')
        with self.assertRaises(b.ReviewRequired):inspect(self.db,'A',observed=1)
        return inspect(self.db,'A',observed=True),finish

    def test_last_terminal_guard_drift(self):
        cas=b._cas
        for observed in (False,True):
            for partial in (False,True):
                for change in ('tmp','owner','A','receipt','reservation','B'):
                    with self.subTest(observed=observed,partial=partial,change=change):
                        if observed:
                            view,finish=self.observed_cut(partial)
                        else:
                            view,finish=self.reserve(True),e.cancel
                            if partial:
                                self.tmp.write_bytes(b'unverified')
                                view,finish=e.review_partial(self.db,'A'),e.retain
                        games=self.db.load_games()
                        committed=[]
                        def mark(*args,**kwargs):
                            cas(*args,**kwargs)
                            committed.append(args[2])
                        calls=[]
                        def guard():
                            if committed:
                                calls.append(True)
                                if len(calls)==2:
                                    if change=='tmp':self.tmp.write_bytes(b'late external change')
                                    elif change=='owner':self.db.remember_account('other')
                                    else:
                                        with self.db._connect() as conn:
                                            if change=='receipt':
                                                conn.execute('DELETE FROM meta WHERE key=?',(b.EMPTY+view.operation,))
                                            elif change=='reservation':
                                                conn.execute('INSERT INTO meta VALUES (?,?)',(committed[0],self.raw))
                                            else:
                                                games[change]['device']='peer'
                                                conn.execute('UPDATE games SET profile=? WHERE name=?',
                                                             (json.dumps(games[change]),change))
                            return True
                        def run():
                            return finish(self.db,view,guard=guard,confirm=lambda _:True)
                        with patch.object(b,'_cas',mark):
                            if change=='B':self.assertEqual(run(),view.operation)
                            else:
                                with self.assertRaises(ValueError):run()
                        self.assertEqual(len(calls),2)
                        self.restart()
                        self.assertEqual(self.db.load_games(),games)
                        self.assertEqual(self.pending(),self.raw if change=='reservation' else None)
                        with self.db._connect() as conn:
                            self.assertEqual(b._raw(conn,b.EMPTY+view.operation) is None,change=='receipt')
                        self.preserved()

    def test_terminal_guard_and_ack(self):
        connect,cas=sqlite3.connect,b._cas
        for partial in (False,True):
            for point in ('entry','BEFORE INSERT','AFTER INSERT','BEFORE DELETE','AFTER DELETE',
                          'nonbool','exception','lost ack','reopened after commit'):
                with self.subTest(partial=partial,point=point):
                    view,finish=self.observed_cut(partial)
                    games=self.db.load_games()
                    stamp=b.r._stamp(self.tmp)
                    fired=[]
                    def reopen():
                        fired.append(point)
                    def guard():
                        if not fired:return True
                        if point=='exception':raise OSError('probe unavailable')
                        return 1 if point=='nonbool' else False
                    class Connection(sqlite3.Connection):
                        def __exit__(conn,*args):
                            result=super().__exit__(*args)
                            if args[0] is None and conn.total_changes==2:
                                if point=='lost ack':
                                    reopen()
                                    raise OSError('lost ack')
                                if point=='reopened after commit':reopen()
                            return result
                    def hook(*args,**kwargs):
                        if 'mode=rw' not in str(args[0]):return connect(*args,**kwargs)
                        conn=connect(*args,**kwargs,factory=Connection)
                        if point.startswith(('BEFORE','AFTER')) or point in ('nonbool','exception'):
                            event='AFTER INSERT' if point in ('nonbool','exception') else point
                            conn.create_function('reopen',0,reopen)
                            conn.execute(f'CREATE TEMP TRIGGER flip {event} ON meta BEGIN SELECT reopen(); END')
                        return conn
                    def race(*args,**kwargs):
                        if point=='entry':reopen()
                        with patch.object(sqlite3,'connect',hook):return cas(*args,**kwargs)
                    with patch.object(b,'_cas',race),self.assertRaises((ValueError,OSError)):
                        finish(self.db,view,guard=guard,confirm=lambda _:True)
                    self.assertEqual(fired,[point])
                    self.restart()
                    committed=point in ('lost ack','reopened after commit')
                    self.assertEqual(e.recorded(self.db,view),committed)
                    self.assertEqual(self.pending(),None if committed else self.raw)
                    self.assertEqual(self.db.load_games(),games)
                    self.assertEqual(b.r._stamp(self.tmp),stamp)
                    self.preserved()

    def test_observed_release(self):
        for partial in (False,True):
            view,finish=self.observed_cut(partial)
            games=self.db.load_games()
            self.assertIs(view.observed,True)
            self.assertFalse(e.recorded(self.db,view))
            with self.assertRaises(ValueError):finish(self.db,view,guard=lambda:True,confirm=lambda _:False)
            self.assertEqual(self.pending(),self.raw)
            self.assertEqual(finish(self.db,view,guard=lambda:True,confirm=lambda _:True),view.operation)
            self.restart()
            self.assertTrue(e.recorded(self.db,view))
            self.assertEqual(self.db.load_games(),games)
            self.assertIsNone(self.pending())
            self.assertEqual(f.LocalBackup.observed(self)[1],'created')
            self.assertIs(self.db.load_games()['A']['pending_backup'],True)
            self.assertEqual(self.db.load_games()['B'],games['B'])
            self.preserved()
            if partial:self.assertEqual(self.tmp.read_bytes(),b'unverified')

    def test_observed_consent_change(self):
        for change in ('flag','owner','residue'):
            view,finish=self.observed_cut(change!='flag')
            def consent(_):
                if change=='flag':
                    games=self.db.load_games()
                    games['A']['pending_backup']=False
                    self.db.save_games(games)
                elif change=='owner':self.db.remember_account('different')
                else:self.tmp.write_bytes(b'changed')
                return True
            with self.assertRaises((ValueError,PermissionError)):
                finish(self.db,view,guard=lambda:True,confirm=consent)
            self.assertEqual(self.pending(),self.raw)
            with self.db._connect() as conn:self.assertIsNone(b._raw(conn,b.EMPTY+view.operation))
            self.preserved()

    def test_progress_and_restart(self):
        for multi in (False,True):
            view = self.reserve(multi)
            games = self.db.load_games()
            file = self.files[-1]
            new = self.home/'later'
            new.write_text('advanced')
            new.replace(file)
            with patch.object(b.c.app,'local_files',side_effect=AssertionError):
                self.assertEqual(self.cancel(view),view.operation)
            self.restart()
            self.assertTrue(e.recorded(self.db,view))
            self.assertIsNone(self.pending())
            self.assertEqual(games,self.db.load_games())
            self.assertEqual(file.read_text(),'advanced')
            self.preserved()
            with self.assertRaises(ValueError):self.cancel(view)
            with patch.object(b.uuid,'uuid4',return_value=uuid.UUID(view.operation)),self.assertRaises(ValueError):
                self.run_backup()
            self.assertIsNone(self.pending())
            version,outcome = self.run_backup()
            self.assertEqual(outcome,'created')
            self.assertEqual(b.c.app.info(self.cache/version)['parent'],self.old)
            self.assertTrue(e.recorded(self.db,view))

    def test_no_and_lock(self):
        v = self.reserve()
        for value in (None,lambda _:False,lambda _:1):
            with self.assertRaises(ValueError):self.cancel(v,confirm=value)
        with self.assertRaises(ValueError):self.cancel(v,guard=lambda:1)
        with b.coordination.exclusive(self.db,b.c.digest(b.PREFIX+b.c.digest([self.db.device,'A']))[:32]):
            with self.assertRaises(OSError):self.cancel(v)
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with self.assertRaises(sqlite3.OperationalError):self.cancel(v)
            conn.rollback()
        self.assertEqual(self.pending(),self.raw)
        self.assertFalse(e.recorded(self.db,v))

    def test_review_only(self):
        for cut in ('built','prepare','published'):
            self.setup_store()
            self.crash_backup(cut)
            before = {p:p.read_bytes() for p in self.cache.iterdir()}
            intent = self.pending()
            with self.assertRaises(b.ReviewRequired):e.review(self.db,'A')
            self.assertEqual(self.pending(),intent)
            self.assertEqual(before,{p:p.read_bytes() for p in self.cache.iterdir()})

    def test_races(self):
        for case in ('tmp','final','marker','history','account','parent','overlap','binding'):
            with self.subTest(case=case):
                v = self.reserve(True)
                def change(_):
                    if case=='tmp':self.tmp.touch()
                    elif case=='final':self.final.touch()
                    elif case=='marker':self.marker.touch()
                    elif case=='history':(self.cache/self.old).write_bytes(b'bad')
                    elif case=='account':self.db.remember_account('changed')
                    elif case=='parent':
                        self.files[0].parent.rename(self.home/'original')
                        self.files[0].parent.mkdir()
                    else:
                        games = self.db.load_games()
                        if case=='overlap':games['B']['save']=self.g['save']
                        else:games['A']['base']={}
                        self.db.save_games(games)
                    return True
                with self.assertRaises((ValueError,OSError,b.zipfile.BadZipFile)):
                    self.cancel(v,confirm=change)
                self.assertEqual(self.pending(),self.raw)

    def test_reappearance_and_disjoint_b(self):
        for which in ('tmp','final'):
            v = self.reserve()
            self.cancel(v)
            self.restart()
            games = self.db.load_games()
            other = games['B']
            other.update(mode='manual',game_key='b'*64)
            for field in ('save','cloud'):Path(other[field]).mkdir()
            (Path(other['save'])/'data').write_text('B')
            self.db.save_games(games)
            artifact = getattr(self,which)
            artifact.write_bytes(b'foreign')
            with self.assertRaises(ValueError):self.run_backup()
            self.assertEqual(self.run_backup('B')[1],'created')
            self.assertEqual(artifact.read_bytes(),b'foreign')
            self.assertEqual(self.db.load_games()['A'],games['A'])
            self.preserved()

    def test_trigger_and_final_race(self):
        v = self.reserve()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER sabotage AFTER DELETE ON meta BEGIN DELETE FROM games WHERE name='B'; END")
        with self.assertRaises(ValueError):self.cancel(v)
        self.assertIn('B',self.db.load_games())
        self.assertFalse(e.recorded(self.db,v))
        with self.db._connect() as conn:conn.execute('DROP TRIGGER sabotage')
        original = b._cas
        def race(*args,**kwargs):
            self.tmp.touch()
            original(*args,**kwargs)
        with patch.object(b,'_cas',race),self.assertRaises(ValueError):self.cancel(v)
        self.assertEqual(self.pending(),self.raw)

    def test_corrupt(self):
        v = self.reserve()
        with self.db._connect() as conn:
            conn.execute("UPDATE meta SET value='{}' WHERE key GLOB 'local-backup/v1/*'")
        with self.assertRaises(b.ReviewRequired):e.review(self.db,'A')
        v = self.reserve()
        self.cancel(v)
        with self.db._connect() as conn:
            conn.execute("UPDATE meta SET value='{}' WHERE key=?",(b.EMPTY+v.operation,))
        with self.assertRaises(b.ReviewRequired):self.run_backup()
        self.assertIsNone(self.pending())

    def test_real_exit(self):
        script = """
import sys,os
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import empty_backup as e
db = ProfileDB(Path(sys.argv[1]),Path(sys.argv[1]).parent/'absent')
connect = e.b.sqlite3.connect
class CutConnection(e.b.sqlite3.Connection):
    def __exit__(self,*args):
        if self.total_changes==2 and args[0] is None:
            if sys.argv[2]=='before':os._exit(79)
            super().__exit__(*args)
            os._exit(79)
        return super().__exit__(*args)
def hooked(*args,**kw):
    return connect(*args,**kw,factory=CutConnection)
e.b.sqlite3.connect = hooked
e.cancel(db,e.review(db,'A'),guard=lambda:True,confirm=lambda _:True)
"""
        for phase in ('before','after'):
            v = self.reserve()
            result = subprocess.run([sys.executable,'-B','-c',script,self.db.path,phase],timeout=15)
            self.assertEqual(result.returncode,79)
            self.restart()
            self.assertEqual(e.recorded(self.db,v),phase=='after')
            self.assertEqual(self.pending(),self.raw if phase=='before' else None)
            if phase=='before':self.cancel(e.review(self.db,'A'))
            self.preserved()
            self.assertEqual(self.run_backup()[1],'created')

    def test_history_reinspection_and_terminal_identity(self):
        v = self.reserve()
        data = self.db.load_games()
        self.cancel(v)
        key = b.EMPTY+v.operation
        with self.db._connect() as conn:
            receipt = b._raw(conn,key)
        (self.cache/self.old).rename(self.home/'away')
        with self.assertRaises(ValueError):self.run_backup()
        self.assertEqual(self.db.load_games(),data)
        with self.db._connect() as conn:
            self.assertEqual(receipt,b._raw(conn,key))

    def test_attempt_without_stage_with_real_crash(self):
        self.setup_store(True)
        self.crash_backup('reserve')
        self.restart()
        before = self.db.path.read_bytes()
        view = e.review(self.db,'A')
        self.assertEqual(self.db.path.read_bytes(),before)
        self.files[1].rename(self.home/'away')
        self.cancel(view)
        self.assertTrue(e.recorded(self.db,view))
        with self.assertRaises(ValueError):self.run_backup()
        self.assertFalse(self.pending())
        self.preserved()
