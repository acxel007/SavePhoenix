"""Offline Drive v3 requests and synthetic local R2 backups."""
import hashlib
from unittest.mock import patch
import unittest

import drive_folders as drive
import nube
import test_drive_folders as fake
import test_local_backup as backups
from recovery_protocol import drive_export as export, operations


class Service(fake.Drive):
    account='owner'
    count=0
    lose=None
    stale=False

    def get(self,url,params,timeout,stream=False):
        if url.endswith('/about'):return fake.Reply({'user':{'permissionId':self.account}})
        if url.endswith('/generateIds'):
            self.count+=1
            return fake.Reply({'ids':['new'+str(self.count)]})
        if self.stale and url==drive.FILES:return fake.Reply({'files':[]})
        for tag,row in self.entries.items():
            row.update(ownedByMe=True,shared=False)
            if tag in self.payloads:
                data=self.payloads[tag]
                row.update(sha256Checksum=hashlib.sha256(data).hexdigest(),size=str(len(data)))
        return super().get(url,params,timeout,stream)

    def post(self,url,params,timeout,json=None,data=None,headers=None):
        if data:
            meta=self._json(data.getvalue().split(b'\r\n\r\n',1)[1].split(b'\r\n')[0])
        else:meta=json
        if 'id' not in meta:return super().post(url,params,timeout,json,data,headers)
        tag=meta['id']
        if tag in self.entries:raise FileExistsError(tag)
        reply=super().post(url,params,timeout,json,data,headers)
        old=reply.value['id']
        self.entries[tag]=self.entries.pop(old)
        reply.value['id']=tag
        if old in self.payloads:self.payloads[tag]=self.payloads.pop(old)
        if self.lose==url:
            self.lose=None
            raise OSError('lost ACK')
        return reply


class DriveExport(unittest.TestCase):
    fixture=backups.LocalBackup.fixture
    setup_store=backups.LocalBackup.setup_store
    run_backup=backups.LocalBackup.run_backup

    def setUp(self):
        self.setup_store()
        self.run_backup()
        self.db.save_root('owner','root1','SavePhoenix')
        self.service=Service()
        self.connection=(self.service,dict(permissionId='owner'))
        drive.create_root(self.connection,'SavePhoenix',default=True)
        self.service.entries['root1']=self.service.entries.pop('created_0')
        self.service.entries['root1']['id']='root1'
        self.rows=self.db.load_games()
        self.view=operations.inspect(self.db,'A')
        self.originals={p:p.read_bytes() for p in [*self.files,*self.cache.iterdir()]}

    def send(self,guard=lambda:True):
        return export.export_history(self.db,self.view,self.connection,guard=guard)

    def tearDown(self):
        for path,data in self.originals.items():self.assertEqual(path.read_bytes(),data)

    def test_upload(self):
        with self.assertRaises(ValueError):drive.sync(self.connection,self.rows['A'])
        with patch.object(export.c.app,'local_files',side_effect=AssertionError('live read')):
            folder,n,k=self.send()
            self.assertEqual((n,k),(3,0))
            self.assertEqual(self.send(),(folder,0,3))
        self.assertEqual(self.db.load_games(),self.rows)
        self.assertEqual({self.service.entries[i]['name']:data for i,data in self.service.payloads.items()},
                         {p.name:data for p,data in self.originals.items() if p.parent==self.cache})
        self.assertNotIn(str(self.home),str(self.service.entries))

    def test_lost_ack(self):
        for url in (drive.FILES,nube.UPLOAD):
            self.service.lose=url
            with self.assertRaises(OSError):self.send()
            self.service.stale=True
            with self.assertRaises(FileExistsError):self.send()
            self.service.stale=False
        self.assertEqual(self.send()[1:],(2,1))
        self.assertEqual(len(self.service.entries),5)

    def test_conflict(self):
        self.send()
        tag=next(iter(self.service.payloads))
        row=self.service.entries[tag]
        row['appProperties']['pg']='b'*64
        with self.assertRaises(ValueError):self.send()
        row['appProperties']['pg']='a'*64
        self.service.payloads[tag]=b'corrupted'
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(len(self.service.payloads),3)
        self.assertEqual(self.service.payloads[tag],b'corrupted')

    def test_identity(self):
        self.service.account='other'
        with self.assertRaises(ValueError):self.send()
        self.service.account='owner'
        with self.assertRaises(ValueError):self.send(lambda:1)
        self.db.remember_account('other')
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(len(self.service.entries),1)

    def test_peer(self):
        rows=self.db.load_games()
        rows['B']['device']='changed'
        self.db.save_games(rows)
        self.assertEqual(self.send()[1:],(3,0))
        self.assertEqual(self.db.load_games(),rows)

    def test_account_after_post(self):
        original=self.service.post
        def switch(url,**kwargs):
            response=original(url,**kwargs)
            if url==nube.UPLOAD:self.db.remember_account('other')
            return response
        with patch.object(self.service,'post',switch),self.assertRaises(ValueError):self.send()
        self.assertEqual(len(self.service.payloads),1)
        self.assertEqual(self.db.load_games(),self.rows)

    def test_usb_and_local_corruption(self):
        usb=self.home/'USB'
        usb.mkdir()
        export.portable.export_history(self.db,self.view,usb,export.portable.destination(usb),
                                       'Luna',guard=lambda:True)
        before={p:p.read_bytes() for p in usb.rglob('*') if p.is_file()}
        self.send()
        self.assertEqual(before,{p:p.read_bytes() for p in usb.rglob('*') if p.is_file()})
        path=next(self.cache.glob('*.zip'))
        path.write_bytes(b'bad')
        self.originals[path]=b'bad'
        with self.assertRaises(export.zipfile.BadZipFile):self.send()
        self.assertEqual(len(self.service.payloads),3)

    def test_last_page_drift(self):
        parent,_,_=self.send()
        service=self.service
        tag=next(iter(service.payloads))
        get=service.get
        pages=[]
        def change(url,params,**kw):
            reply=get(url,params,**kw)
            if url==drive.FILES and params.get('pageToken'):
                pages.append(params['pageToken'])
                if len(pages)==2:
                    service.payloads[tag]=b'x'*len(service.payloads[tag])
            return reply
        with patch.object(service,'get',change),patch.object(service,'post') as post:
            with self.assertRaises(ValueError):self.send()
            self.assertEqual(len(pages),2)
            post.assert_not_called()
        self.assertEqual(service.entries[tag]['parents'],[parent])

    def test_exact_readback(self):
        parent,_,_=self.send()
        service=self.service
        tag=next(iter(service.payloads))
        get=service.get
        for target,field,value in ((tag,'id','wrong'),(tag,'parents',['other']),(tag,'ownedByMe',False),
                                   (tag,'sha256Checksum','0'*64),(tag,'shared',True),(tag,'trashed',True),
                                   (tag,'name','other'),(tag,'appProperties',{}),(tag,'size','1'),
                                   (parent,'parents',['wrong']),(parent,'shared',True)):
            def drift(url,params,**kw):
                reply=get(url,params,**kw)
                if url==drive.FILES+'/'+target:
                    self.assertNotIn('alt',params)
                    reply.value={**reply.value,field:value}
                return reply
            with self.subTest(field=field,target=target),patch.object(service,'get',drift),patch.object(service,'post') as post:
                with self.assertRaises(ValueError):self.send()
                post.assert_not_called()


