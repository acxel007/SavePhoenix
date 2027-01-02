"""Synthetic Drive media and separate PC2 store only."""
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import test_drive_review as fixtures
import test_drive_folders as fake
from recovery_protocol import drive_stage as stage


class Download(unittest.TestCase):
    scan=fixtures.Review.scan

    def setUp(self):
        fixtures.Review.setUp(self)
        self.media=[]
        self.payloads=self.service.payloads
        metadata=self.service.get
        def get(url,params,timeout,stream,allow_redirects):
            if params!={'alt':'media'}:return metadata(url,params,timeout,stream,allow_redirects)
            self.assertTrue(stream)
            self.assertFalse(allow_redirects)
            tag=url.removeprefix(stage.drive.FILES+'/')
            self.media.append(tag)
            reply=fake.Reply(blob=self.payloads[tag])
            reply.status_code=200
            self.change(reply)
            return reply
        self.service.get=get
        self.change=lambda reply:None
        self.inv=self.scan()
        self.by_name={v.name:v for v in self.inv.versions}
        self.parents={}
        for name,v in self.by_name.items():
            with zipfile.ZipFile(io.BytesIO(self.payloads[v.tag])) as z:
                index=json.loads(z.read('index.json'))
                self.parents[name]=index.get('parent')
        self.first=next(k for k,v in self.parents.items() if not v)
        self.child=next(k for k,v in self.parents.items() if v==self.first)
        self.latest=next(k for k,v in self.parents.items() if v==self.child)
        self.original=self.disk()

    def disk(self):
        return {p:p.read_bytes() for p in self.home.rglob('*') if p.is_file()
                and not any(s.startswith('.savephoenix-') for s in p.parts)}

    def tearDown(self):
        self.assertEqual(self.disk(),self.original)

    def fetch(self,name=None,guard=lambda:True):
        return stage.download(self.db,self.inv,self.link,name or self.child,guard=guard)

    def test_chain(self):
        result=self.fetch()
        self.assertEqual(self.media,[self.by_name[n].tag for n in (self.child,self.first)])
        self.assertTrue(result.recheck(self.db,guard=lambda:True))
        self.assertEqual({p.name for p in result.folder.iterdir()},{'part-000.zip','part-001.zip'})
        for i,item in enumerate(result.parts):
            self.assertEqual(stage._path(result.folder,i).read_bytes(),self.payloads[item.version.tag])
        second=self.fetch(self.latest)
        self.assertEqual(len(second.parts),3)
        self.assertNotEqual(result.folder,second.folder)
        with self.assertRaises(AttributeError):result.selected=self.first
        stage._path(result.folder,1).write_bytes(b'changed')
        with self.assertRaises(ValueError):result.recheck(self.db,guard=lambda:True)

    def test_before_media(self):
        with self.assertRaises(ValueError):self.fetch('../other')
        with self.assertRaises(ValueError):self.fetch(guard=lambda:1)
        with self.assertRaises(ValueError):
            stage.download(self.db,self.inv,(object(),self.link[1]),self.first,guard=lambda:True)
        with patch.object(stage,'_FILE',1),self.assertRaises(ValueError):self.fetch()
        with patch.object(stage.shutil,'disk_usage',return_value=SimpleNamespace(free=0)),self.assertRaises(ValueError):self.fetch()
        self.payloads[self.by_name[self.latest].tag]+=b'changed'
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[])

    def test_limits(self):
        for attr,value in [('_COUNT',1),('_TOTAL',self.by_name[self.child].size)]:
            self.media.clear()
            with patch.object(stage,attr,value),self.assertRaises(ValueError):self.fetch()
            self.assertEqual(self.media,[self.by_name[self.child].tag])

    def test_media(self):
        for fn in (lambda r:r.blob[:-1],lambda r:r.blob+b'x',lambda r:b'x'+r.blob[1:]):
            self.change=lambda r:setattr(r,'blob',fn(r))
            with self.assertRaises(ValueError):self.fetch()
        self.change=lambda r:setattr(r,'status_code',302)
        with self.assertRaises(ValueError):self.fetch()
        def cut(chunk):
            yield b'P'
            raise OSError('disconnect')
        self.change=lambda r:setattr(r,'iter_content',cut)
        with self.assertRaises(OSError):self.fetch()
        self.assertTrue(all(tag==self.by_name[self.child].tag for tag in self.media))

    def test_cancel_and_account(self):
        with self.assertRaises(ValueError):self.fetch(guard=lambda:not self.media)
        self.change=lambda r:self.link[1].update(permissionId='other')
        with self.assertRaises(ValueError):self.fetch()
        self.assertFalse(list(self.home.glob('.savephoenix-download-*/*')))

    def test_final_metadata(self):
        def drift(reply):
            self.payloads[self.by_name[self.first].tag]+=b'changed'
        self.change=drift
        with self.assertRaises(ValueError):self.fetch(self.first)
        self.assertEqual(len(self.media),1)

    def test_directory(self):
        foreign=self.home/'B-cache'
        def swap(reply):
            folder,=self.home.glob('.savephoenix-download-*')
            folder.rename(self.home/'.savephoenix-old')
            folder.symlink_to(foreign,target_is_directory=True)
        self.change=swap
        with self.assertRaises((ValueError,OSError)):self.fetch()
        self.assertEqual(list(foreign.iterdir()),[])

    def test_invalid_pg_with_valid_remote_digest(self):
        tag=self.by_name[self.first].tag
        original=self.payloads[tag]
        for parents in ([self.first],[self.child],[self.child,self.child],['PG-missing.zip'],None):
            buf=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(original)) as src,zipfile.ZipFile(buf,'w') as dst:
                for name in src.namelist():
                    data=src.read(name)
                    if name=='index.json' and parents:
                        index=json.loads(data)
                        index.update(parent=parents[0],parents=parents)
                        data=json.dumps(index).encode()
                    elif name!='index.json' and not parents:
                        data+=b'bad'
                    dst.writestr(name,data)
            self.payloads[tag]=buf.getvalue()
            self.inv=self.scan()
            with self.subTest(parents=parents),self.assertRaises(ValueError):self.fetch(self.first)

    def test_substitute_after_mkdir(self):
        destination=stage.portable.destination
        for anchored in (True,False):
            with self.subTest(anchored=anchored):
                self.media.clear()
                other=self.home/f'.savephoenix-foreign-{anchored}'
                other.mkdir()
                (other/'existing.txt').write_bytes(b'keep')
                swapped=[]
                def replace(path):
                    if path.name.startswith('.savephoenix-download-') and not swapped:
                        path.rename(self.home/f'.savephoenix-moved-{anchored}')
                        other.rename(path)
                        swapped.append(path)
                    return destination(path)
                with patch.object(stage.portable,'_ANCHORED',anchored),patch.object(
                        stage.portable,'destination',replace),self.assertRaises(ValueError):
                    self.fetch(self.first)
                folder,=swapped
                self.assertEqual({p.name:p.read_bytes() for p in folder.iterdir()},{'existing.txt':b'keep'})
                self.assertEqual(self.media,[])
        self.assertTrue(self.fetch(self.first).recheck(self.db,guard=lambda:True))

    def test_extra_before_media(self):
        usage=stage.shutil.disk_usage
        def extra(folder):
            (folder/'extra').write_bytes(b'keep')
            return usage(folder)
        with patch.object(stage.shutil,'disk_usage',extra),self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[])
        folder,=self.home.glob('.savephoenix-download-*')
        self.assertEqual([p.name for p in folder.iterdir()],['extra'])

    def test_extra_before_write(self):
        def inject(reply):
            if len(self.media)!=2:return
            def blocks(size):
                folder,=self.home.glob('.savephoenix-download-*')
                (folder/'extra').write_bytes(b'keep')
                yield reply.blob
            reply.iter_content=blocks
        self.change=inject
        with self.assertRaises(ValueError):self.fetch()
        folder,=self.home.glob('.savephoenix-download-*')
        self.assertEqual(stage._path(folder,0).read_bytes(),self.payloads[self.media[0]])
        self.assertEqual(stage._path(folder,1).read_bytes(),b'')
        self.assertEqual((folder/'extra').read_bytes(),b'keep')

    def test_link_open_part(self):
        def inject(reply):
            def blocks(size):
                folder,=self.home.glob('.savephoenix-download-*')
                stage.os.link(stage._path(folder,0),self.home/'.savephoenix-alias')
                yield reply.blob
            reply.iter_content=blocks
        self.change=inject
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual((self.home/'.savephoenix-alias').read_bytes(),b'')
