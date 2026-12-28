"""R1. Real files and SQLite, abrupt child exits, no live service."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import Partidas as app
from perfil_db import ProfileDB


def interrupt(phase):
    db=ProfileDB()
    g=db.load_games()['A']
    tx=app.RestoreCommit(db,'A',g)
    target=Path(g['cloud'])/'selected'
    archive=target.parent/target.read_text()
    marker=app.journal(app.roots(g)) if 'locations' in g else app.restore_marker(Path(g['save']))
    original=Path.rename
    def move(path,dest):
        if dest==marker and phase=='before_marker':os._exit(42)
        result=original(path,dest)
        if ((phase=='after_marker' and dest==marker)
            or (phase=='old' and path==Path(g['save']))
            or (phase=='new' and dest==Path(g['save']))):os._exit(42)
        return result
    commit=db.commit_restore
    def persist(*args):
        if phase=='before_commit':os._exit(42)
        commit(*args)
        if phase=='committed':os._exit(42)
    with patch.object(Path,'rename',move),patch.object(db,'commit_restore',persist):
        app.restore(g,archive,manual=True,transaction=tx)
    if phase=='removed':os._exit(42)


class RestoreCommitTest(unittest.TestCase):
    def fixture(self,multi=False):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home=self.home=Path(temp.name)
        self.env=dict(os.environ,HOME=temp.name,USERPROFILE=temp.name,LOCALAPPDATA=temp.name)
        with patch.dict(os.environ,self.env):
            self.db=ProfileDB()
        self.db.remember_account('owner')
        s,c=home/'save',home/'history'
        s.mkdir()
        c.mkdir()
        self.files=[s/'slot']
        g=self.g=dict(save=str(s),cloud=str(c),mode='manual',device='fixture',game_key='a'*64)
        if multi:
            self.files.append(home/'extra')
            g.update(locations=[dict(path=str(s),kind='folder'),dict(path=str(home/'extra'),kind='file')])
        self.write('first')
        app.backup(g)
        self.archive=c/g['id']
        (c/'selected').write_text(g['id'])
        self.write('latest')
        app.backup(g)
        self.original=g.copy()
        self.write('unrecorded')
        self.db.save_games({'A':g,'B':dict(save=str(home/'B'),cloud=str(home/'Bcache'))})
        self.zips={p:p.read_bytes() for p in c.glob('*.zip')}

    def write(self,text):
        for f in self.files:f.write_text(text)

    def interrupted(self,phase):
        result=subprocess.run([sys.executable,'-c',
            'from test_restore_commit import interrupt; interrupt('+repr(phase)+')'],
            cwd=Path(__file__).parent,env=self.env,timeout=15)
        self.assertEqual(result.returncode,42)
        self.db=ProfileDB(self.db.path)
        self.g=self.db.load_games()['A']

    def resume(self):
        tx=app.RestoreCommit(self.db,'A',self.g)
        plan=app.recovery_plan(self.g,transaction=tx)
        app.recover_pending(self.g,plan,lambda:None,transaction=tx)
        self.assertFalse(app.recovery_pending(self.g))

    def test_kill_matrix(self):
        for multi in (False,True):
            for phase in ('before_marker','after_marker','old','new','before_commit','committed','removed'):
                with self.subTest(multi=multi,phase=phase):
                    self.fixture(multi)
                    self.interrupted(phase)
                    done=phase in ('committed','removed')
                    self.assertEqual(app.recovery_pending(self.g),phase not in ('before_marker','removed'))
                    if done:
                        self.assertEqual(self.g['id'],self.archive.name)
                        self.assertTrue(self.g['manual_restore'])
                        self.assertEqual(self.g['base'],app.local_files(self.g))
                        self.write('played afterwards')
                    else:self.assertEqual(self.original,self.g)
                    if app.recovery_pending(self.g):self.resume()
                    for f in self.files:
                        self.assertEqual(f.read_text(),'played afterwards' if done else 'unrecorded')
                    for p,data in self.zips.items():self.assertEqual(p.read_bytes(),data)
                    app.backup(self.g)
                    self.assertEqual(app.info(Path(self.g['cloud'])/self.g['id'])['parent'],
                                     self.archive.name if done else self.original['id'])

    def test_db_failure_displaced_and_independent_profile(self):
        self.fixture()
        with sqlite3.connect(self.db.path) as conn:
            conn.execute("CREATE TRIGGER reject BEFORE UPDATE ON games WHEN OLD.name='A' BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            app.restore(self.g,self.archive,manual=True,transaction=app.RestoreCommit(self.db,'A',self.g))
        self.assertEqual(self.original,self.g)
        self.assertEqual(self.original,self.db.load_games()['A'])
        self.write('later')
        b=self.db.load_games()['B']
        app.require_clear(b)
        with self.assertRaises(ValueError):app.require_clear(self.g)
        self.resume()
        self.assertEqual(self.files[0].read_text(),'unrecorded')
        self.assertEqual(next(self.home.glob('save.interrumpida-*/slot')).read_text(),'later')

    def test_unlink_failure_and_owner_change(self):
        self.fixture()
        unlink=Path.unlink
        def fail(path,*args,**kwargs):
            if path==app.restore_marker(self.home/'save'):raise PermissionError()
            return unlink(path,*args,**kwargs)
        with patch.object(Path,'unlink',fail),self.assertRaises(PermissionError):
            app.restore(self.g,self.archive,manual=True,transaction=app.RestoreCommit(self.db,'A',self.g))
        self.g=self.db.load_games()['A']
        self.assertEqual(self.g['id'],self.archive.name)
        self.write('next')
        self.db.remember_account('wrong')
        with self.assertRaises(ValueError):self.resume()
        self.db.remember_account('owner')
        self.resume()
        self.assertEqual(self.files[0].read_text(),'next')

    def test_race(self):
        for field in ('account','path'):
            with self.subTest(field=field):
                self.fixture()
                tx=app.RestoreCommit(self.db,'A',self.g)
                commit=self.db.commit_restore
                def changed(*args):
                    other=ProfileDB(self.db.path)
                    if field=='account':other.remember_account('other')
                    else:
                        profiles=other.load_games()
                        profiles['B']['save']=self.g['save']
                        other.save_games(profiles)
                    commit(*args)
                with patch.object(self.db,'commit_restore',changed),self.assertRaises(PermissionError):
                    app.restore(self.g,self.archive,manual=True,transaction=tx)
                self.assertEqual(self.db.load_games()['A'],self.original)
                self.assertTrue(app.recovery_pending(self.g))
                self.assertEqual(next(self.home.glob('save.previa-*/slot')).read_text(),'unrecorded')

    def test_deferred_multiroot_drive_commit(self):
        for changed in (False,True):
            with self.subTest(changed=changed):
                self.fixture(True)
                self.db.save_root('owner','folder','test')
                stored=self.db.load_games()
                self.g.update(account='owner',drive_root='folder')
                stored['A']=self.g.copy()
                self.db.save_games(stored)
                tx=app.RestoreCommit(self.db,'A',self.g,defer=True)
                work=self.g.copy()
                app.restore(work,self.archive,manual=True,transaction=tx)
                self.assertTrue(app.recovery_pending(self.g))
                self.assertEqual(self.db.load_games(),stored)
                args=('owner',self.db.root_for('owner'),stored,True)
                if changed:
                    self.files[1].write_text('changed')
                    with self.assertRaises(ValueError):tx.commit(args)
                    self.assertEqual(self.db.load_games(),stored)
                    self.assertTrue(app.recovery_pending(self.g))
                    self.resume()
                    self.assertEqual(self.files[1].read_text(),'unrecorded')
                    self.assertEqual(next(self.home.glob('extra.interrumpida-*')).read_text(),'changed')
                else:
                    tx.commit(args)
                    tx.remove()
                    self.assertFalse(app.recovery_pending(self.g))
                    self.assertEqual(self.db.load_games()['A'],work)
                self.assertEqual(self.db.load_games()['B'],stored['B'])

    def test_external_before_first_move(self):
        for multi in (False,True):
            self.fixture(multi)
            self.interrupted('after_marker')
            self.write('played')
            self.resume()
            self.assertEqual([f.read_text() for f in self.files],['played']*len(self.files))

    def test_downgrade(self):
        import json
        for multi in (False,True):
            self.fixture(multi)
            self.interrupted('committed' if multi else 'before_commit')
            if multi:self.write('played')
            marker=next(iter(app.recovery_records(self.g)))
            data=json.loads(marker.read_text())
            del data['r1']
            marker.write_text(json.dumps(data))
            with self.assertRaises(ValueError):self.resume()
            self.assertTrue(marker.exists())
            self.assertEqual(self.files[0].read_text(),'played' if multi else 'first')

    def test_rollback_unlink(self):
        self.fixture()
        self.interrupted('before_commit')
        marker=next(iter(app.recovery_records(self.g)))
        unlink=Path.unlink
        def fail(p,*args,**kw):
            if p==marker:raise PermissionError()
            return unlink(p,*args,**kw)
        with patch.object(Path,'unlink',fail),self.assertRaises(PermissionError):self.resume()
        self.assertEqual(self.files[0].read_text(),'unrecorded')
        self.write('played')
        self.db=ProfileDB(self.db.path)
        self.resume()
        self.assertEqual(self.files[0].read_text(),'played')

    def test_partial_rollback(self):
        self.fixture(True)
        self.interrupted('before_commit')
        code="""
