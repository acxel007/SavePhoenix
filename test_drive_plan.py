"""PC1 fake Drive export and unrelated PC2 paths, SQLite and real PG bytes."""
import json
import unittest
from unittest.mock import patch
import zipfile

import test_drive_stage as fixtures
from recovery_protocol import drive_plan as plan, operations


class Review(unittest.TestCase):
    scan=fixtures.Download.scan
    disk=fixtures.Download.disk
    fetch=fixtures.Download.fetch

    def setUp(self):
        fixtures.Download.setUp(self)
        self.cache=self.home/'A-cache'
        self.receipt=self.fetch()
        self.gets=list(self.media)

    def install(self,name):
        path=self.cache/name
        path.write_bytes(self.payloads[self.by_name[name].tag])
        return path

    def review(self):
        before=self.disk()
        result=plan.review(self.db,self.view,self.link,self.receipt,self.child,guard=lambda:True)
        self.assertEqual(before,self.disk())
        self.assertEqual(self.media,self.gets)
        return result

    def check(self,result,guard=lambda:True):
        return result.recheck(self.db,self.view,self.link,self.child,guard=guard)

    def test_prefix(self):
        fresh=self.review()
        self.assertEqual((fresh.status,fresh.missing),('new',(self.first,self.child)))
        with self.assertRaises(AttributeError):fresh.status='existing'
        self.assertTrue(self.check(fresh))
        self.install(self.first)
        with self.assertRaises(ValueError):self.check(fresh)
        prefix=self.review()
        self.assertEqual((prefix.status,prefix.missing),('compatible',(self.child,)))
        self.install(self.child)
        self.assertEqual(self.review().status,'existing')
        self.install(self.latest)
        self.assertEqual(self.review().status,'divergent')
        (self.cache/self.latest).unlink()
        (self.cache/self.child).write_bytes(b'wrong')
        conflict=self.review()
        self.assertEqual((conflict.status,conflict.missing),('conflict',()))
        self.assertEqual((self.home/'B'/'live').read_bytes(),b'local progress')

    def test_assigned(self):
        path=self.install(self.first)
        with zipfile.ZipFile(path) as z:base=json.loads(z.read('index.json'))['files']
        self.games['A'].update(id=self.first,base=base)
        self.db.save_games(self.games)
        self.view=operations.inspect(self.db,'A')
        self.inv=self.scan()
        self.receipt=self.fetch()
        self.gets=list(self.media)
        result=self.review()
        self.assertEqual(result.status,'compatible')
        self.games['B']['observe']=False
        self.db.save_games(self.games)
        self.assertTrue(self.check(result))
        self.games['A']['base']={}
        self.db.save_games(self.games)
        with self.assertRaises(ValueError):self.check(result)

    def test_exact(self):
        result=self.review()
        with self.assertRaises(ValueError):self.check(result,lambda:1)
        with self.assertRaises(ValueError):self.check(result._replace(missing=()))
        with self.assertRaises(ValueError):result.recheck(self.db,self.view,self.link,self.first,guard=lambda:True)
        with self.assertRaises(ValueError):self.check(result._replace(receipt=self.receipt._replace(parts=self.receipt.parts[:1])))
        with self.assertRaises(ValueError):result.recheck(self.db,self.view,(object(),self.link[1]),self.child,guard=lambda:True)
        tag=self.by_name[self.latest].tag
        original=self.payloads[tag]
        self.payloads[tag]+=b'drift'
        with self.assertRaises(ValueError):self.check(result)
        self.payloads[tag]=original
        (self.receipt.folder/'part-001.zip').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.check(result)
        self.assertEqual(self.disk(),self.original)

    def test_late_drift(self):
        calls=[]
        def mutate(url,params,obj):
            if url.endswith('/about'):
                calls.append(url)
                if len(calls)==4:self.install(self.first)
        self.hook=mutate
        with self.assertRaises(ValueError):self.review()
        self.assertEqual(len(calls),4)
        self.assertEqual((self.cache/self.first).read_bytes(),self.payloads[self.by_name[self.first].tag])
        self.hook=lambda *args:None
        result=self.review()
        self.db.remember_account('different')
        with self.assertRaises(ValueError):self.check(result)

    def apply(self,approved,consent=lambda p:True,guard=lambda:True):
        return plan.import_history(self.db,self.view,self.link,approved,self.child,consent=consent,guard=guard)

    def test_apply_and_repeat(self):
        fresh=self.review()
        for answer in (False,1,None):
            with self.assertRaises(ValueError):self.apply(fresh,lambda p:answer)
        self.assertEqual(self.disk(),self.original)
        def consent(p):
            self.assertIs(p,fresh)
            self.games['B']['observe']=False
            self.db.save_games(self.games)
            self.after_peer=self.disk()
            return True
        result=self.apply(fresh,consent)
        self.assertTrue(result.recheck(self.db,self.view,self.link,self.child,guard=lambda:True))
        expected=self.after_peer.copy()
        for name in (self.first,self.child):
            expected[self.cache/name]=self.payloads[self.by_name[name].tag]
        self.assertEqual(self.disk(),expected)
        self.assertEqual(self.media,self.gets)
        with self.assertRaises(ValueError):self.apply(fresh)
        same=self.review()
        with patch.object(plan.archive,'_move',side_effect=AssertionError):
            self.assertEqual(self.apply(same).local,result.local)
        self.assertEqual(self.disk(),expected)
        (self.cache/self.child).write_bytes(b'changed')
        with self.assertRaises(ValueError):result.recheck(self.db,self.view,self.link,self.child,guard=lambda:True)

    def test_lost_ack(self):
        fresh=self.review()
        move=plan.archive._move
        def lost(src,dst):
            move(src,dst)
            raise OSError('lost ack')
        with patch.object(plan.archive,'_move',lost),self.assertRaises(OSError):self.apply(fresh)
        previous=self.cache/self.first
        self.assertEqual(previous.read_bytes(),self.payloads[self.by_name[self.first].tag])
        stamp=previous.stat()
        with self.assertRaises(ValueError):self.apply(fresh)
        prefix=self.review()
        self.assertEqual(prefix.status,'compatible')
        self.assertEqual(self.apply(prefix).approved.missing,(self.child,))
        self.assertEqual(stamp,previous.stat())

    def test_remote_before_publish(self):
        fresh=self.review()
        def drift(url,params,obj):
            if list(self.cache.glob('*.partial')) and url.endswith('/about'):
                obj['user']['permissionId']='other'
        self.hook=drift
        with self.assertRaises(ValueError):self.apply(fresh)
        self.assertFalse(list(self.cache.glob('*.zip')))
        partial,=self.cache.glob('*.partial')
        self.assertEqual(partial.read_bytes(),self.payloads[self.by_name[self.first].tag])
        self.hook=lambda *args:None
        self.apply(self.review())
        self.assertTrue(partial.exists())

    def test_reject(self):
        fresh=self.review()
        with self.assertRaises(ValueError):self.apply(fresh._replace(missing=()))
        def change(p):
            (p.receipt.folder/'part-000.zip').write_bytes(b'drift')
            return True
        with self.assertRaises(ValueError):self.apply(fresh,change)
        self.assertEqual(self.disk(),self.original)

    def test_collision(self):
        fresh=self.review()
        move=plan.archive._move
        def collide(src,dst):
            dst.write_bytes(b'foreign')
            move(src,dst)
        with patch.object(plan.archive,'_move',collide),self.assertRaises(OSError):self.apply(fresh)
        for status in ('conflict','divergent'):
            if status=='divergent':self.install(self.latest)
            bad=self.review()
            self.assertEqual(bad.status,status)
            with self.assertRaises(ValueError):self.apply(bad)
        self.assertEqual((self.cache/self.first).read_bytes(),b'foreign')

    def test_final_remote_drift(self):
        fresh=self.review()
        def drift(url,params,obj):
            if (self.cache/self.child).exists() and url.endswith('/about'):
                obj['user']['permissionId']='other'
        self.hook=drift
        with self.assertRaises(ValueError):self.apply(fresh)
        self.hook=lambda *args:None
        self.assertEqual(self.review().status,'existing')
        for name in (self.child,self.first):
            self.assertEqual((self.cache/name).read_bytes(),self.payloads[self.by_name[name].tag])

    def test_invalidated_during_copy(self):
        fresh=self.review()
        with self.assertRaises(ValueError):
            self.apply(fresh,guard=lambda:not list(self.cache.glob('*.partial')))
        partial,=self.cache.glob('*.partial')
        self.assertEqual(partial.stat().st_size,0)
        def peer(p):
            self.db.remember_account('other')
            return True
        with self.assertRaises(ValueError):self.apply(fresh,peer)
        self.assertEqual(list(self.cache.iterdir()),[partial])
