"""Synthetic SQLite stores and ordinary folders, no removable device required."""
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import test_local_backup as fixtures
from recovery_protocol import portable as p


class PortableHistory(unittest.TestCase):
    fixture=fixtures.LocalBackup.fixture
    setup_store=fixtures.LocalBackup.setup_store
    run_backup=fixtures.LocalBackup.run_backup

    def setUp(self):
        self.setup_store()
        self.run_backup()
        self.folder=self.home/'USB'
        self.folder.mkdir()
        self.originals={x:x.read_bytes() for x in self.cache.iterdir()}

    def export(self,name='A',alias='Luna',guard=lambda:True):
        return p.export_history(self.db,p.operations.inspect(self.db,name),self.folder,
                                  p.destination(self.folder),alias,guard=guard)

    def test_incremental(self):
        rows=self.db.load_games()
        self.files[0].write_text('newer')
        game,count,existing=self.export()
        self.assertEqual((count,existing),(3,0))
        self.assertEqual(game.parents[1],self.folder/'SavePhoenix')
        snapshots={}
        for src,data in self.originals.items():
            base=game/src.stem
            self.assertEqual((base/src.name).read_bytes(),data)
            meta=(base/'version.json').read_text()
            self.assertNotIn(str(self.home),meta)
            self.assertEqual(json.loads(meta)['version'],src.name)
            snapshots.update({f:p.registry._stamp(f) for f in base.iterdir()})
        self.assertEqual(self.export(),(game,0,3))
        self.assertEqual(self.db.load_games(),rows)
        self.assertEqual(self.files[0].read_text(),'newer')
        self.run_backup()
        self.assertEqual(self.export(),(game,1,3))
        self.assertEqual({f:p.registry._stamp(f) for f in snapshots},snapshots)

    def test_other(self):
        game=self.export()[0]
        self.assertNotEqual(self.export(alias='Sol')[0].parent,game.parent)
        rows=self.db.load_games()
        other=rows['B']
        other.update(game_key='b'*64,mode='manual')
        for key in ('cloud','save'):Path(other[key]).mkdir()
        (Path(other['save'])/'level').write_text('B')
        self.db.save_games(rows)
        self.run_backup('B')
        target,n,kept=self.export('B')
        self.assertEqual((n,kept,target.parent),(1,0,game.parent))
        self.assertNotEqual(game,target)
        self.assertEqual(self.export(),(game,0,3))

    def test_corruption(self):
        game=self.export()[0]
        folder=next(game.iterdir())
        for file in folder.iterdir():
            original=file.read_bytes()
            bad=bytes([original[0]^1])+original[1:]
            file.write_bytes(bad)
            with self.assertRaises(ValueError):self.export()
            self.assertEqual(file.read_bytes(),bad)
            file.write_bytes(original)
        next(iter(self.originals)).write_bytes(b'corrupt')
        with self.assertRaises((ValueError,p.c.app.zipfile.BadZipFile)):self.export()

    def test_space_and_interruption(self):
        with patch.object(p.shutil,'disk_usage') as usage:
            usage.return_value.free=0
            with self.assertRaises(OSError):self.export()
        with patch.object(p.archive,'_move',side_effect=OSError),self.assertRaises(OSError):self.export()
        partial=next(self.folder.rglob('*.partial'))
        with self.assertRaises(ValueError):self.export()
        self.assertTrue(partial.is_dir())
        self.assertEqual({x:x.read_bytes() for x in self.cache.iterdir()},self.originals)

    def test_collision(self):
        move=p.archive._move
        def collision(src,dst):
            dst.mkdir()
            (dst/'keep').write_text('foreign')
            move(src,dst)
        with patch.object(p.archive,'_move',collision),self.assertRaises(OSError):self.export()
        self.assertEqual(next(self.folder.rglob('keep')).read_text(),'foreign')

    def test_destination(self):
        original=p.destination(self.folder)
        view=p.operations.inspect(self.db,'A')
        self.folder.rename(self.home/'lost')
        self.folder.mkdir()
        with self.assertRaises(ValueError):p.export_history(self.db,view,self.folder,original,'Luna',guard=lambda:True)
        for path in (self.cache,self.files[0].parent):
            self.folder=path
            with self.assertRaises((ValueError,PermissionError)):self.export()
            self.assertFalse((path/'SavePhoenix').exists())

    def test_loss_after_publication(self):
        move=p.archive._move
        def lost(src,dst):
            move(src,dst)
            raise OSError('disconnected')
        with patch.object(p.archive,'_move',lost),self.assertRaises(OSError):self.export()
        first=next(self.folder.rglob('*.zip'))
        stamp=p.registry._stamp(first)
        self.assertEqual(self.export()[1:],(2,1))
        self.assertEqual(p.registry._stamp(first),stamp)

    def test_destination_becomes_another_save(self):
        def change():
            if list(self.folder.rglob('*.partial')):
                games=self.db.load_games()
                games['B']['save']=str(self.folder)
                self.db.save_games(games)
            return True
        with self.assertRaises((PermissionError,ValueError)):self.export(guard=change)
        self.assertFalse(list(self.folder.rglob('PG-*/*.zip')))

    def test_reserved_and_cancel(self):
        with self.assertRaises(ValueError):self.export(guard=lambda:1)
        with self.assertRaises(ValueError):self.export(guard=lambda:not list(self.folder.rglob('*.partial')))
        self.assertFalse(list(self.folder.rglob('PG-*/*.zip')))
        self.files[0].write_text('changed')
        with patch.object(p.b,'_write',side_effect=OSError),self.assertRaises(OSError):self.run_backup()
        self.folder=self.home/'alternative'
        self.folder.mkdir()
        with self.assertRaises(ValueError):self.export()
        self.assertFalse(list(self.folder.iterdir()))

    def test_swap_without_dir_fd(self):
        with patch.object(p,'_ANCHORED',False):
            self.test_swap_before_create()

    def test_swap_before_create(self):
        import os
        original,create=Path.open,os.open
        for suffix in ('.zip','.json'):
            with self.subTest(suffix=suffix):
                self.folder=self.home/('target'+suffix)
                self.folder.mkdir()
                replaced=[]
                def swap():
                    temp=next(self.folder.rglob('*.partial'))
                    temp.rename(self.home/('saved'+suffix))
                    temp.mkdir()
                    replaced.append(temp)
                def intercept(path,mode='r',*args,**kw):
                    if mode=='xb' and path.suffix==suffix:swap()
                    return original(path,mode,*args,**kw)
                def anchored(path,flags,*args,**kw):
                    if flags & os.O_CREAT and Path(path).suffix==suffix:swap()
                    return create(path,flags,*args,**kw)
                with patch.object(Path,'open',intercept),patch.object(os,'open',anchored):
                    with self.assertRaises((ValueError,OSError)):self.export()
                self.assertEqual(len(replaced),1)
                self.assertEqual(sum(p.stat().st_size for p in replaced[0].iterdir()),0)
                self.assertEqual({x:x.read_bytes() for x in self.cache.iterdir()},self.originals)

    def test_usb_root(self):
        from pathlib import PureWindowsPath
        with (patch.object(p,'Path',PureWindowsPath),
              patch.object(p,'usb_volume',return_value=False) as usb,
              patch.object(p.c,'physical_path',return_value=((1,2),)),
              patch.object(PureWindowsPath,'is_dir',create=True,return_value=True)):
            with self.assertRaises(ValueError):p.destination('E:/')
            usb.return_value=True
            self.assertEqual(p.destination('E:/'),((1,2),))
        with (patch.object(p,'_volume_root',side_effect=lambda x:x==self.folder),
              patch.object(p,'usb_volume',return_value=True)):
            games=self.db.load_games()
            old=games['B']['save']
            games['B']['save']=str(self.folder/'SavePhoenix'/'other')
            self.db.save_games(games)
            with self.assertRaises((ValueError,PermissionError)):self.export()
            self.assertFalse((self.folder/'SavePhoenix').exists())
            games['B']['save']=old
            self.db.save_games(games)
            self.assertEqual(self.export()[1:],(3,0))
            self.assertTrue((self.folder/'SavePhoenix').is_dir())
            self.assertEqual(self.export()[1:],(0,3))

    def test_review_pc2(self):
        from perfil_db import ProfileDB
        game=self.export()[0]
        db=ProfileDB(self.home/'second.db',self.home/'none')
        live=self.home/'live2'
        cache=self.home/'cache2'
        live.mkdir()
        cache.mkdir()
        db.save_games({'Second':dict(save=str(live),cloud=str(cache),game_key='a'*64,mode='manual')})
        def review():
            return p.review_history(db,p.operations.inspect(db,'Second'),game,pin,guard=lambda:True,selected=self.old)
        pin=p.destination(game)
        before=db.path.read_bytes()
        profile,target,versions,heads,chosen=review()
        self.assertEqual((target,len(versions),heads,chosen),(cache,3,(self.db.load_games()['A']['id'],),self.old))
        self.assertEqual(before,db.path.read_bytes())
        self.assertFalse(list(cache.iterdir())+list(live.iterdir()))
        alternate=self.export(alias='Sol')[0]
        self.assertNotEqual(profile,p.review_history(db,p.operations.inspect(db,'Second'),alternate,p.destination(alternate),guard=lambda:True)[0])
        base=next(game.iterdir())
        for f in base.iterdir():
            data=f.read_bytes()
            f.write_bytes(data+b'x')
            with self.assertRaises(ValueError):review()
            f.write_bytes(data)
        meta=base/'version.json'
        meta.rename(self.home/'lost')
        with self.assertRaises(p.IncompleteHistory):review()
        (self.home/'lost').rename(meta)
        rows=db.load_games()
        rows['Second']['game_key']='b'*64
        db.save_games(rows)
        with self.assertRaises(p.DifferentGame):review()
        game.rename(self.home/'offline')
        with self.assertRaises((OSError,ValueError)):review()

    def test_review_member_type(self):
        import hashlib,zipfile
        game=self.export()[0]
        path=next(game.rglob('*.zip'))
        meta=path.parent/'version.json'
        view=p.operations.inspect(self.db,'A')
        pin=p.destination(game)
        with zipfile.ZipFile(path) as z:
            members=[(m,z.read(m)) for m in z.infolist()]
        def rewrite(mode):
            with zipfile.ZipFile(path,'w') as z:
                for m,data in members:
                    if m.filename.startswith('data/'):
                        m.create_system=3
                        m.external_attr=mode<<16
                    z.writestr(m,data)
            descriptor=json.loads(meta.read_bytes())
            descriptor.update(size=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            meta.write_bytes(p.c.encode(descriptor).encode())
        rewrite(0o100600)
        p.review_history(self.db,view,game,pin,guard=lambda:True,receipt=True).recheck()
        rewrite(0o120777)
        with self.assertRaises(ValueError):p.review_history(self.db,view,game,pin,guard=lambda:True)


class PortableImport(unittest.TestCase):
    fixture=PortableHistory.fixture
    setup_store=PortableHistory.setup_store
    run_backup=PortableHistory.run_backup
    export=PortableHistory.export

    def setUp(self):
        from perfil_db import ProfileDB
        PortableHistory.setUp(self)
        self.library=self.export()[0]
        self.pc=ProfileDB(self.home/'pc2.db',self.home/'none')
        self.target=self.home/'history2'
        self.live=self.home/'live2'
        self.target.mkdir()
        self.live.mkdir()
        (self.live/'level').write_bytes(b'local progress')
        self.pc.save_games({'Second':dict(save=str(self.live),cloud=str(self.target),game_key='a'*64,mode='manual'),
                            'B':dict(save=str(self.home/'b'),cloud=str(self.home/'bc'))})
        p.registry.install_schema(self.pc)
        self.view=p.operations.inspect(self.pc,'Second')
        self.preview=self.review()

    def review(self):
        return p.review_history(self.pc,self.view,self.library,p.destination(self.library),
                                guard=lambda:True,selected=self.old,receipt=True)

    def apply(self,preview=None,consent=lambda _:True):
        return p.import_history(self.pc,self.view,preview or self.preview,consent=consent,guard=lambda:True)

    def tearDown(self):
        self.assertEqual((self.live/'level').read_bytes(),b'local progress')
        self.assertFalse(self.pc.load_games()['Second'].get('id'))

    def test_import(self):
        from recovery_protocol import staging
        self.assertEqual(p.c.app.history(self.pc.load_games()['Second']),[])
        with self.assertRaises(ValueError):self.apply(consent=lambda _:False)
        rows=self.pc.load_games()
        rows['B']['device']='peer'
        self.pc.save_games(rows)
        before=self.pc.path.read_bytes()
        self.assertEqual(self.apply(),(self.target,3,0))
        self.assertEqual(self.apply(self.review()),(self.target,0,3))
        self.files[0].write_text('advance')
        self.run_backup()
        self.export()
        self.assertEqual(self.apply(self.review()),(self.target,1,3))
        self.assertEqual(self.pc.path.read_bytes(),before)
        self.assertEqual({f.name:f.read_bytes() for f in self.target.iterdir()},
                         {f.name:f.read_bytes() for f in self.cache.iterdir()})
        self.assertEqual(len(p.c.app.history(rows['Second'])),4)
        for path in p.c.app.history(rows['Second']):
            self.assertEqual(staging.review(self.pc,'Second',path.name).version,path.name)
        self.assertEqual(self.pc.load_games(),rows)

    def test_drift(self):
        src=next(self.library.rglob('*.zip'))
        data=src.read_bytes()
        src.write_bytes(data+b'bad')
        with self.assertRaises(ValueError):self.apply()
        src.write_bytes(data)
        with self.assertRaises(ValueError):self.apply()
        self.library.rename(self.home/'offline')
        with self.assertRaises((OSError,ValueError)):self.apply()
        self.assertFalse(list(self.target.iterdir()))

    def test_divergent(self):
        path=self.target/self.old
        path.write_bytes(b'foreign')
        with self.assertRaises(p.HistoryConflict):self.apply(self.review())
        self.assertEqual(list(self.target.iterdir()),[path])
        self.assertEqual(path.read_bytes(),b'foreign')

    def test_interrupted(self):
        move=p.archive._move
        def lost(src,dst):
            move(src,dst)
            raise OSError('lost ACK')
        with patch.object(p.archive,'_move',lost),self.assertRaises(OSError):self.apply()
        first,=self.target.glob('PG-*.zip')
        self.assertIsNone(p.c.app.info(first)['parent'])
        stamp=p.registry._stamp(first)
        retry=self.review()
        with patch.object(p.archive,'_move',side_effect=OSError),self.assertRaises(OSError):self.apply(retry)
        partial,=self.target.glob('*.partial')
        self.assertEqual(self.apply(self.review()),(self.target,2,1))
        self.assertTrue(partial.exists())
        self.assertEqual(p.registry._stamp(first),stamp)

    def test_peer_branch(self):
        game=self.pc.load_games()['Second']
        p.c.app.backup(game)
        first,=self.target.iterdir()
        data=first.read_bytes()
        with self.assertRaises(ValueError):self.apply()
        with self.assertRaises(p.HistoryConflict):self.apply(self.review())
        self.assertEqual(list(self.target.iterdir()),[first])
        self.assertEqual(first.read_bytes(),data)

    def test_collision(self):
        move=p.archive._move
        def peer(src,dst):
            dst.write_bytes(b'peer')
            move(src,dst)
        with patch.object(p.archive,'_move',peer),self.assertRaises(OSError):self.apply()
        first,=self.target.glob('PG-*.zip')
        self.assertEqual(first.read_bytes(),b'peer')

    def test_context(self):
        def switch(_):
            self.pc.remember_account('different')
            return True
        with self.assertRaises(ValueError):self.apply(consent=switch)
        self.assertFalse(list(self.target.iterdir()))


class RoundTrip(unittest.TestCase):
    def setUp(self):
        from perfil_db import ProfileDB
        from recovery_protocol import session,retirement
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home=Path(temp.name)
        self.usb=home/'USB'
        self.usb.mkdir()
        self.pcs=[]
        for device in ('one','two'):
            db=ProfileDB(home/(device+'.db'),home/'absent',device=device)
            p.registry.install_schema(db)
            retirement.install_schema(db)
            for name in ('Luna','Other'):
                save,cache=[home/(device+name+x) for x in ('save','cache')]
                save.mkdir()
                cache.mkdir()
                (save/'slot').write_text(device)
                session.Session(db).commit(name,dict(game_name=name,mode='manual',save=str(save),
                    cloud=str(cache),game_key=p.c.app.digest(name.casefold().encode())),kind='add')
            self.pcs.append(db)
        self.one,self.two=self.pcs
        first=self.play(self.one,'start')
        self.receive(self.two,self.send(self.one),first)
        self.restore(self.two,first)

    def play(self,db,text):
        g=db.load_games()['Luna']
        (Path(g['save'])/'slot').write_text(text)
        p.b.backup(db,'Luna',expected=db.restore_context('Luna'),guard=lambda:True)
        return db.load_games()['Luna']['id']

    def send(self,db):
        return p.export_history(db,p.operations.inspect(db,'Luna'),self.usb,p.destination(self.usb),
                                'Player',guard=lambda:True)[0]

    def receive(self,db,library,version):
        rows=db.load_games()
        game=rows['Luna']
        slot=Path(game['save'])/'slot'
        before=slot.read_bytes()
        originals={f:f.read_bytes() for f in Path(game['cloud']).glob('*.zip')}
        view=p.operations.inspect(db,'Luna')
        preview=p.review_history(db,view,library,p.destination(library),selected=version,
                                 guard=lambda:True,receipt=True)
        try:
            receipt=p.import_history(db,view,preview,consent=lambda _:True,guard=lambda:True,receipt=True)
            receipt.recheck()
        finally:
            self.assertEqual(db.load_games(),rows)
            self.assertEqual(slot.read_bytes(),before)
            for path,data in originals.items():self.assertEqual(path.read_bytes(),data)

    def restore(self,db,version):
        from recovery_protocol import staging,continuation,prepared,retirement,archive,closure
        args=dict(guard=lambda:True,confirm=lambda _:True)
        name='Luna'
        slot=Path(db.load_games()[name]['save'])/'slot'
        before=slot.read_bytes()
        staging.stage(db,staging.review(db,name,version),**args)
        continuation.resume(db,name,prepared.plan(db,name),**args)
        retirement.begin(db,name,retirement.plan(db,name),**args)
        archived=archive.archive(db,name,archive.plan(db,name),**args)
        closure.close(db,name,archived,**args)
        self.assertEqual((archived.objects[0][1]/'slot').read_bytes(),before)
        self.assertEqual(db.load_games()[name]['id'],version)

    def test_return(self):
        for sender,target in ((self.two,self.one),(self.one,self.two)):
            version=self.play(sender,'next '+sender.device)
            library=self.send(sender)
            slot=Path(target.load_games()['Luna']['save'])/'slot'
            slot.write_text('unsaved')
            self.receive(target,library,version)
            self.receive(target,library,version)
            self.restore(target,version)
            self.assertEqual(slot.read_text(),'next '+sender.device)

    def test_partial_return_ack(self):
        self.play(self.two,'intermediate')
        final=self.play(self.two,'final')
        library=self.send(self.two)
        move=p.archive._move
        def lost(src,dst):
            move(src,dst)
            raise OSError('lost ACK')
        with patch.object(p.archive,'_move',lost),self.assertRaises(OSError):
            self.receive(self.one,library,final)
        cache=Path(self.one.load_games()['Luna']['cloud'])
        self.assertEqual(len(list(cache.glob('*.zip'))),2)
        self.receive(self.one,library,final)
        self.assertEqual(len(list(cache.glob('*.zip'))),3)

    def test_conflicts(self):
        child=self.play(self.two,'child')
        library=self.send(self.two)
        local=self.one.load_games()
        game=local['Luna']
        cache=Path(game['cloud'])
        self.one.save_games(dict(local,Luna=dict(game,base={})))
        with self.assertRaises(p.HistoryConflict):self.receive(self.one,library,child)
        self.one.save_games(local)
        self.restore(self.two,game['id'])
        sibling=self.play(self.two,'sibling')
        library=self.send(self.two)
        with self.assertRaises(p.HistoryConflict):self.receive(self.one,library,sibling)
        self.assertEqual({f.name for f in cache.iterdir()},{game['id']})
        self.play(self.one,'independent')
        with self.assertRaises(p.HistoryConflict):self.receive(self.one,library,sibling)
        self.assertEqual(len(list(cache.iterdir())),2)
