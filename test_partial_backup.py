"""Synthetic files and SQLite only. No interpretation of retained bytes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

import test_empty_backup as fixtures
from recovery_protocol import empty_backup as e, local_backup as b


class PartialBackup(unittest.TestCase):
    fixture = fixtures.EmptyBackup.fixture
    setup_store = fixtures.EmptyBackup.setup_store
    reserve = fixtures.EmptyBackup.reserve
    restart = fixtures.EmptyBackup.restart
    pending = fixtures.EmptyBackup.pending
    crash_backup = fixtures.EmptyBackup.crash_backup
    preserved = fixtures.EmptyBackup.preserved
    run_backup = fixtures.EmptyBackup.run_backup

    def partial(self):
        self.reserve(True)
        self.tmp.write_bytes(b'PK\x03partial')
        return e.review_partial(self.db,'A')

    def retain(self,v,confirm=lambda _:True,guard=lambda:True):
        return e.retain(self.db,v,confirm=confirm,guard=guard)

    def other(self):
        games = self.db.load_games()
        other = games['B']
        other.update(mode='manual',game_key='b'*64)
        for key in ('save','cloud'):Path(other[key]).mkdir()
        (Path(other['save'])/'slot').write_text('B')
        self.db.save_games(games)
        return other

    def test_separate_consent_and_lock(self):
        v = self.partial()
        self.assertEqual(v.path,self.tmp)
        self.assertIn('No es un respaldo',v.warning)
        with self.assertRaises(b.ReviewRequired):e.review(self.db,'A')
        with self.assertRaises(ValueError):e.cancel(self.db,v,guard=lambda:True,confirm=lambda _:True)
        for answer in (None,lambda _:1,lambda _:False):
            with self.assertRaises(ValueError):self.retain(v,answer)
        with self.assertRaises(ValueError):self.retain(v,guard=lambda:1)
        with b.coordination.exclusive(self.db,b.c.digest(b.PREFIX+b.c.digest([self.db.device,'A']))[:32]):
            with self.assertRaises(OSError):self.retain(v)
        self.assertEqual(self.pending(),self.raw)

    def test_crashes_and_no_open(self):
        script = """
import os,sys
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import empty_backup as e, local_backup as b
db=ProfileDB(Path(sys.argv[1]),Path(sys.argv[1]).parent/'absent')
phase=sys.argv[2]
if phase=='partial':
    def stop(g,tmp,*args):
        with tmp.open('xb') as stream:
            stream.write(b'untrusted')
            stream.flush()
            os.fsync(stream.fileno())
            os._exit(79)
    b._write=stop
    b.backup(db,'A',expected=db.restore_context('A'),guard=lambda:True)
def audit(event,args):
    if event=='open' and isinstance(args[0],str) and Path(args[0]).name in sys.argv[3:]:
        os._exit(91)
sys.addaudithook(audit)
connect=b.sqlite3.connect
class Cut(b.sqlite3.Connection):
    def __exit__(self,*args):
        if self.total_changes==2 and args[0] is None:
            if phase=='before':os._exit(79)
            super().__exit__(*args)
            os._exit(79)
        return super().__exit__(*args)
