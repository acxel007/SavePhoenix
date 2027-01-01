"""Synthetic SQLite stores and ordinary folders, no removable device required."""
import json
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
