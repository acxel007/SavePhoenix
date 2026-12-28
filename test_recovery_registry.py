"""Only these fixtures publish or rename files. No production database."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from zipfile import BadZipFile
from unittest.mock import patch

from perfil_db import ProfileDB
from recovery_protocol import classifier as c, registry as r
import test_recovery_protocol as fixtures


class Registry(unittest.TestCase):
    fixture = fixtures.Classifier.fixture
    check = fixtures.Classifier.check

    def setup_operation(self, multi=False):
        self.fixture(multi)
        r.install_schema(self.db)
        self.notice, self.staged = r.staging(self.items, self.op)
        for p,q in zip(self.stages,self.staged):
            p.rename(q)
        raw = r.proposal(self.db,'A',self.op,self.version)
        self.assertEqual(raw,c.encode(self.record))
        self.temp.rename(self.notice)
        self.args = ('A',self.op,self.version,raw,c.physical_path(self.notice))

    def publish(self):
        self.notice.rename(self.marker)
        for stage,(p,_),old in zip(self.staged,self.items,self.old):
            p.rename(old)
            stage.rename(p)

    def row(self):
        with self.db._connect() as conn:
            return conn.execute('SELECT * FROM recovery_v2').fetchall()

    def disk(self):
        return {p:(p.stat().st_ino,p.read_bytes() if p.is_file() else None)
                for p in self.home.rglob('*') if p != self.db.path}

    def restart(self):
        self.db = ProfileDB(self.db.path,self.home/'absent')
        r.install_schema(self.db)

    def test_install(self):
        with tempfile.TemporaryDirectory() as d:
            db = ProfileDB(Path(d)/'test.db',Path(d)/'legacy')
            db.marker_evidence('legacy',prepare='intact')
            r.install_schema(db)
            r.install_schema(db)
            self.assertEqual(db.marker_evidence('legacy'),'intact')
        with tempfile.TemporaryDirectory() as d:
            db = ProfileDB(Path(d)/'test.db',Path(d)/'legacy')
            with db._connect() as conn:
                conn.execute('CREATE TABLE recovery_v2(original TEXT)')
                conn.execute("INSERT INTO recovery_v2 VALUES ('keep')")
            with self.assertRaises(ValueError):r.install_schema(db)
            with db._connect() as conn:
                self.assertEqual(conn.execute('SELECT * FROM recovery_v2').fetchall(),[('keep',)])

    def test_roundtrip(self):
        for multi in (False,True):
            self.setup_operation(multi)
            before=self.disk()
            r.prepare(self.db,*self.args)
            self.assertEqual(before,self.disk())
            proof=self.row()
            self.restart()
            self.assertEqual(self.row(),proof)
            self.check(c.REVIEW)
            with self.assertRaises(ValueError):r.prepare(self.db,*self.args)
            with self.assertRaises(ValueError):r.commit(self.db,*self.args)
            self.assertEqual(self.row(),proof)
            self.publish()
            self.restart()
            self.check(c.INSTALLED)
            with self.db._connect() as conn:
                conn.execute("UPDATE games SET profile=json_set(profile,'$.other',42) WHERE name='B'")
            before=self.disk()
            r.commit(self.db,*self.args)
            self.assertEqual(before,self.disk())
            self.restart()
            self.check(c.COMMITTED)
            self.check(c.NONE,'B')
            games=self.db.load_games()
            self.assertEqual(games['A'],self.after)
            self.assertEqual(games['B']['other'],42)
            self.assertEqual(list(games),['A','B'])
            with self.assertRaises(ValueError):r.commit(self.db,*self.args)

    def test_trigger_rollback_retry(self):
        self.setup_operation(True)
        r.prepare(self.db,*self.args)
        self.publish()
        before=self.disk(),self.row(),self.db.load_games()
        with self.db._connect() as conn:
            conn.execute("""CREATE TRIGGER reject BEFORE UPDATE ON recovery_v2
                         BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.IntegrityError):r.commit(self.db,*self.args)
        self.restart()
        self.assertEqual((self.disk(),self.row(),self.db.load_games()),before)
        self.check(c.INSTALLED)
        with self.db._connect() as conn:conn.execute('DROP TRIGGER reject')
        r.commit(self.db,*self.args)
        self.check(c.COMMITTED)

    def test_stale_review(self):
        for action in ('account','rename','overlap','reserved','old','alias','active','zip','marker','record'):
            with self.subTest(action=action):
                self.setup_operation()
                r.prepare(self.db,*self.args)
                self.publish()
                self.check(c.INSTALLED)
                if action=='account':self.db.remember_account('other')
                if action=='rename':
                    with self.db._connect() as conn:conn.execute("UPDATE games SET name='other' WHERE name='A'")
                if action in ('overlap','reserved'):
                    games=self.db.load_games()
                    games['B']['save']=str(self.old[0] if action=='reserved' else self.files[0])
                    self.db.save_games(games)
                if action=='old':(self.old[0]/'slot').write_text('changed')
                if action=='alias':next(iter(c.aliases(self.g,self.items))).write_text('{}')
                if action=='active':self.files[0].write_text('later')
                if action=='zip':(self.home/'cache'/self.version).write_bytes(b'bad')
                if action=='marker':self.marker.write_bytes(b'bad')
                if action=='record':
                    with self.db._connect() as conn:conn.execute("UPDATE recovery_v2 SET record='{}'")
                before=self.disk(),self.row(),self.db.load_games()
                error = {'rename':PermissionError, 'zip':BadZipFile}.get(action,ValueError)
                with self.assertRaises(error):r.commit(self.db,*self.args)
                self.assertEqual((self.disk(),self.row(),self.db.load_games()),before)

    def test_invalid_preparation(self):
        for action in ('notice','replace','stage','active','alias','prior','owner','review'):
            with self.subTest(action=action):
                self.setup_operation()
                if action=='notice':self.notice.write_bytes(b'bad')
                if action=='replace':
                    self.temp.write_bytes(self.notice.read_bytes())
                    self.temp.replace(self.notice)
                if action=='stage':(self.staged[0]/'slot').write_text('bad')
                if action=='active':self.files[0].write_text('later')
                if action=='alias':self.marker.touch()
                if action=='prior':self.old[0].mkdir()
                if action=='owner':self.db.remember_account('other')
                if action=='review':self.args=(*self.args[:3],self.args[3]+' ',self.args[4])
                before=self.disk()
                with self.assertRaises(ValueError):r.prepare(self.db,*self.args)
                self.assertFalse(self.row())
                self.assertEqual(self.disk(),before)

    def test_lock_cancel(self):
        self.setup_operation()
        for method in (r.prepare,r.commit):
            before=self.row(),self.db.load_games()
            with self.db._connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                start=time.monotonic()
                with self.assertRaises(sqlite3.OperationalError):method(self.db,*self.args)
                self.assertLess(time.monotonic()-start,1)
            with self.assertRaises(InterruptedError):
                method(self.db,*self.args,guard=unittest.mock.Mock(side_effect=[None,InterruptedError]))
            self.assertEqual((self.row(),self.db.load_games()),before)
            method(self.db,*self.args)
            if method is r.prepare:self.publish()
        self.check(c.COMMITTED)

    def test_race_at_lock(self):
        self.setup_operation()
        r.prepare(self.db,*self.args)
        self.publish()
        original=r._write
        @contextmanager
        def race(db):
            db.remember_account('other')
            with original(db) as conn:yield conn
        with patch.object(r,'_write',race),self.assertRaises(ValueError):
            r.commit(self.db,*self.args)
        self.assertEqual(self.row()[0][3],'prepared')
        self.assertEqual(self.db.load_games()['A'],self.g)

    def test_hash_outside_lock(self):
        self.setup_operation()
        original=c.app.hash_file
        def probing(p):
            with sqlite3.connect(self.db.path,timeout=0) as conn:
                conn.execute('BEGIN IMMEDIATE')
            return original(p)
        with patch.object(c.app,'hash_file',side_effect=probing) as probe:
            r.prepare(self.db,*self.args)
            self.publish()
            r.commit(self.db,*self.args)
        self.check(c.COMMITTED)
        self.assertTrue(probe.called)

    def test_last_guard_edit(self):
        self.setup_operation()
        r.prepare(self.db,*self.args)
        self.publish()
        def edit():
            self.files[0].write_text('other')
        calls=iter((lambda:None,edit))
        with self.assertRaises(ValueError):
            r.commit(self.db,*self.args,guard=lambda:next(calls)())
        self.assertEqual(self.files[0].read_text(),'other')
        self.assertEqual(self.row()[0][3],'prepared')
        self.assertEqual(self.db.load_games()['A'],self.g)

    def test_independent_operation(self):
        self.setup_operation()
        r.prepare(self.db,*self.args)
        proof=self.row()[0]
        games=self.db.load_games()
        b=games['B']
        b.update(game_key='b'*64,mode='manual')
        folder=Path(b['save'])
        folder.mkdir()
        Path(b['cloud']).mkdir()
        (folder/'slot').write_text('B')
        c.app.backup(b)
        self.db.save_games(games)
        op='2'*32
        temp,stages=r.staging(c.roots(b),op)
        stages[0].mkdir()
        (stages[0]/'slot').write_text('B')
        raw=r.proposal(self.db,'B',op,b['id'])
        temp.write_bytes(c.notice(op,c.json.loads(raw)))
        args=('B',op,b['id'],raw,c.physical_path(temp))
        r.prepare(self.db,*args)
        marker,old=c.paths(c.roots(b))
        temp.rename(marker)
        folder.rename(old[0])
        stages[0].rename(folder)
        r.commit(self.db,*args)
        self.check(c.COMMITTED,'B')
        self.check(c.REVIEW,'A')
        self.assertIn(proof,self.row())
        self.assertEqual(self.db.load_games()['A'],self.g)

    def test_operation_collision(self):
        self.setup_operation()
        with self.db._connect() as conn:
            conn.execute('INSERT INTO recovery_v2 VALUES (?,?,?,?,?,?)',
                         ('other','other',self.op,'prepared','{}','unknown'))
        before=self.row()
        with self.assertRaises(ValueError):r.prepare(self.db,*self.args)
        self.assertEqual(self.row(),before)

    def test_marker_race_inside_transaction(self):
        self.setup_operation()
        r.prepare(self.db,*self.args)
        self.publish()
        original=r._write
        @contextmanager
        def race(db):
            with original(db) as conn:
                self.marker.write_bytes(b'changed')
                yield conn
        with patch.object(r,'_write',race),self.assertRaises(ValueError):
            r.commit(self.db,*self.args)
        self.assertEqual(self.row()[0][3],'prepared')
        self.assertEqual(self.db.load_games()['A'],self.g)
        self.assertEqual(self.marker.read_bytes(),b'changed')

    def test_replaced_database(self):
        for replacement in ('foreign','empty','other-device','metadata'):
            with self.subTest(replacement=replacement), tempfile.TemporaryDirectory() as d:
                path=Path(d)/'db'
                legacy=Path(d)/'absent'
                db=ProfileDB(path,legacy)
                path.rename(Path(d)/'original.db')
                if replacement=='foreign':
                    with closing(sqlite3.connect(path)) as conn, conn:
                        conn.execute('CREATE TABLE unrelated(value TEXT)')
                        conn.execute("INSERT INTO unrelated VALUES ('keep')")
                elif replacement=='empty':
                    path.touch()
                else:
                    ProfileDB(path,legacy,metadata_only=replacement=='metadata')
                self.assert_install_rejected(db)

    def assert_install_rejected(self,db):
        def snapshot():
            return {p.name:p.read_bytes() for p in db.path.parent.iterdir()}
        before=snapshot()
        statements=[]
        connect=sqlite3.connect
        def traced(*args,**kwargs):
            conn=connect(*args,**kwargs)
            conn.set_trace_callback(statements.append)
            return conn
        with patch.object(sqlite3,'connect',traced), self.assertRaises(ValueError):
            r.install_schema(db)
        self.assertEqual(snapshot(),before)
        self.assertTrue(statements)
        self.assertTrue(all(sql.lstrip().upper().startswith(('SELECT','PRAGMA MAIN.TABLE_XINFO'))
                            for sql in statements),statements)

    def test_incomplete_profile(self):
        for change in (None,'DROP TABLE drive_roots',
                       'ALTER TABLE games RENAME COLUMN position TO other',
                       'CREATE TABLE settings_copy AS SELECT * FROM settings; '
                       'DROP TABLE settings; ALTER TABLE settings_copy RENAME TO settings',
                       "DELETE FROM meta WHERE key LIKE 'legacy_imported/%'",
                       "UPDATE meta SET value='other' WHERE key='device_id'"):
            with self.subTest(change=change),tempfile.TemporaryDirectory() as d:
                db=ProfileDB(Path(d)/'db',Path(d)/'absent',metadata_only=change is None)
                if change:
                    with db._connect() as conn:conn.executescript(change)
                self.assert_install_rejected(db)

    def test_explicit_devices_and_empty_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            args=Path(d)/'db',Path(d)/'absent'
            explicit=ProfileDB(*args,device='PC')
            r.install_schema(explicit)
            default=ProfileDB(*args)
            second=ProfileDB(*args,device='Go')
            for db in (default,explicit,second):
                before=db.path.read_bytes()
                r.install_schema(db)
                self.assertEqual(db.path.read_bytes(),before)
                self.assertEqual(db.load_games(),{})

    def test_ordinary_writer_checks_profile(self):
        self.setup_operation()
        with self.db._connect() as conn:
            conn.execute("DELETE FROM meta WHERE key LIKE 'legacy_imported/%'")
        before=self.db.path.read_bytes()
        with self.assertRaises(ValueError):r.prepare(self.db,*self.args)
        self.assertEqual(before,self.db.path.read_bytes())

    def test_explicit_device_during_default_welcome(self):
        with tempfile.TemporaryDirectory() as d:
            args = Path(d)/'db', Path(d)/'absent'
            pc = ProfileDB(*args, device='PC')
            r.install_schema(pc)
            default = ProfileDB(*args, metadata_only=True)
            before = pc.path.read_bytes()
            for _ in range(2):
                r.install_schema(pc)
                self.assertEqual(pc.path.read_bytes(), before)
                self.assert_install_rejected(default)
            default.open_profiles()
            before = pc.path.read_bytes()
            for db in (pc, default, pc, default):
                r.install_schema(db)
                self.assertEqual(db.path.read_bytes(), before)
