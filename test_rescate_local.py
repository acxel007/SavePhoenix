import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from perfil_db import ProfileDB
import rescate_local as r


class Rescue(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.dest,self.save,self.old,self.other,self.cache=[self.root/n for n in
            ('disk','game','game.previa-01234567','B','history')]
        for p in (self.dest,self.save,self.old,self.other,self.cache):p.mkdir()
        self.active=self.save/'private-user.sav'
        self.active.write_bytes(b'active')
        (self.old/'slot').write_bytes(b'old')
        (self.other/'slot').write_bytes(b'unrelated')
        self.db=ProfileDB(self.root/'fixture.db',self.root/'absent')
        self.db.save_games({'A':dict(save=str(self.save),cloud=str(self.cache)),
                            'B':dict(save=str(self.other),cloud=str(self.root/'other-cache'))})
        self.before=self.db.path.read_bytes()

    def plan(self):
        return r.preview(self.db.load_games(),'A',self.dest,[self.old])

    def copy(self,plan,**kw):
        return r.rescue(plan,self.db.load_games,confirmed=True,**kw)

    def test_success_repeat_and_privacy(self):
        marker=self.root/'.savephoenix-restore-0000.json'
        marker.write_bytes(b'bad marker')
        plan=self.plan()
        with self.assertRaises(PermissionError):r.rescue(plan,self.db.load_games,confirmed=False)
        a=self.copy(plan)
        b=self.copy(plan)
        self.assertNotEqual(a,b)
        self.assertEqual((a/'set-0000'/self.active.name).read_bytes(),b'active')
        self.assertEqual((a/'set-0001/slot').read_bytes(),b'old')
        data=(a/'manifest.json').read_text()
        self.assertNotIn('private-user',data)
        self.assertNotIn(str(self.root),data)
        self.assertEqual(json.loads(data)['sets'][0]['files'][0]['sha256'],r.hashlib.sha256(b'active').hexdigest())
        self.assertEqual(marker.read_bytes(),b'bad marker')
        self.assertEqual(self.db.path.read_bytes(),self.before)
        self.assertEqual((self.other/'slot').read_bytes(),b'unrelated')

    def test_multi_missing(self):
        profiles=self.db.load_games()
        profiles['A']['locations']=[dict(path=str(self.save),kind='folder'),
                                    dict(path=str(self.root/'extra'),kind='file')]
        self.db.save_games(profiles)
        moved=self.root/'extra.interrumpida-1234567890'
        moved.write_bytes(b'mixed')
        plan=r.preview(profiles,'A',self.dest,[moved,self.old])
        self.assertTrue(any(not s.entries for s in plan.sources))
        self.assertEqual((self.copy(plan)/'set-0002').read_bytes(),b'mixed')

    def test_paths(self):
        p=self.db.load_games()
        for dest in [self.save,self.cache,self.other,self.root,self.old]:
            with self.assertRaises((ValueError,PermissionError)):r.preview(p,'A',dest,[self.old])
        for bad in [self.other,self.cache,self.root/'game.previa-wrong']:
            with self.assertRaises(ValueError):r.preview(p,'A',self.dest,[bad])
        link=self.save/'redirect'
        link.symlink_to(self.other)
        with self.assertRaises(ValueError):self.plan()
        link.unlink()
        os.link(self.active,link)
        with self.assertRaises(ValueError):self.plan()

    def test_stale(self):
        plan=self.plan()
        self.active.rename(self.root/'original')
        self.active.write_bytes(b'active')
        with self.assertRaises(ValueError):self.copy(plan)
        plan=self.plan()
        changed=self.db.load_games()
        changed['B']['save']=str(self.old)
        self.db.save_games(changed)
        with self.assertRaises(ValueError):self.copy(plan)

    def test_failures(self):
        plan=self.plan()
        with patch.object(r.shutil,'disk_usage') as usage:
            usage.return_value.free=0
            with self.assertRaises(OSError):self.copy(plan)
        for error in (InterruptedError(),PermissionError(),OSError(errno.ENOSPC,'full')):
            def guard():
                if list(self.dest.iterdir()):raise error
            with self.assertRaises(type(error)):self.copy(plan,guard=guard)
        with patch.object(r,'_publish',side_effect=OSError(errno.ENODEV,'gone')):
            with self.assertRaises(OSError):self.copy(plan)
        self.assertFalse(list(self.dest.glob('SavePhoenix-*')))
        self.assertEqual(self.active.read_bytes(),b'active')

    def test_change_during_copy(self):
        plan=self.plan()
        def guard():
            if list(self.dest.glob('*/set-0000/private-user.sav')):
                (self.old/'slot').write_bytes(b'new')
        with self.assertRaises(ValueError):self.copy(plan,guard=guard)
        self.assertFalse(list(self.dest.glob('SavePhoenix-*')))
        self.assertEqual((self.old/'slot').read_bytes(),b'new')

    def test_kill(self):
        code="""import os,sys,rescate_local as r
from perfil_db import ProfileDB
db=ProfileDB(sys.argv[1])
plan=r.preview(db.load_games(),'A',sys.argv[2])
r._publish=lambda *args:os._exit(79)
r.rescue(plan,db.load_games,confirmed=True)
"""
        proc=subprocess.run([sys.executable,'-c',code,str(self.db.path),str(self.dest)],
                            cwd=Path(__file__).parent,timeout=15)
        self.assertEqual(proc.returncode,79)
        self.assertFalse(list(self.dest.glob('SavePhoenix-*')))
        self.assertEqual(self.active.read_bytes(),b'active')
        self.assertEqual(self.db.path.read_bytes(),self.before)

    def test_collision_and_legacy_alias(self):
        from ubicaciones import journal,roots
        profiles=self.db.load_games()
        extra=self.root/'extra'
        extra.write_bytes(b'current')
        locations=[(self.save,'folder'),(extra,'file')]
        profiles['A']['locations']=[dict(path=str(p),kind=k) for p,k in locations]
        self.db.save_games(profiles)
        alias=journal(locations)
        self.assertNotEqual(alias,journal(roots(profiles['A'])))
        alias.write_text('{"present":[true,true],"token":"1234567890abcdef"}')
        before=alias.read_bytes()
        plan=self.plan()
        with patch.object(r.uuid,'uuid4') as uid:
            uid.return_value.hex='collision'
            occupied=self.dest/'SavePhoenix-Rescue-collision'
            occupied.mkdir()
            with self.assertRaises(FileExistsError):self.copy(plan)
            self.assertEqual(list(occupied.iterdir()),[])
        self.assertEqual(alias.read_bytes(),before)
        self.assertEqual(extra.read_bytes(),b'current')

    def test_locked_source_and_redirected_destination(self):
        plan=self.plan()
        original=Path.open
        def locked(path,*args,**kwargs):
            if path==self.active:raise PermissionError()
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',locked),self.assertRaises(PermissionError):self.copy(plan)
        self.dest.rename(self.root/'disk2')
        self.dest.symlink_to(self.other,target_is_directory=True)
        with self.assertRaises((ValueError,PermissionError)):self.copy(plan)
        self.assertEqual(list(self.other.iterdir()),[self.other/'slot'])

    def test_after_stage(self):
        for mode in ('write','profile'):
            with self.subTest(mode=mode):
                plan=self.plan()
                real=r._tree
                staged=[]
                def tree(path,*args):
                    result=real(path,*args)
                    if path.name.startswith('.rescue-partial-'):staged.append(path)
                    return result
                def guard():
                    if not staged:return
                    folder=staged.pop()
                    if mode=='write':
                        (folder/'set-0000'/self.active.name).write_bytes(b'edited')
                    else:
                        other=ProfileDB(self.db.path)
                        profiles=other.load_games()
                        profiles['B']['save']=str(self.dest)
                        other.save_games(profiles)
                with patch.object(r,'_tree',tree),self.assertRaises((PermissionError,ValueError)):
                    self.copy(plan,guard=guard)
                self.assertFalse(list(self.dest.glob('SavePhoenix-*')))

    def test_file_policy(self):
        profiles=self.db.load_games()
        for name,data in [('foo.exe',b'x'),('masked.sav',b'MZfoo'),('foo.msi',b'x'),('foo.zip',b'bad')]:
            with self.subTest(name=name):
                f=self.save/name
                f.write_bytes(data)
                with self.assertRaises(ValueError):self.plan()
                profiles['A'].update(save=str(f),locations=[dict(path=str(f),kind='file')])
                with self.assertRaises(ValueError):r.preview(profiles,'A',self.dest)
                f.unlink()

    def test_missing_ancestor(self):
        profiles=self.db.load_games()
        missing=self.root/'removed'/'game'
        profiles['A']['locations']=[dict(path=str(self.save),kind='folder'),dict(path=str(missing),kind='folder',label='second')]
        self.db.save_games(profiles)
        plan=self.plan()
        self.assertTrue(self.copy(plan).is_dir())
        missing.parent.mkdir()
        with self.assertRaises(ValueError):self.copy(plan)

    def test_after_rename(self):
        plan=self.plan()
        publish=r._publish
        def changed(stage,target):
            publish(stage,target)
            (target/'set-0000'/self.active.name).write_bytes(b'edited')
        with patch.object(r,'_publish',changed),self.assertRaises(r.UnverifiedRescue) as caught:
            self.copy(plan)
        self.assertTrue(caught.exception.path.exists())
        self.assertEqual(self.active.read_bytes(),b'active')

    def test_archive_and_secret_policy(self):
        import zipfile
        native=self.save/'level.zip'
        with zipfile.ZipFile(native,'w') as z:z.writestr('level/data',b'save')
        folder=self.copy(self.plan())
        self.assertEqual((folder/'set-0000/level.zip').read_bytes(),native.read_bytes())
        for member in ('index.json','installer.msi','credentials.json','nested.zip','../slot'):
            with zipfile.ZipFile(native,'w') as z:z.writestr(member,b'x')
            with self.assertRaises(ValueError):self.plan()

    def test_external_unavailable(self):
        profiles=self.db.load_games()
        profiles['B']['external']=dict(volume='missing',parts=['folder'])
        with patch.object(os,'listvolumes',return_value=[],create=True),self.assertRaises(OSError):
            r.preview(profiles,'A',self.dest)
        self.assertFalse(list(self.dest.iterdir()))

    def test_after_rename_profile_change(self):
        plan=self.plan()
        publish=r._publish
        def changed(stage,target):
            publish(stage,target)
            other=ProfileDB(self.db.path)
            profiles=other.load_games()
            profiles['B']['save']=str(self.dest)
            other.save_games(profiles)
        with patch.object(r,'_publish',changed),self.assertRaises(r.UnverifiedRescue) as caught:
            self.copy(plan)
        self.assertTrue(caught.exception.path.is_dir())

    def direct(self,name):
        path=self.root/name
        games=self.db.load_games()
        games['A'].update(save=str(path),locations=[dict(path=str(path),kind='file')])
        self.db.save_games(games)
        return path,games

    def test_logical_archive_rejections(self):
        import zipfile
        for name in ('snapshot.zip','snapshot.sav'):
            root,games=self.direct(name)
            for suffix in ('.previa-01234567','.interrumpida-0123456789'):
                old=root.with_name(name+suffix)
                for member in ('installer.msi','credentials.json','../escape'):
                    old.write_bytes(b'prefix')
                    with zipfile.ZipFile(old,'a') as z:z.writestr(member,b'x')
                    with self.subTest(name=name,suffix=suffix,member=member),self.assertRaises(ValueError):
                        r.preview(games,'A',self.dest,[old])
                for data in [b'MZ',b'#!',b'\x7fELF']+([b'not a ZIP'] if name.endswith('.zip') else []):
                    old.write_bytes(data)
                    with self.subTest(data=data),self.assertRaises(ValueError):
                        r.preview(games,'A',self.dest,[old])
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_direct_logical_name_through_publication(self):
        import Partidas,zipfile
        root,games=self.direct('snapshot.zip')
        paths=[root,root.with_name(root.name+'.previa-01234567'),root.with_name(root.name+'.interrumpida-0123456789')]
        for p in paths:
            p.write_bytes(b'prefix')
            with zipfile.ZipFile(p,'a') as z:z.writestr('slot.sav',b'x')
        with patch.object(Partidas,'check_save_payload',wraps=Partidas.check_save_payload) as check:
            result=self.copy(r.preview(games,'A',self.dest,paths[1:]))
        for i,p in enumerate(paths):
            dest=result/f'set-{i:04}'
            self.assertEqual(dest.read_bytes(),p.read_bytes())
            self.assertTrue(any(c.args[0]==root.name and Path(c.args[1].name)==dest for c in check.call_args_list))
        self.assertEqual({c.args[0] for c in check.call_args_list},{root.name,'manifest.json'})

    def v2(self,*extras,name='A',dest=None):
        return r.preview(self.db.load_games(),name,dest or self.dest,extras,v2=True)

    def test_v2_exact_and_repeat(self):
        from recovery_protocol import classifier as c
        marker,(old,)=c.paths([(self.save,'folder')])
        self.old.rename(old)
        marker.write_text('{"previous":"B"}')
        self.assertEqual(len(self.v2().sources),1)
        with self.assertRaises(ValueError):r.preview(self.db.load_games(),'A',self.dest,[old])
        plan=self.v2(old)
        self.assertEqual(plan.sources[-1].role,'previous')
        with self.assertRaises(PermissionError):r.rescue(plan,self.db.load_games,confirmed=False)
        def stop():
            if list(self.dest.iterdir()):raise InterruptedError()
        with self.assertRaises(InterruptedError):self.copy(plan,guard=stop)
        self.assertFalse(list(self.dest.glob('SavePhoenix-*')))
        for _ in range(2):
            target=self.copy(plan)
            self.assertEqual((target/'set-0001/slot').read_bytes(),b'old')
            manifest=(target/'manifest.json').read_text()
            self.assertNotIn(old.name,manifest)
            self.assertEqual(json.loads(manifest)['sets'][1]['files'][0]['sha256'],
                             r.hashlib.sha256(b'old').hexdigest())
        self.assertEqual(marker.read_text(),'{"previous":"B"}')
        self.assertEqual(self.active.read_bytes(),b'active')
        self.assertEqual((old/'slot').read_bytes(),b'old')
        self.assertEqual(self.db.path.read_bytes(),self.before)

    def test_v2_multiroot_logical_file(self):
        import zipfile
        from recovery_protocol import classifier as c
        file=self.root/'snapshot.zip'
        profiles=self.db.load_games()
        profiles['A']['locations']=[dict(path=str(self.save),kind='folder'),
                                    dict(path=str(file),kind='file')]
        self.db.save_games(profiles)
        _,(folder,old)=c.paths(r.roots(profiles['A']))
        self.old.rename(folder)
        with self.assertRaises((ValueError,OSError)):self.v2(folder,old)
        for data in (b'MZtest',b'not zip'):
            old.write_bytes(data)
            with self.assertRaises(ValueError):self.v2(folder,old)
        for member in ('installer.msi','credentials.json','../escape','slot.sav'):
            old.write_bytes(b'prefix')
            with zipfile.ZipFile(old,'a') as z:z.writestr(member,b'bytes')
            if member!='slot.sav':
                with self.assertRaises(ValueError):self.v2(folder,old)
        plan=self.v2(folder,old)
        self.assertEqual(plan.sources[-1].logical_name,'snapshot.zip')
        output=self.copy(plan)
        self.assertEqual((output/'set-0003').read_bytes(),old.read_bytes())
        self.assertEqual((output/'set-0002/slot').read_bytes(),b'old')
        self.assertFalse(file.exists())

    def test_v2_reservations(self):
        from recovery_protocol import classifier as c
        marker,(old,)=c.paths([(self.save,'folder')])
        self.old.rename(old)
        orphan=self.root/'.SavePhoenix-V2-Future'/'nested'
        orphan.mkdir(parents=True)
        other=c.paths([(self.other,'folder')])[1][0]
        for path in (marker,other,self.root/'.savephoenix-v2-stage-123'):
            path.mkdir()
            (path/'slot').write_bytes(b'wrong')
        for path in (marker,other,orphan,self.root/'.savephoenix-v2-stage-123',old/'slot'):
            with self.assertRaises(ValueError):self.v2(path)
        for dest in (old,orphan,self.root,marker,other):
            with self.assertRaises((ValueError,PermissionError)):self.v2(old,dest=dest)
        profiles=self.db.load_games()
        third=self.root/'third'
        third.mkdir()
        (third/'slot').write_bytes(b'C')
        profiles['C']=dict(save=str(third),cloud=str(self.root/'C-cache'))
        for path in (old,old/'slot'):
            profiles['B']['save']=str(path)
            self.db.save_games(profiles)
            with patch.object(r,'_file',side_effect=AssertionError) as read:
                with self.assertRaises((PermissionError,ValueError)):self.v2(old)
                with self.assertRaises((PermissionError,ValueError)):self.v2(name='B')
                read.assert_not_called()
            self.assertEqual(len(self.v2(name='C').sources),1)

    def test_v2_alias_and_changes(self):
        from recovery_protocol import classifier as c
        _,(old,)=c.paths([(self.save,'folder')])
        old.symlink_to(self.other,target_is_directory=True)
        with self.assertRaises(ValueError):self.v2(old)
        old.unlink()
        self.old.rename(old)
        plan=self.v2(old)
        (old/'slot').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.copy(plan)
        plan=self.v2(old)
        self.dest.rename(self.root/'prior-output')
        self.dest.mkdir()
        with self.assertRaises(ValueError):self.copy(plan)
        plan=self.v2(old)
        publish=r._publish
        def changed(stage,target):
            publish(stage,target)
            (old/'slot').write_bytes(b'later')
        with patch.object(r,'_publish',changed),self.assertRaises(r.UnverifiedRescue) as error:
            self.copy(plan)
        self.assertEqual((error.exception.path/'set-0001/slot').read_bytes(),b'changed')
        self.assertEqual((old/'slot').read_bytes(),b'later')

    def test_v2_stale_save_and_profile_race(self):
        from recovery_protocol import classifier as c
        _,(old,)=c.paths([(self.save,'folder')])
        self.old.rename(old)
        profiles=self.db.load_games()
        plan=self.v2(old)
        profiles['B'].update(save=str(old),locations=[dict(path=str(self.other),kind='folder')])
        self.db.save_games(profiles)
        with patch.object(r,'_tree',side_effect=AssertionError):
            with self.assertRaises(ValueError):self.v2(old)
            with self.assertRaises(ValueError):self.copy(plan)
        self.assertFalse(list(self.dest.iterdir()))
        self.assertEqual((old/'slot').read_bytes(),b'old')

    def test_v2_single_file_missing_and_logical_policy(self):
        from recovery_protocol import classifier as c
        for name in ('snapshot.exe','credentials.json','snapshot.sav'):
            path,profiles=self.direct(name)
            _,(old,)=c.paths(r.roots(profiles['A']))
            old.write_bytes(b'data')
            if name!='snapshot.sav':
                with self.assertRaises(ValueError):self.v2(old)
                continue
            plan=self.v2(old)
            self.assertFalse(plan.sources[0].entries)
            self.assertEqual((self.copy(plan)/'set-0001').read_bytes(),b'data')
            self.assertFalse(path.exists())
            old.unlink()
            old.hardlink_to(self.other/'slot')
            with self.assertRaises(ValueError):self.v2(old)

    def test_stale_foreign_save_preflight(self):
        from recovery_protocol import classifier as c
        _,(previous,)=c.paths([(self.save,'folder')])
        previous.mkdir()
        (previous/'level').write_bytes(b'previous')
        games=self.db.load_games()
        games['B']['locations']=[dict(path=str(self.other),kind='folder')]
        third=self.root/'third'
        third.mkdir()
        (third/'slot').write_bytes(b'C')
        games['C']=dict(save=str(third),cloud=str(self.root/'third-cache'))
        for v2 in (False,True):
            extras=[self.old,previous] if v2 else [self.old]
            for target in [self.save,self.old,self.active,self.dest,self.dest/'child',
                           self.other/'..'/self.save.name,self.other/'..'/self.old.name,
                           *([previous] if v2 else [])]:
                games['B']['save']=str(target)
                with self.subTest(v2=v2,target=target),patch.object(r,'_tree') as tree,patch.object(r,'_file') as file:
                    with self.assertRaises((PermissionError,ValueError)):
                        r.preview(games,'A',self.dest,extras,v2=v2)
                    tree.assert_not_called()
                    file.assert_not_called()
            games['B']['save']=str(self.other/'..'/self.other.name)
            self.db.save_games(games)
            for key,chosen in [('A',extras),('C',[])]:
                with self.subTest(v2=v2,key=key):
                    plan=r.preview(games,key,self.dest,chosen,v2=v2)
                    output=self.copy(plan)
                    self.assertTrue((output/'manifest.json').exists())
        self.assertEqual((self.other/'slot').read_bytes(),b'unrelated')

    def test_foreign_parent_must_be_verified(self):
        games=self.db.load_games()
        alias=self.root/'redirect'
        alias.symlink_to(self.other,target_is_directory=True)
        games['B']['locations']=[dict(path=str(self.other),kind='folder')]
        for prefix in (alias,self.root/'missing',self.active):
            games['B']['save']=str(prefix/'..'/'B')
            for v2 in (False,True):
                with self.subTest(prefix=prefix,v2=v2),patch.object(r,'_tree') as tree:
                    with self.assertRaises((ValueError,OSError)):
                        r.preview(games,'A',self.dest,[self.old],v2=v2)
                    tree.assert_not_called()