class Resumable(Service):
    fault=None

    def __init__(self):
        super().__init__()
        self.attempts=[]
        self.ranges=[]

    def post(self,url,params,timeout,json=None,data=None,headers=None,allow_redirects=True):
        if params.get('uploadType')!='resumable':
            return super().post(url,params,timeout,json,data,headers)
        assert url==nube.UPLOAD and not allow_redirects
        self.meta=self._json(data)
        self.total=int(headers['X-Upload-Content-Length'])
        self.body=bytearray()
        self.attempts.append(self.meta['id'])
        self.url=nube.UPLOAD+'?uploadType=resumable&upload_id=test'+str(len(self.attempts))
        reply=fake.Reply()
        reply.status_code=200
        reply.headers={'Location':self.url if self.fault!='url' else self.url.replace('.com/', '.com.invalid/')}
        return reply

    def put(self,url,data,headers,timeout,allow_redirects):
        assert url==self.url and not allow_redirects
        start=len(self.body)
        end=start+len(data)
        assert headers['Content-Range']==f'bytes {start}-{end-1}/{self.total}'
        assert len(data)<=4*1024*1024 and (end==self.total or len(data)%262144==0)
        self.ranges.append((start,end))
        reply=fake.Reply()
        if self.fault=='expired':
            reply.status_code=404
            return reply
        if self.fault=='partial' and not start:data=data[:262144]
        self.body.extend(data)
        if len(self.body)<self.total:
            reply.status_code=308
            reply.headers={'Range':f'bytes=0-{len(self.body)-1}'}
            if self.fault=='range':reply.headers['Range']=f'bytes=0-{end}'
            if callable(self.fault):self.fault()
            return reply
        m=self.meta
        assert m['id'] not in self.entries
        reply.value=self.archive(m['id'],m['name'],bytes(self.body),m['appProperties']['pg'],m['parents'][0])
        if self.fault=='ack':raise OSError(self.url)
        reply.status_code=201
        return reply


class LargeExport(unittest.TestCase):
    fixture=DriveExport.fixture
    setup_store=DriveExport.setup_store
    run_backup=DriveExport.run_backup
    send=DriveExport.send

    def setUp(self):
        import random
        DriveExport.setUp(self)
        self.files[0].write_bytes(random.Random(3).randbytes(6000000))
        self.run_backup()
        self.view=operations.inspect(self.db,'A')
        self.large=self.cache/self.db.load_games()['A']['id']
        self.assertGreater(self.large.stat().st_size,5_000_000)
        service=Resumable()
        service.entries=self.service.entries
        self.service=service
        self.connection=(service,dict(permissionId='owner'))

    def test_partial_and_peer(self):
        rows=self.db.load_games()
        rows['B']['device']='changed'
        self.db.save_games(rows)
        self.service.fault='partial'
        self.assertEqual(self.send()[1:],(4,0))
        self.assertEqual(self.service.ranges[1][0],262144)
        tag,=self.service.attempts
        self.assertEqual(self.service.payloads[tag],self.large.read_bytes())
        self.assertEqual(self.db.load_games(),rows)
        self.assertEqual(self.send()[1:],(0,4))
        self.assertEqual(self.service.attempts,[tag])

    def test_restart(self):
        for fault in ('url','expired','range','ack'):
            self.service.fault=fault
            with self.assertRaises(OSError) as err:self.send()
            self.assertNotIn('upload_id',str(err.exception))
            if fault=='url':self.assertFalse(self.service.ranges)
        self.assertEqual(len(set(self.service.attempts)),1)
        self.assertEqual(self.send()[1:],(0,4))
        self.assertEqual(len(self.service.attempts),4)

    def test_drift(self):
        self.service.fault=lambda:setattr(self.service,'account','other')
        with self.assertRaises(ValueError):self.send()
        self.service.account='owner'
        self.service.fault=lambda:self.large.touch()
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(len(self.service.ranges),2)
        self.assertEqual(len(self.service.payloads),3)
