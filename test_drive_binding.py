"""Different PC2 name, offline Drive and actual SQLite row CAS."""
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

import test_drive_stage as fixtures
from recovery_protocol import drive_binding as binding, drive_review, drive_stage, operations


class Association(unittest.TestCase):
    def setUp(self):
        f=self.f=fixtures.CatalogDownload()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.receipt=f.fetch()
        self.db=f.db
        self.name=f.name
        self.cache=Path(f.game['cloud'])
        self.original=self.db.load_games()
        self.expected={**self.original,self.name:dict(f.game,game_key='a'*64,game_id='a'*64)}
        self.payloads=f.payloads.copy()
        self.files=self.disk()

    def disk(self):
        return {p:p.read_bytes() for p in self.f.home.rglob('*') if p.is_file() and
                p!=self.db.path and '.savephoenix-v2-locks' not in p.parts}

    def bind(self,consent=lambda choice:True,guard=lambda:True):
        return binding.bind(self.db,self.receipt,self.f.link,consent=consent,guard=guard)

    def test_normal_then_download(self):
        def accept(choice):
            self.assertIs(choice.receipt,self.receipt)
            self.assertEqual((choice.account,choice.root,choice.folder,choice.version),
                             ('owner','root1',self.f.parent,self.f.child))
            self.assertEqual(choice.destinations,((self.f.game['save'],'folder'),))
            self.assertEqual(choice.cache,str(self.cache))
            return True
        result=self.bind(accept)
        self.assertEqual(json.loads(result.row_json),self.expected[self.name])
        self.assertEqual(self.db.load_games(),self.expected)
        self.assertEqual(self.disk(),self.files)
        self.assertEqual(self.cache.stat().st_ino,self.receipt.plan.stamp[0][-1][-1])
        view=operations.inspect(self.db,self.name)
        self.assertEqual(result.view,view)
        inv=drive_review.review(self.db,view,self.f.link,guard=lambda:True)
        self.assertEqual(inv.game_key,'a'*64)
        chain=drive_stage.download(self.db,inv,self.f.link,self.f.child,guard=lambda:True)
        self.assertEqual([x.version for x in chain.parts],[x.version for x in self.receipt.parts])
        self.assertEqual(self.f.payloads,self.payloads)
        self.assertFalse(list(self.cache.iterdir()))
        with self.assertRaises(ValueError):self.bind()

    def test_consent(self):
        for answer in (None,False,1,'yes'):
            with self.subTest(answer=answer),self.assertRaises(ValueError):self.bind(lambda _:answer)
        with self.assertRaises(ValueError):self.bind(guard=lambda:1)
        self.assertEqual(self.db.load_games(),self.original)
        self.assertEqual(self.disk(),self.files)

    def test_history_appears(self):
        file=self.cache/self.f.first
        def accept(_):
            file.write_bytes(self.payloads[self.f.by_name[self.f.first].tag])
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)
        self.assertEqual(file.read_bytes(),self.payloads[self.f.by_name[self.f.first].tag])

    def test_other_game(self):
        def accept(_):
            rows=self.db.load_games()
            rows['B']['device']='peer'
            self.db.save_games(rows)
            return True
        self.bind(accept)
        self.expected['B']['device']='peer'
        self.assertEqual(self.db.load_games(),self.expected)

    def test_duplicate(self):
        def accept(_):
            self.original['B']['game_key']='a'*64
            self.db.save_games(self.original)
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)

    def test_account(self):
        def accept(_):
            self.db.remember_account('other')
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)

    def test_stage_changed(self):
        def accept(_):
            drive_stage._path(self.receipt.folder,0).write_bytes(b'new')
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)

    def test_sql_guard_and_retry(self):
        active=True
        def stop():
            nonlocal active
            active=False
        def writer(db):
            conn=sqlite3.connect(db.path)
            conn.create_function('stop',0,stop)
            conn.execute('CREATE TEMP TRIGGER pause AFTER UPDATE ON games BEGIN SELECT stop(); END')
            return conn
        with patch.object(binding,'_writer',writer),self.assertRaises(ValueError):
            self.bind(guard=lambda:active)
        self.assertFalse(active)
        self.assertEqual(self.db.load_games(),self.original)
        self.bind()
        self.assertEqual(self.db.load_games(),self.expected)

    def test_lost_ack(self):
        class Lost(sqlite3.Connection):
            def __exit__(self,*args):
                super().__exit__(*args)
                if not args[0]:raise sqlite3.OperationalError('lost ack')
        with patch.object(binding,'_writer',lambda db:sqlite3.connect(db.path,factory=Lost)), \
                self.assertRaises(binding.UnconfirmedBinding):
            self.bind()
        self.assertEqual(self.db.load_games(),self.expected)
        with self.assertRaises(ValueError):self.bind()
        self.assertEqual(self.disk(),self.files)

    def test_profile_changed(self):
        def accept(_):
            self.original[self.name]['device']='changed'
            self.db.save_games(self.original)
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)

    def test_remote_changed(self):
        def accept(_):
            self.f.payloads[self.receipt.plan.version.tag]+=b'changed'
            return True
        with self.assertRaises(ValueError):self.bind(accept)
        self.assertEqual(self.db.load_games(),self.original)

    def test_rollback_other_row_write(self):
        def writer(db):
            conn=sqlite3.connect(db.path)
            conn.execute("""CREATE TEMP TRIGGER side_effect AFTER UPDATE ON games
                WHEN NEW.name!='B' BEGIN UPDATE games SET position=99 WHERE name='B'; END""")
            return conn
        with patch.object(binding,'_writer',writer),self.assertRaises(ValueError):self.bind()
        self.assertEqual(self.db.load_games(),self.original)
        self.assertEqual(self.disk(),self.files)

    def late_change(self,case):
        inspect=operations.inspect
        changed=False
        def local(db,name):
            nonlocal changed
            view=inspect(db,name)
            if not changed and db.load_games()[name]==self.expected[name]:
                changed=True
                if case=='session':self.f.link[1]['permissionId']='other'
            return view
        def guard():
            if changed and case=='owner':self.db.remember_account('other')
            if changed and case=='peer':
                self.expected['B']['device']='peer'
                self.db.save_games(self.expected)
            return not (changed and case=='cancel')
        with patch.object(operations,'inspect',local):
            if case=='peer':
                self.assertIsInstance(self.bind(guard=guard),binding.Binding)
            else:
                with self.assertRaises(binding.UnconfirmedBinding):self.bind(guard=guard)
        self.assertTrue(changed)
        self.assertEqual(self.db.load_games(),self.expected)
        self.assertEqual(self.disk(),self.files)

    def test_postcommit_cancel(self):self.late_change('cancel')
    def test_postcommit_session(self):self.late_change('session')
    def test_postcommit_owner(self):self.late_change('owner')
    def test_postcommit_peer(self):self.late_change('peer')
