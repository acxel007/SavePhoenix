"""Synthetic PC1 export -> independent PC2 metadata review. No media calls."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from perfil_db import ProfileDB
import drive_folders as drive
import test_drive_export as exports
from recovery_protocol import drive_review as review, operations


class Review(unittest.TestCase):
    def setUp(self):
        source=exports.DriveExport()
        self.addCleanup(source.doCleanups)
        source.setUp()
        self.parent=source.send()[0]
        self.service=source.service
        self.link=source.connection
        home=source.home/'pc2'
        home.mkdir()
        self.db=ProfileDB(home/'local.db',home/'absent',device='pc2')
        self.db.remember_account('owner')
        self.db.save_root('owner','root1','SavePhoenix')
        self.games={}
        for name in ('A','B'):
            save,cache=home/name,home/(name+'-cache')
            save.mkdir()
            cache.mkdir()
            (save/'live').write_bytes(b'local progress')
            self.games[name]=dict(save=str(save),cloud=str(cache),game_key=name.lower()*64,mode='manual')
        self.db.save_games(self.games)
        self.view=operations.inspect(self.db,'A')
        self.home=home
        self.hook=lambda url,params,value:None
        self.requests=[]
        get=self.service.get
        def metadata(url,params,timeout,stream,allow_redirects):
            self.assertFalse(allow_redirects)
            self.assertTrue(stream)
            self.assertNotIn('alt',params)
            self.assertTrue(url.startswith(drive.FILES) or url.endswith('/about'))
            self.requests.append((url,params))
            reply=get(url,params,timeout)
            value=copy.deepcopy(reply.json())
            self.hook(url,params,value)
            reply.blob=json.dumps(value).encode()
            reply.status_code=200
            return reply
        self.service.get=metadata
        self.service.post=self.service.put=lambda *a,**k:self.fail('remote write')

    def scan(self,guard=lambda:True):
        return review.review(self.db,self.view,self.link,guard=guard)

    def test_roundtrip(self):
        def disk():return {p:p.read_bytes() for p in self.home.rglob('*') if p.is_file() and '.savephoenix-v2-locks' not in p.parts}
        initial=disk()
        with patch.object(review.c.app,'local_files',side_effect=AssertionError):
            result=self.scan()
            self.assertEqual(len(result.versions),3)
            self.assertTrue(any('pageToken' in params for _,params in self.requests))
            for v in result.versions:
                self.assertEqual(v.sha256,hashlib.sha256(self.service.payloads[v.tag]).hexdigest())
                self.assertIn(drive.FILES+'/'+v.tag,[url for url,_ in self.requests])
            with self.assertRaises(AttributeError):result.versions[0].tag='other'
            v=result.versions[0]
            self.assertEqual(result.select(self.db,self.link,v.name,guard=lambda:True),v)
            with self.assertRaises(ValueError):result.select(self.db,self.link,'../foreign',guard=lambda:True)
            other=review.review(self.db,operations.inspect(self.db,'B'),self.link,guard=lambda:True)
            self.assertEqual(other.versions,())
        self.assertEqual(initial,disk())

    def test_invalid(self):
        first=next(iter(self.service.payloads))
        for tag,field,value in [
            ('root1','shared',True),(self.parent,'name','fake'),(self.parent,'parents',['other']),
            (first,'id','../bad'),(first,'name','../bad.zip'),(first,'appProperties',{'pg':'b'*64}),
            (first,'sha256Checksum','bad'),(first,'size',str(16*1024**3+1)),(first,'size','01'),
            (first,'trashed',True),(first,'ownedByMe',1),(first,'parents',['other']),
            (first,'mimeType','application/vnd.google-apps.shortcut')]:
            def change(url,params,obj):
                if url.endswith('/'+tag):obj[field]=value
            self.hook=change
            with self.subTest(field=field),self.assertRaises(ValueError):self.scan()

    def test_drift(self):
        original=self.scan()
        selected=original.versions[0]
        self.service.payloads[selected.tag]+=b'changed'
        with self.assertRaises(ValueError):
            original.select(self.db,self.link,selected.name,guard=lambda:True)
        def late(url,params,obj):
            if 'pageToken' in params:self.service.payloads[selected.tag]+=b'late'
        self.hook=late
        with self.assertRaises(ValueError):self.scan()

    def test_context(self):
        for state in (1,False,None):
            with self.assertRaises(ValueError):self.scan(lambda:state)
        self.service.account='other'
        with self.assertRaises(ValueError):self.scan()
        self.service.account='owner'
        def change(url,params,obj):
            if 'pageToken' in params:self.db.remember_account('peer')
        self.hook=change
        with self.assertRaises(ValueError):self.scan()

    def test_pages(self):
        for invalid in ('incomplete','cycle','duplicate','offline'):
            def change(url,params,obj):
                if 'pageToken' in params:
                    if invalid=='offline':raise OSError()
                    if invalid=='cycle':obj['nextPageToken']=params['pageToken']
                    if invalid=='duplicate':obj['files']*=2
                    if invalid=='incomplete':obj['incompleteSearch']=True
            self.hook=change
            with self.subTest(invalid=invalid),self.assertRaises((ValueError,OSError)):self.scan()

    def test_invalid_on_both_list_and_get(self):
        tag=next(iter(self.service.payloads))
        for field,value in [('size','01'),('sha256Checksum','x'*64),('parents',['foreign']),
                            ('name','PG-20250231-120000-0123456789.zip'),('name','../file.zip'),
                            ('mimeType','text/html'),('shared',True),('appProperties',{'pg':'b'*64})]:
            def change(url,params,obj):
                for row in obj.get('files',[obj]):
                    if row.get('id')==tag:row[field]=value
            self.hook=change
            with self.subTest(field=field),self.assertRaises(ValueError):self.scan()

    def test_root_and_cancellation(self):
        def cancel():return len(self.requests)<4
        with self.assertRaises(ValueError):self.scan(cancel)
        saved=self.scan()
        self.db.save_root('owner','other','SavePhoenix')
        with self.assertRaises(ValueError):saved.select(self.db,self.link,saved.versions[0].name,guard=lambda:True)
