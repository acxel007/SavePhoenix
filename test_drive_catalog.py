"""Private root discovery, synthetic PC1 export and independent SQLite PC2."""
import copy
import unittest
from unittest.mock import patch
import drive_folders as drive
import test_drive_review
from recovery_protocol import drive_catalog as catalog


class Discovery(unittest.TestCase):
    def setUp(self):
        test_drive_review.Review.setUp(self)
        self.entries=self.service.entries
        self.file=next(iter(self.service.payloads))
        self.games['Luna Deluxe']=self.games.pop('A')
        self.games['Luna Deluxe']['game_key']='f'*64
        self.db.save_games(self.games)

    def scan(self):
        return catalog.discover(self.db,self.link,guard=lambda:True)

    def test_different_title_then_no_games(self):
        def disk():
            return {p:p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        before=disk()
        remote=copy.deepcopy(self.service.payloads)
        result=self.scan()
        entry,=result.libraries
        self.assertEqual(entry.folder,self.parent)
        self.assertEqual(entry.game_key,'a'*64)
        self.assertEqual(len(entry.versions),3)
        self.assertTrue(any('pageToken' in params for _,params in self.requests))
        self.assertEqual(result.recheck(self.db,self.link,guard=lambda:True),result)
        self.assertEqual(before,disk())
        self.assertEqual(remote,self.service.payloads)
        self.db.save_games({})
        self.assertEqual(self.scan(),result)
        with self.assertRaises(ValueError):
            result.recheck(self.db,(object(),self.link[1]),guard=lambda:True)

    def test_root_pages(self):
        for digit in 'bc':
            key=digit*64
            self.service.folder(digit,'SavePhoenix '+key[:16],'root1',
                                       {'sp_game':drive._scope('owner','root1',key)})
            self.entries[digit+'1']=dict(self.entries[self.file],id=digit+'1',parents=[digit],appProperties={'pg':key})
            self.service.payloads[digit+'1']=self.service.payloads[self.file]
        self.assertEqual({v.game_key for v in self.scan().libraries},{x*64 for x in 'abc'})

    def test_empty_root(self):
        self.entries[self.parent]['trashed']=True
        self.assertEqual(self.scan().libraries,())

    def test_bad_metadata(self):
        for tag,field,value in [('root1','shared',True),('root1','name','other'),
                (self.parent,'mimeType','text/plain'),(self.parent,'name','../Luna'),
                (self.parent,'appProperties',{}),(self.file,'ownedByMe',False),
                (self.file,'appProperties',{'pg':'b'*64}),(self.file,'id',self.parent),
                (self.file,'name','../bad'),(self.file,'parents',[self.parent,'other'])]:
            def change(url,params,data):
                if url.endswith('/'+tag):data[field]=value
            self.hook=change
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.scan()

    def test_duplicate(self):
        for tag in (self.parent,self.file):
            with self.subTest(tag=tag),patch.dict(self.entries,{'other':dict(self.entries[tag],id='other')}):
                self.service.payloads['other']=self.service.payloads[self.file]
                with self.assertRaises(ValueError):self.scan()

    def test_account_and_guard(self):
        with self.assertRaises(ValueError):catalog.discover(self.db,self.link,guard=lambda:1)
        with patch.object(self.service,'account','other'),self.assertRaises(ValueError):self.scan()
        self.hook=lambda url,p,v:self.db.remember_account('other')
        with self.assertRaises(ValueError):self.scan()

    def test_id_drift_and_stale(self):
        result=self.scan()
        def change(url,params,data):
            if url.endswith('/'+self.file):data['id']='other'
        self.hook=change
        with self.assertRaises(ValueError):self.scan()
        self.hook=lambda *args:None
        self.service.payloads[self.file]+=b'changed'
        with self.assertRaises(ValueError):result.recheck(self.db,self.link,guard=lambda:True)
        self.db.save_root('owner','different','SavePhoenix')
        with self.assertRaises((KeyError,ValueError)):result.recheck(self.db,self.link,guard=lambda:True)

    def test_late_page_change(self):
        def change(url,params,data):
            if 'pageToken' in params:self.service.payloads[self.file]+=b'late'
        self.hook=change
        with self.assertRaises(ValueError):self.scan()

    def test_repeated_page(self):
        def repeat(url,params,data):
            if url==drive.FILES:data['nextPageToken']='0'
        self.hook=repeat
        with self.assertRaises(ValueError):self.scan()
