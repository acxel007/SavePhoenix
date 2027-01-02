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


class CatalogDownload(unittest.TestCase):
    """A new PC with unrelated local title/key and existing live progress."""
    scan=Download.scan
    disk=Download.disk

    def setUp(self):
        Download.setUp(self)
        self.name='Luna Deluxe'
        self.game=self.games.pop('A')
        self.game.update(game_name=self.name,game_key='f'*64,game_id='f'*64)
        self.games[self.name]=self.game
        self.db.save_games(self.games)
        self.prepare()
        self.original=self.disk()

    def prepare(self):
        from recovery_protocol import drive_catalog, drive_eligibility, operations
        catalog=drive_catalog.discover(self.db,self.link,guard=lambda:True)
        library,=catalog.libraries
        selected,=(v for v in library.versions if v.name==self.child)
        self.view=operations.inspect(self.db,self.name)
        self.plan=drive_eligibility.plan(self.db,self.view,self.link,catalog,library,selected,guard=lambda:True)

    def fetch(self,guard=lambda:True):
        return stage.download_catalog(self.db,self.plan,self.link,guard=guard)

    def test_distinct_keys(self):
        from recovery_protocol import drive_plan
        result=self.fetch()
        self.assertEqual(result.plan.local_key,'f'*64)
        self.assertEqual(result.plan.library.game_key,'a'*64)
        self.assertTrue(result.recheck(self.db,self.link,guard=lambda:True))
        self.assertEqual(self.media,[self.by_name[n].tag for n in (self.child,self.first)])
        self.assertEqual(result.parts[0].parents,(self.first,))
        for i,p in enumerate(result.parts):
            self.assertEqual(stage._path(result.folder,i).read_bytes(),self.payloads[p.version.tag])
        with self.assertRaises(ValueError):
            drive_plan.review(self.db,self.view,self.link,result,self.child,guard=lambda:True)
        self.assertEqual(self.disk(),self.original)
        self.assertEqual(self.db.load_games(),self.games)
        self.games['B']['device']='peer'
        self.db.save_games(self.games)
        self.assertTrue(result.recheck(self.db,self.link,guard=lambda:True))
        stage._path(result.folder,1).write_bytes(b'changed')
        with self.assertRaises(ValueError):result.recheck(self.db,self.link,guard=lambda:True)

    def test_before_media(self):
        with self.assertRaises(ValueError):self.fetch(lambda:1)
        with self.assertRaises(ValueError):
            stage.download_catalog(self.db,self.plan._replace(version=self.by_name[self.latest]),
                                   self.link,guard=lambda:True)
        with self.assertRaises(ValueError):
            stage.download_catalog(self.db,self.plan,(object(),self.link[1]),guard=lambda:True)
        self.payloads[self.by_name[self.first].tag]+=b'changed'
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[])
        self.assertEqual(self.disk(),self.original)

    def test_ineligible_during_media(self):
        path=Path(self.game['cloud'])/'peer'
        self.change=lambda reply:path.write_bytes(b'peer')
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[self.by_name[self.child].tag])
        self.assertEqual(path.read_bytes(),b'peer')
        self.assertFalse(list(self.home.glob('.savephoenix-download-*/*')))

    def test_owner_during_media(self):
        self.change=lambda reply:self.db.remember_account('other')
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[self.by_name[self.child].tag])
        self.assertFalse(list(self.home.glob('.savephoenix-download-*/*')))

    def test_wrong_manifest(self):
        tag=self.by_name[self.child].tag
        original=self.payloads[tag]
        for fields in (dict(game_key=self.game['game_key']),dict(layout=['wrong']),dict(parent=self.child)):
            buf=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(original)) as src,zipfile.ZipFile(buf,'w') as dst:
                for name in src.namelist():
                    data=src.read(name)
                    if name=='index.json':
                        index=json.loads(data)
                        index.update(fields)
                        data=json.dumps(index).encode()
                    dst.writestr(name,data)
            self.payloads[tag]=buf.getvalue()
            self.prepare()
            with self.subTest(fields=fields),self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.disk(),self.original)

    def test_remote_drift_before_ancestor(self):
        def drift(reply):
            self.service.entries[self.parent]['name']='other'
        self.change=drift
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[self.by_name[self.child].tag])
        self.assertEqual(self.disk(),self.original)

    def test_media_and_limits(self):
        with patch.object(stage,'_COUNT',1),self.assertRaises(ValueError):self.fetch()
        self.change=lambda reply:setattr(reply,'blob',b'x'+reply.blob[1:])
        with self.assertRaises(ValueError):self.fetch()
        self.assertEqual(self.media,[self.by_name[self.child].tag]*2)
        self.assertEqual(self.disk(),self.original)

    def test_final_files_context(self):
        original=stage.Receipt._files
        for mode in ('issue','recheck'):
            for case in ('account','profile','cache','guard','peer'):
                with self.subTest(mode=mode,case=case):
                    fixture=CatalogDownload()
                    self.addCleanup(fixture.doCleanups)
                    fixture.setUp()
                    if mode=='recheck':receipt=fixture.fetch()
                    calls=0
                    active=True
                    def files(chain):
                        nonlocal calls,active
                        calls+=1
                        if calls==2:  # after final remote selection
                            if case=='account':fixture.db.remember_account('other')
                            elif case=='cache':(Path(fixture.game['cloud'])/'peer').write_bytes(b'new')
                            elif case=='guard':active=False
                            else:
                                fixture.games['B' if case=='peer' else fixture.name]['device']='peer'
                                fixture.db.save_games(fixture.games)
                        original(chain)
                    def run():
                        if mode=='issue':return fixture.fetch(lambda:active)
                        return receipt.recheck(fixture.db,fixture.link,guard=lambda:active)
                    with patch.object(stage.Receipt,'_files',files):
                        if case=='peer':self.assertTrue(run())
                        else:self.assertRaises(ValueError,run)
                    self.assertEqual(calls,2)
                    self.assertEqual(fixture.db.load_games(),fixture.games)