b.sqlite3.connect=lambda *a,**kw:connect(*a,**kw,factory=Cut)
e.retain(db,e.review_partial(db,'A'),guard=lambda:True,confirm=lambda _:True)
"""
        def cut(phase,*names):
            result = subprocess.run([sys.executable,'-B','-c',script,self.db.path,phase,*names],timeout=15)
            self.assertEqual(result.returncode,79)
            self.restart()
        self.setup_store(True)
        games = self.db.load_games()
        cut('partial')
        v = e.review_partial(self.db,'A')
        stamp = b.r._stamp(v.path)
        for phase in ('before','after'):
            cut(phase,v.path.name,*(f.name for f in self.files))
            self.assertEqual(e.recorded(self.db,v),phase=='after')
            self.assertEqual(bool(self.pending()),phase=='before')
            self.assertEqual(self.db.load_games(),games)
            self.assertEqual(b.r._stamp(v.path),stamp)
            self.preserved()
        self.files[0].write_text('advanced')
        with patch.object(b.uuid,'uuid4',return_value=uuid.UUID(v.operation)),self.assertRaises(ValueError):
            self.run_backup()
        version,status = self.run_backup()
        self.assertEqual(status,'created')
        self.assertEqual(b.c.app.info(self.cache/version)['parent'],self.old)
        self.assertEqual(self.run_backup(),(version,'unchanged'))
        self.assertEqual(len(list(self.cache.glob('PG-*.zip'))),3)
        self.assertEqual(b.r._stamp(v.path),stamp)
        self.assertEqual(v.path.read_bytes(),b'untrusted')
        self.assertTrue(e.recorded(self.db,v))

    def test_never_prepared_or_published(self):
        for cut in ('prepare','published'):
            self.setup_store()
            self.crash_backup(cut)
            with self.assertRaises(b.ReviewRequired):e.review_partial(self.db,'A')
        self.partial()
        self.final.touch()
        with self.assertRaises(b.ReviewRequired):e.review_partial(self.db,'A')

    def test_unsafe_types(self):
        for case in ('directory','link','symlink','fifo'):
            self.reserve()
            if case=='directory':self.tmp.mkdir()
            if case=='link':self.tmp.hardlink_to(self.files[0])
            if case=='symlink':self.tmp.symlink_to(self.files[0])
            if case=='fifo' and hasattr(os,'mkfifo'):os.mkfifo(self.tmp)
            with self.assertRaises(b.ReviewRequired):e.review_partial(self.db,'A')
            self.assertEqual(self.pending(),self.raw)

    def change(self,case):
        if case=='metadata':os.utime(self.tmp,ns=(1000000000,1000000000))
        if case=='replace':
            copy = self.home/'copy'
            copy.write_bytes(self.tmp.read_bytes())
            copy.replace(self.tmp)
        if case=='missing':self.tmp.rename(self.home/'aside')
        if case=='marker':self.marker.touch()
        if case=='final':self.final.touch()
        if case=='alias':(self.home/'alias').hardlink_to(self.tmp)

    def test_before_and_inside_cas(self):
        for case in ('metadata','replace','missing','marker','final','alias'):
            with self.subTest(case=case):
                v = self.partial()
                original = b._cas
                def race(*args,**kw):
                    self.change(case)
                    original(*args,**kw)
                with patch.object(b,'_cas',race),self.assertRaises(ValueError):self.retain(v)
                self.assertEqual(self.pending(),self.raw)
                self.preserved()

    def test_after_restart_and_disjoint(self):
        for case in ('metadata','replace','missing','marker','final','alias'):
            with self.subTest(case=case):
                v = self.partial()
                self.retain(v)
                self.restart()
                self.other()
                self.change(case)
                with self.assertRaises(ValueError):self.run_backup()
                self.assertEqual(self.run_backup('B')[1],'created')
                self.assertIsNone(self.pending())
                self.preserved()

    def test_moved_to_b_never_read(self):
        for location in ('save','cloud'):
            v = self.partial()
            self.retain(v)
            other = self.other()
            self.tmp.rename(Path(other[location])/self.old)
            with patch.object(b.c.app,'verified_library_version',side_effect=AssertionError), \
                 patch.object(b.c,'state',side_effect=AssertionError), self.assertRaises(ValueError):
                self.run_backup('B')
            self.assertEqual(other,self.db.load_games()['B'])

    def test_changed_confirmation_and_receipt(self):
        v = self.partial()
        def change(_):
            self.change('replace')
            return True
        with self.assertRaises(ValueError):self.retain(v,change)
        self.assertEqual(self.pending(),self.raw)
        v = e.review_partial(self.db,'A')
        self.retain(v)
        with self.db._connect() as conn:
            key = b.EMPTY+v.operation
            body,seal = json.loads(b._raw(conn,key))
            body['residue'][2]+=1
            conn.execute('UPDATE meta SET value=? WHERE key=?',(b.c.encode([body,seal]),key))
        with self.assertRaises(b.ReviewRequired):self.run_backup()

    def test_retain_during_first_history(self):
        view = self.partial()
        other = self.other()
        dest = Path(other['save'])/'residue-from-A'
        original = b._history
        attempts = []
        def race(*args,**kwargs):
            result = original(*args,**kwargs)
            if not attempts:
                attempts.append(True)
                self.retain(view)
                self.tmp.rename(dest)
            return result
        with patch.object(b,'_history',race),self.assertRaises(BlockingIOError):
            self.run_backup('B')
        self.assertTrue(attempts)
        self.assertEqual(self.pending(),self.raw)
        self.assertFalse(list(Path(other['cloud']).iterdir()))
        self.assertEqual(other,self.db.load_games()['B'])
        self.retain(view)
        self.assertEqual(self.run_backup('B')[1],'created')

    def test_retain_during_manifest_and_publication(self):
        for phase in ('manifest','publish'):
            with self.subTest(phase=phase):
                view = self.partial()
                other = self.other()
                dest = Path(other['save'])/'residue'
                owner,method = ((b.c.app,'local_files') if phase=='manifest' else (b.archive,'_move'))
                original = getattr(owner,method)
                def race(*args):
                    result = original(*args) if phase=='manifest' else None
                    self.retain(view)
                    self.tmp.rename(dest)
                    return result if phase=='manifest' else original(*args)
                with patch.object(owner,method,race),self.assertRaises(BlockingIOError):
                    self.run_backup('B')
                self.assertFalse(dest.exists())
                self.assertFalse(list(Path(other['cloud']).glob('PG-*.zip')))
                self.assertEqual(self.pending(),self.raw)
                self.assertEqual(self.db.load_games()['B'],other)
                self.retain(view)
                self.assertEqual(self.run_backup('B')[1],
                                 'reconciled' if phase=='publish' else 'created')

    def test_release_before_final_sql_and_detect_late_receipt(self):
        view = self.partial()
        other = self.other()
        cas = b._cas
        def race(*args,**kwargs):
            if args[1]=='B' and args[4] is None:
                self.retain(view)
            cas(*args,**kwargs)
        with patch.object(b,'_cas',race),self.assertRaises(ValueError):
            self.run_backup('B')
        self.assertTrue(e.recorded(self.db,view))
        self.assertEqual(self.db.load_games()['B'],other)
        self.assertEqual(self.run_backup('B')[1],'reconciled')
        self.assertEqual(len(list(Path(other['cloud']).glob('PG-*.zip'))),1)

    def test_human_confirmation_outside_interlock(self):
        view = self.partial()
        self.other()
        def confirm(_):
            self.assertEqual(self.run_backup('B')[1],'created')
            return True
        self.retain(view,confirm)
        self.assertTrue(e.recorded(self.db,view))

    def test_prepared_source_identity_later_retained(self):
        self.partial()
        other = self.other()
        with patch.object(b.archive,'_move',side_effect=PermissionError),self.assertRaises(PermissionError):
            self.run_backup('B')
        self.tmp.rename(self.home/'original')
        (Path(other['save'])/'slot').rename(self.tmp)
        self.retain(e.review_partial(self.db,'A'))
        self.restart()
        with self.assertRaises(ValueError):self.run_backup('B')
        self.assertEqual(self.db.load_games()['B'],other)
        self.assertFalse(list(Path(other['cloud']).glob('PG-*.zip')))
        self.assertTrue(list(Path(other['cloud']).glob('*.partial')))

    def test_links_and_late_move_before_enumeration(self):
        for case in ('hardlink','symlink','move'):
            view = self.partial()
            other = self.other()
            self.retain(view)
            dest = Path(other['save'])/'residue'
            original = b._history
            def race(*args,**kwargs):
                result = original(*args,**kwargs)
                if case=='hardlink':dest.hardlink_to(self.tmp)
                elif case=='symlink':dest.symlink_to(self.tmp)
                else:self.tmp.rename(dest)
                return result
            with patch.object(b,'_history',race),patch.object(b.c,'state',side_effect=AssertionError), \
                 self.assertRaises(ValueError):
                self.run_backup('B')
            self.assertEqual(self.db.load_games()['B'],other)
            self.assertFalse(list(Path(other['cloud']).iterdir()))

    @unittest.skipUnless(sys.platform=='linux','Linux flock')
    def test_other_process_cannot_retain_while_reading(self):
        self.partial()
        self.other()
        script = """
