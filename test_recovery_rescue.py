import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

import rescate_local as local
import test_recovery_prepared as fixtures
from recovery_protocol import classifier as c, pending, registry as r, rescue, staging


class Rescue(unittest.TestCase):
    fixture = fixtures.Prepared.fixture
    setup_operation = fixtures.Prepared.setup_operation
    start = fixtures.Prepared.start
    publish = fixtures.Prepared.publish

    def dest(self):
        self.out = self.home/'out'
        self.out.mkdir()

    def preview(self):
        return rescue.preview(self.db,'A',self.out)

    def save(self,inv):
        before = self.snapshot()
        target = rescue.copy(self.db,inv,confirm=lambda _:True)
        self.assertEqual(before,self.snapshot())
        self.assertFalse(pending.inspect(self.db).blocked('B'))
        self.assertTrue(pending.inspect(self.db).blocked('A'))
        text = (target/'manifest.json').read_text()
        for private in (str(self.home),self.op,'credentials.json','installer.exe'):
            self.assertNotIn(private,text)
        data = json.loads(text)
        self.assertEqual(data['evidence']['binding'],inv.binding)
        for src,group in zip(inv.review.sources,data['sets'],strict=True):
            self.assertEqual(src.role,group['role'])
            for entry in src.entries:
                if entry.sha256:
                    self.assertEqual((target/group['path']/entry.relative).read_bytes(),
                                     (src.path/entry.relative).read_bytes())
        return target,data

    def snapshot(self):
        return {p:(p.stat().st_ino,p.read_bytes() if p.is_file() else None)
                for p in self.home.rglob('*') if not p.is_relative_to(self.out)}

    def interrupted(self):
        self.fixture()
        self.dest()
        view = staging.review(self.db,'A',self.version)
        self.op = view.operation
        self.notice,self.staged = r.staging(self.items,self.op)
        with patch.object(staging,'_copy',side_effect=OSError), self.assertRaises(staging.InspectPending):
            staging.stage(self.db,view,confirm=lambda _:True,guard=lambda:True)

    def test_staging_partial_and_exclusions(self):
        self.interrupted()
        self.assertEqual(self.preview().details[-1][0],'missing')
        root = self.staged[0]
        root.mkdir()
        (root/'slot').write_bytes(b'fir')
        (root/'credentials.json').write_bytes(b'private')
        (root/'installer.exe').write_bytes(b'program')
        (root/'masked').write_bytes(b'MZ1234')
        self.notice.write_bytes(b'partial')
        real = local._file
        def filtered(path,*a,**kw):
            self.assertNotIn(path.name,('credentials.json','installer.exe'))
            return real(path,*a,**kw)
        with patch.object(local,'_file',filtered):
            inv = self.preview()
            target,data = self.save(inv)
        self.assertEqual(inv.phase,'staging')
        self.assertEqual(inv.details[-1][:2],('partial','unproven'))
        self.assertEqual(data['evidence']['inventory'][-1]['excluded'],3)
        self.assertEqual(list((target/'set-0002').iterdir()),[target/'set-0002/slot'])

    def test_multi_displaced_and_advance(self):
        self.start(True)
        self.dest()
        self.notice.rename(self.marker)
        self.items[0][0].rename(self.old[0])
        self.files[0].write_text('later')
        inv = self.preview()
        self.assertEqual([d[0] for d in inv.details[:3]],['missing','present','present'])
        self.assertEqual(inv.details[3][1],'different')
        self.save(inv)
        self.staged[0].rename(self.items[0][0])
        self.files[1].write_text('external')
        inv = self.preview()
        self.assertEqual(inv.details[0][1],'different')
        self.save(inv)

    def test_null_previous_and_missing_stage(self):
        self.start(missing=True)
        self.dest()
        self.assertEqual(self.preview().details[-1][1],'prepared-match')
        (self.staged[0]/'slot').write_bytes(b'broken')
        inv = self.preview()
        self.assertEqual(inv.details[-1][1],'different')
        self.save(inv)
        self.staged[0].rename(self.home/'lost')
        empty = self.preview()
        with self.assertRaises(ValueError):
            rescue.copy(self.db,empty,confirm=lambda _:True)

    def test_file_logical_zip(self):
        self.fixture()
        self.dest()
        game = dict(self.g,save=str(self.home/'snapshot.zip'),locations=[
            dict(path=str(self.home/'snapshot.zip'),kind='file')],id=None,base={},
            cloud=str(self.home/'separate'))
        Path(game["cloud"]).mkdir()
        root = Path(game['save'])
        with zipfile.ZipFile(root,'w') as z:z.writestr('slot','data')
        c.app.backup(game)
        games,_ = self.db.restore_context('A')
        self.db.save_games(dict(games,A=game))
        view = staging.review(self.db,'A',game['id'])
        self.op = view.operation
        staging.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        stage = r.staging(c.roots(game),self.op)[1][0]
        stage.write_bytes(b'not a zip')
        inv = self.preview()
        self.assertEqual(inv.details[2][0],'partial')
        target,_ = self.save(inv)
        self.assertFalse((target/'set-0002').exists())

    def test_reject_before_tree(self):
        for case in ('owner','seal','foreign','alias','dest','notice','legacy'):
            self.start()
            self.dest()
            if case=='owner':
                self.db.remember_account('another')
            elif case=='seal':
                with self.db._connect() as con:
                    con.execute("UPDATE recovery_v2 SET seal='bad'")
            elif case=='foreign':
                games,_ = self.db.restore_context('A')
                games['B'].update(save=str(self.staged[0]/'slot'),locations=[
                    dict(path=str(self.home/'other'),kind='folder')])
                self.db.save_games(games)
            elif case=='alias':
                self.staged[0].rename(self.home/'aside')
                self.staged[0].symlink_to(self.items[0][0])
            elif case=='dest':
                self.out = self.staged[0]
            elif case=='notice':
                self.notice.write_text('bad')
            else:
                c.journal(self.items).write_bytes(b'legacy')
            with patch.object(local,'_tree',side_effect=AssertionError),self.assertRaises((ValueError,OSError)):
                self.preview()

    def test_cancel_and_race(self):
        self.start()
        self.dest()
        inv = self.preview()
        with self.assertRaises(PermissionError):
            rescue.copy(self.db,inv)
        def cancel():
            if list(self.out.iterdir()):raise InterruptedError
        with self.assertRaises(InterruptedError):
            rescue.copy(self.db,inv,confirm=lambda _:True,guard=cancel)
        with self.assertRaises(ValueError):
            rescue.copy(self.db,inv,confirm=lambda _:True,
                        finalizing=lambda:self.db.remember_account('other'))
        self.assertFalse(list(self.out.glob('SavePhoenix-*')))
        self.assertTrue(self.notice.exists())

    def test_uncertain_after_publish(self):
        for case in ('data','db'):
            self.start()
            self.dest()
            inv = self.preview()
            publish = local._publish
            def change(stage,target):
                publish(stage,target)
                if case=='db':
                    self.db.remember_account('other')
                else:
                    (self.staged[0]/'slot').write_bytes(b'later')
            with patch.object(local,'_publish',change),self.assertRaises(local.UnverifiedRescue) as caught:
                rescue.copy(self.db,inv,confirm=lambda _:True)
            self.assertTrue(caught.exception.path.is_dir())
            self.assertTrue(self.notice.exists())

    def test_guard_changes_map_before_read(self):
        self.start()
        self.dest()
        calls = 0
        def update():
            nonlocal calls
            calls += 1
            if calls==2:
                games,_ = self.db.restore_context('A')
                games['B']['save'] = str(self.staged[0])
                self.db.save_games(games)
        with patch.object(local,'_file',side_effect=AssertionError),self.assertRaises(ValueError):
            rescue.preview(self.db,'A',self.out,guard=update)

    def test_unreadable_and_error_during_copy(self):
        self.interrupted()
        root = self.staged[0]
        root.mkdir()
        (root/'readable').write_bytes(b'partial')
        (root/'locked').write_bytes(b'unreadable')
        real = local._file
        def locked(path,*args,**kwargs):
            if path.name=='locked':raise PermissionError()
            return real(path,*args,**kwargs)
        with patch.object(local,'_file',locked):
            inv = self.preview()
            self.assertEqual(inv.details[2][0],'partial')
            target,_ = self.save(inv)
            self.assertFalse((target/'set-0002/locked').exists())
        inv = self.preview()
        def fail(path,pin,guard,out=None,logical_name=None):
            if out is not None:raise OSError('full')
            return real(path,pin,guard,out,logical_name)
        before = self.snapshot()
        with patch.object(local,'_file',fail), self.assertRaises(OSError):
            rescue.copy(self.db,inv,confirm=lambda _:True)
        self.assertEqual(before,self.snapshot())
        self.assertEqual(list(self.out.glob('SavePhoenix-*')),[target])
