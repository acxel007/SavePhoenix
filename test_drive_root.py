"""Offline root selection against real temporary SQLite profiles."""
import unittest
from unittest.mock import patch
import test_drive_export as fake
from recovery_protocol import drive_root as root, operations


class PrivateRoot(unittest.TestCase):
    fixture=fake.DriveExport.fixture
    setup_store=fake.DriveExport.setup_store
    run_backup=fake.DriveExport.run_backup

    def setUp(self):
        self.setup_store()
        self.run_backup()
        self.service=fake.Service()
        self.connection=(self.service,{'permissionId':'owner'})
        self.rows=self.db.load_games()
        self.files_before={p:p.read_bytes() for p in [*self.files,*self.cache.iterdir()]}

    def tearDown(self):
        self.assertEqual(self.db.load_games(),self.rows)
        for path,data in self.files_before.items():self.assertEqual(path.read_bytes(),data)

    def review(self):
        return root.review(self.db,operations.inspect(self.db,'A'),self.connection,guard=lambda:True)

    def bind(self,choice,answer=True):
        return root.bind(self.db,choice,self.connection,consent=lambda _:answer,guard=lambda:True)

    def existing(self,tag='existing',owner='owner'):
        return self.service.folder(tag,'SavePhoenix',props={'sp_root':'1','sp_default':root.drive._default_marker(owner)})

    def test_create_and_export(self):
        choice=self.review()
        self.assertIsNone(choice.folder)
        for answer in (False,1):
            with self.assertRaises(ValueError):self.bind(choice,answer)
        self.assertFalse(self.service.entries)
        result=self.bind(choice)
        self.assertEqual(result,self.review())
        self.assertEqual(self.bind(result),result)
        self.assertEqual(len(self.service.entries),1)
        self.assertEqual(root.export.export_history(self.db,result.view,self.connection,guard=lambda:True)[1:],(3,0))

    def test_existing_peer(self):
        self.existing()
        choice=self.review()
        self.rows['B']['device']='peer'
        self.db.save_games(self.rows)
        with patch.object(self.service,'post') as post:
            self.assertEqual(self.bind(choice).folder,'existing')
            post.assert_not_called()

    def test_ambiguous(self):
        self.existing()
        self.existing('second')
        with self.assertRaises(ValueError):self.review()
        self.assertIsNone(self.db.root_for('owner'))

    def test_foreign(self):
        self.existing(owner='other')
        with self.assertRaises(ValueError):self.review()

    def test_shared(self):
        self.existing()
        original=self.service.get
        def shared(url,**kwargs):
            reply=original(url,**kwargs)
            if url.endswith('/existing'):reply.value['shared']=True
            return reply
        with patch.object(self.service,'get',shared),self.assertRaises(ValueError):self.review()

    def test_ack(self):
        self.service.lose=root.drive.FILES
        with self.assertRaises(OSError):self.bind(self.review())
        self.assertIsNone(self.db.root_for('owner'))
        self.service.stale=True
        with self.assertRaises(FileExistsError):self.bind(self.review())
        self.service.stale=False
        self.assertEqual(self.bind(self.review()).folder,'new1')
        self.assertEqual(len(self.service.entries),1)

    def test_drift(self):
        choice=self.review()
        self.service.account='other'
        with self.assertRaises(ValueError):self.bind(choice)
        self.service.account='owner'
        self.db.save_root('owner','external','Other')
        with self.assertRaises(ValueError):self.bind(choice)
        self.assertEqual(self.db.root_for('owner')['id'],'external')
        self.assertFalse(self.service.entries)

    def test_sql_rollback(self):
        self.existing()
        choice=self.review()
        with self.db._connect() as conn:
            conn.execute("CREATE TRIGGER deny AFTER INSERT ON drive_roots BEGIN SELECT RAISE(ABORT,'deny'); END")
        with self.assertRaises(root.sqlite3.IntegrityError):self.bind(choice)
        self.assertIsNone(self.db.root_for('owner'))
        self.assertEqual(len(self.service.entries),1)

    def test_late_change(self):
        post=self.service.post
        def change(*args,**kw):
            result=post(*args,**kw)
            self.db.remember_account('other')
            return result
        with patch.object(self.service,'post',change),self.assertRaises(ValueError):self.bind(self.review())
        self.assertIsNone(self.db.root_for('owner'))
        self.assertIsNone(self.db.root_for('other'))
        self.assertEqual(len(self.service.entries),1)

    def test_stale_profile(self):
        choice=self.review()
        self.rows['A']['device']='changed'
        self.db.save_games(self.rows)
        with self.assertRaises(ValueError):self.bind(choice)
        self.assertFalse(self.service.entries)

    def test_switch_before_insert(self):
        self.switch_at_insert('before')

    def test_switch_after_insert(self):
        self.switch_at_insert('after')

    def switch_at_insert(self,phase):
        self.existing()
        choice=self.review()
        connect=root.sqlite3.connect
        reached=[]
        def traced(*args,**kwargs):
            conn=connect(*args,**kwargs)
            def trace(sql):
                if not conn.in_transaction:return
                if sql.startswith("SELECT value FROM meta WHERE key='drive-export-v1/"):
                    reached.append('before')
                if sql.startswith('INSERT INTO drive_roots'):
                    reached.append('after')
            conn.set_trace_callback(trace)
            return conn
        def switch():
            if reached and reached[-1]==phase:
                self.connection[1]['permissionId']='other'
            return True
        with patch.object(root.sqlite3,'connect',traced),self.assertRaises(ValueError):
            root.bind(self.db,choice,self.connection,consent=lambda _:True,guard=switch)
        self.assertIn(phase,reached)
        self.assertEqual(self.connection[1]['permissionId'],'other')
        self.connection[1]['permissionId']='owner'
        self.assertIsNone(self.db.root_for('owner'))
        self.assertIsNone(self.db.root_for('other'))
        self.assertTrue(self.bind(choice).configured)