from pathlib import Path
import sys
from perfil_db import ProfileDB
from recovery_protocol import empty_backup as e
db=ProfileDB(Path(sys.argv[1]),Path(sys.argv[1]).parent/'absent')
try:
    e.retain(db,e.review_partial(db,'A'),guard=lambda:True,confirm=lambda _:True)
except BlockingIOError:
    sys.exit(75)
"""
        def attempt():
            return subprocess.run([sys.executable,'-B','-c',script,self.db.path],timeout=15).returncode
        original = b._history
        calls = []
        def race(*args,**kwargs):
            if not calls:calls.append(attempt())
            return original(*args,**kwargs)
        with patch.object(b,'_history',race):
            self.assertEqual(self.run_backup('B')[1],'created')
        self.assertEqual(calls,[75])
        self.assertEqual(self.pending(),self.raw)
        self.assertEqual(attempt(),0)
        self.assertIsNone(self.pending())

    def competing_partial(self):
        other = self.other()
        with patch.object(b,'_write',side_effect=OSError),self.assertRaises(OSError):
            self.run_backup('B')
        with self.db._connect() as conn:
            raw, = conn.execute('SELECT value FROM meta WHERE key GLOB ?',
                (b.PREFIX+b.c.digest([self.db.device,'B'])+'/*',)).fetchone()
        tmp,_ = b._paths(Path(other['cloud']),json.loads(raw)[0])
        tmp.write_bytes(b'unverified B')
        return e.review_partial(self.db,'B')

    @unittest.skipUnless(sys.platform=='linux','Linux flock')
    def test_four_preliminary_history_interlocks(self):
        watched = set()
        opened = []
        def audit(event,args):
            if event=='open' and watched and args[0] in watched:
                opened.append(args[0])
        sys.addaudithook(audit)
        self.addCleanup(watched.clear)
        for entry in ('review','review_partial','cancel','retain'):
            with self.subTest(entry=entry):
                first = self.partial() if entry in ('review_partial','retain') else self.reserve()
                second = self.competing_partial()
                dest = self.cache/'PG-20000101-000000-123456789a.zip'
                watched.add(str(dest))
                opened.clear()
                original = b._history
                attempts = []
                def register_and_move():
                    self.retain(second)
                    second.path.rename(dest)

                def race(game,*args,**kwargs):
                    if game['cloud']==str(self.cache) and not attempts:
                        try:
                            register_and_move()
                        except BlockingIOError:
                            attempts.append('busy')
                        else:
                            attempts.append('registered')
                    return original(game,*args,**kwargs)

                def invoke():
                    if entry.startswith('review'):
                        return getattr(e,entry)(self.db,'A')
                    return getattr(e,entry)(self.db,first,guard=lambda:True,confirm=lambda _:False)

                with patch.object(b,'_history',race):
                    if entry.startswith('review'):
                        self.assertEqual(invoke(),first)
                    else:
                        with self.assertRaises(ValueError):invoke()
                self.assertEqual(opened,[])
                self.assertEqual(attempts,['busy'])
                register_and_move()
                with self.assertRaises(ValueError):invoke()
                self.assertEqual(opened,[])
                self.assertEqual(self.pending(),self.raw)
                self.preserved()

    def test_other_retention_during_consent(self):
        for partial in (False,True):
            first = self.partial() if partial else self.reserve()
            second = self.competing_partial()
            def confirm(_):
                self.retain(second)
                return True
            action = e.retain if partial else e.cancel
            action(self.db,first,guard=lambda:True,confirm=confirm)
            for view in (first,second):
                self.assertTrue(e.recorded(self.db,view))
            self.preserved()

    @unittest.skipUnless(sys.platform=='linux','Linux flock')
    def test_busy_previews_retry_without_reading(self):
        for partial in (False,True):
            first = self.partial() if partial else self.reserve()
            review = e.review_partial if partial else e.review
            action = e.retain if partial else e.cancel
            with b._interlock(self.db),patch.object(b,'_history',side_effect=AssertionError):
                with self.assertRaises(BlockingIOError):review(self.db,'A')
                with self.assertRaises(BlockingIOError):
                    action(self.db,first,guard=lambda:True,confirm=lambda _:self.fail('busy'))
            self.assertEqual(self.raw,self.pending())
            fresh = review(self.db,'A')
            self.assertEqual(first,fresh)
            action(self.db,fresh,guard=lambda:True,confirm=lambda _:True)
            self.assertTrue(e.recorded(self.db,fresh))