from test_restore_commit import *
db=ProfileDB()
g=db.load_games()['A']
tx=app.RestoreCommit(db,'A',g)
plan=app.recovery_plan(g,transaction=tx)
rename=Path.rename
def move(p,d):
    rename(p,d)
    if '.previa-' in p.name:os._exit(79)
with patch.object(Path,'rename',move):
    app.recover_pending(g,plan,lambda:None,transaction=tx)
"""
        self.assertEqual(subprocess.run([sys.executable,'-c',code],env=self.env,cwd=Path(__file__).parent).returncode,79)
        next(f for f in self.files if f.read_text()=='unrecorded').write_text('played')
        before=[f.read_bytes() for f in self.files]
        self.resume()
        self.assertEqual(before,[f.read_bytes() for f in self.files])

    def test_keep_active_only_fills_verified_missing(self):
        self.fixture(True)
        self.interrupted('before_commit')
        self.files[0].write_text('external')
        displaced=self.home/'separate'
        self.files[1].rename(displaced)
        tx=app.RestoreCommit(self.db,'A',self.g)
        tx.keep_active=True
        plan=app.recovery_plan(self.g,transaction=tx)
        self.assertEqual(len(plan[5]),1)
        old,dest=plan[5][0]
        self.assertEqual(dest,self.files[1])
        old.write_text('tampered')
        with self.assertRaises(ValueError):
            app.recover_pending(self.g,plan,lambda:None,transaction=tx)
        self.assertFalse(dest.exists())
        old.write_text('unrecorded')
        plan=app.recovery_plan(self.g,transaction=tx)
        app.recover_pending(self.g,plan,lambda:None,transaction=tx)
        self.assertEqual(self.files[0].read_text(),'external')
        self.assertEqual(dest.read_text(),'unrecorded')
        self.assertEqual(displaced.read_text(),'first')
        self.assertEqual(self.db.load_games()['A'],self.original)
