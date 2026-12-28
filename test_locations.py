import errno
import tempfile
import unittest
import subprocess
import json
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import Partidas as app
from ubicaciones import journal, previous, recover_set, roots


class Locations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.save = self.home / 'game'
        self.cloud = self.home / 'cloud'
        self.slot = self.home / 'slot.sav'
        self.save.mkdir()
        self.cloud.mkdir()
        self.g = dict(save=str(self.save), cloud=str(self.cloud), device='Legion',
                      locations=[dict(path=str(self.save), kind='folder'),
                                 dict(path=str(self.slot), kind='file')])
        self.write('A')
        self.extra = self.home / 'other.ini'
        self.extra.write_text('unrelated')
        app.backup(self.g)
        self.first = self.cloud / self.g['id']
        self.write('B')

    def write(self, text):
        for f in (self.slot, self.save / 'game.bin'):
            f.write_text(text)

    def check(self, text):
        for f in (self.slot, self.save / 'game.bin'):
            self.assertEqual(text, f.read_text())
        self.assertEqual('unrelated', self.extra.read_text())

    def test_failed_commit_preserves_set(self):
        from perfil_db import ProfileDB,Observation
        db=ProfileDB(self.home/'synthetic.db',self.home/'missing')
        db.save_games({'G':self.g})
        other=ProfileDB(db.path,self.home/'missing')
        def barrier():
            db.require_unobserved('G',self.g,None,{},barrier=True)
        def fail(record,updated):
            self.check('A')
            self.assertTrue(journal(roots(self.g)).exists())
            task=Observation.capture(db.device,'G',self.g,None)
            with self.assertRaises(BlockingIOError):other.mark_observed('G',task,self.g,None)
            raise OSError('commit')
        with self.assertRaisesRegex(OSError,'commit'):
            app.restore(self.g,self.first,manual=True,publication=app.Publication(barrier,fail))
        profile=ProfileDB(db.path,self.home/'missing').load_games()['G']
        self.assertTrue(app.recovery_pending(profile))
        self.check('A')
        app.recover_pending(profile,app.recovery_plan(profile),lambda:None)
        self.check('B')

    def pending_review(self):
        items=roots(self.g)
        for path,_ in items:path.rename(previous(path,'1'*16))
        self.save.mkdir()
        self.write('A')
        marker=journal(items)
        marker.write_text(json.dumps(dict(token='1'*16,present=[True,True])))
        return marker,app.recovery_plan(self.g)

    def test_after_last_guard(self):
        marker,plan=self.pending_review()
        calls=[]
        def guard():
            calls.append(1)
            if len(calls)==2:self.slot.write_text('changed after review')
        with self.assertRaises(ValueError):app.recover_pending(self.g,plan,guard)
        self.assertTrue(marker.exists())
        self.assertEqual(self.slot.read_text(),'changed after review')
        self.assertEqual(previous(self.slot,'1'*16).read_text(),'B')
        self.assertFalse(list(self.home.glob('*.interrumpida-*')))

    def test_between_moves(self):
        marker,plan=self.pending_review()
        rename=Path.rename
        def replace(path,dest):
            result=rename(path,dest)
            if path==self.save:
                self.slot.rename(self.home/'other')
                self.slot.write_text('A')
            return result
        with patch.object(Path,'rename',replace),self.assertRaises(ValueError):
            app.recover_pending(self.g,plan,lambda:None)
        self.assertTrue(marker.exists())
        self.assertFalse(self.save.exists())
        self.assertEqual(self.slot.read_text(),'A')
        self.assertEqual(previous(self.slot,'1'*16).read_text(),'B')
        app.recover_pending(self.g,app.recovery_plan(self.g),lambda:None)
        self.check('B')
        self.assertFalse(marker.exists())

    def test_reviewed_marker_replaced_after_first_move(self):
        marker,plan=self.pending_review()
        rename=Path.rename
        def replace(path,dest):
            result=rename(path,dest)
            if path==self.save:
                rename(marker,self.home/'saved-journal')
                marker.write_bytes((self.home/'saved-journal').read_bytes())
            return result
        with patch.object(Path,'rename',replace),self.assertRaises(ValueError):
            app.recover_pending(self.g,plan,lambda:None)
        self.assertTrue(marker.exists())
        self.assertFalse(self.save.exists())
        self.assertTrue(previous(self.save,'1'*16).is_dir())
        self.assertEqual(self.slot.read_text(),'A')

    def test_occupied_displacement(self):
        marker,plan=self.pending_review()
        dest=plan[5][0][1]
        def occupy():dest.write_bytes(b'other')
        with self.assertRaises(ValueError):app.recover_pending(self.g,plan,occupy)
        self.assertEqual(dest.read_bytes(),b'other')
        self.assertTrue(marker.exists())
        self.check('A')

    def test_invalid_later_previous_does_not_start_recovery(self):
        items = roots(self.g)
        token = '1' * 16
        marker = journal(items)
        original = self.first.read_bytes()
        for path, _ in items:
            path.rename(previous(path, token))
        self.save.mkdir()
        self.write('A')
        old_slot = previous(self.slot, token)
        preserved = self.home/'preserved'
        old_slot.rename(preserved)
        old_slot.mkdir()
        record = json.dumps(dict(token=token, present=[True, True]))
        marker.write_text(record)
        with self.assertRaises(ValueError):
            recover_set(items)
        self.check('A')
        self.assertEqual(marker.read_text(), record)
        self.assertEqual((previous(self.save, token)/'game.bin').read_text(), 'B')
        self.assertFalse(list(self.home.glob('*.interrumpida-*')))
        old_slot.rmdir()
        preserved.rename(old_slot)
        recover_set(items)
        self.check('B')
        self.assertFalse(marker.exists())
        self.assertEqual(self.first.read_bytes(), original)
        self.assertEqual(next(self.home.glob('game.interrumpida-*')).joinpath('game.bin').read_text(), 'A')
        self.assertEqual(next(self.home.glob('slot.sav.interrumpida-*')).read_text(), 'A')

    def test_bad_journal_or_destination_keeps_pending_set(self):
        items = roots(self.g)
        marker = journal(items)
        token = '2' * 16
        self.save.rename(previous(self.save, token))
        self.save.mkdir()
        (self.save/'game.bin').write_text('A')
        valid = json.dumps(dict(token=token, present=[True, True]))
        for raw in ['{"token":', '[]', '{}', valid.replace('"'+token+'"','1'),
                    valid.replace('true','1'), valid.replace('true, true','true'),
                    valid.replace('true, true','false, true'), '{"token":"'+token+'",'+valid[1:]]:
            with self.subTest(raw=raw):
                marker.write_text(raw)
                with self.assertRaises(ValueError):
                    recover_set(items)
                self.assertEqual(marker.read_text(), raw)
                self.assertEqual((self.save/'game.bin').read_text(), 'A')
        marker.write_text(valid)
        preserved = self.home/'preserved'
        self.slot.rename(preserved)
        self.slot.mkdir()
        with self.assertRaises(ValueError):
            recover_set(items)
        self.assertEqual((self.save/'game.bin').read_text(), 'A')
        self.assertEqual(marker.read_text(), valid)
        self.slot.rmdir()
        preserved.rename(self.slot)
        recover_set(items)
        self.check('B')

    def test_unpublished_journal_and_stages_cleaned_after_failure(self):
        def partial(record, stream):
            stream.write('{"token":')
            raise OSError(errno.ENOSPC, 'full')
        original = self.first.read_bytes()
        for target, failure in [('ubicaciones.shutil.copyfileobj', OSError(errno.ENOSPC, 'full')),
                                ('ubicaciones.json.dump', partial),
                                ('ubicaciones.Path.rename', PermissionError('busy'))]:
            with self.subTest(target=target), patch(target, side_effect=failure):
                with self.assertRaises(OSError):
                    app.restore(self.g, self.first)
                self.check('B')
                self.assertFalse(list(self.home.glob('.savephoenix-*')))
                self.assertEqual(self.first.read_bytes(), original)
        app.restore(self.g, self.first)
        self.check('A')

    def test_failed_publication_keeps_unrelated_files(self):
        from ubicaciones import _publish_journal
        marker = journal(roots(self.g))
        token = '3' * 16
        tmp = marker.with_suffix('.' + token)
        tmp.write_bytes(b'unrelated')
        with self.assertRaises(FileExistsError):
            _publish_journal(marker, token, [True, True])
        self.assertEqual(tmp.read_bytes(), b'unrelated')
        tmp.unlink()
        pending = json.dumps(dict(token='4' * 16, present=[True, True]))
        marker.write_text(pending)
        with self.assertRaises(ValueError):
            _publish_journal(marker, token, [True, True])
        self.assertEqual(marker.read_text(), pending)
        self.assertFalse(tmp.exists())
        self.check('B')

    def test_alternate_before_publish(self):
        self.alternate_before_publish(False,False)

    def test_alternate_before_precommit(self):
        self.alternate_before_publish(False,True)

    def test_legacy_before_publish(self):
        self.alternate_before_publish(True,False)

    def test_legacy_before_precommit(self):
        self.alternate_before_publish(True,True)

    def alternate_before_publish(self,legacy,reviewed):
        g=dict(self.g)
        if legacy:
            g['locations']=[dict(row,label=label) for row,label in zip(g['locations'],('z','a'))]
            self.write('A')
            app.backup(g)
            self.write('B')
        alt=journal([(self.save,'folder'),(self.slot,'file')]) if legacy else app.restore_marker(self.save)
        self.assertNotEqual(alt,journal(roots(g)))
        raw=json.dumps(dict(token='b'*16,present=[True,True]) if legacy
                       else dict(previous='game.previa-12345678'))
        before=g.copy()
        calls=[]
        def guard():
            calls.append(1)
            if len(calls)==2:alt.write_text(raw)
        with self.assertRaises(ValueError):
            app.restore(g,self.cloud/g['id'],manual=True,require_closed=guard,
                        precommit=(lambda:None) if reviewed else None)
        self.assertEqual(alt.read_text(),raw)
        self.assertFalse(journal(roots(g)).exists())
        self.assertEqual(g,before)
        self.check('B')

    def test_replaced_journal_between_moves(self):
        marker=journal(roots(self.g))
        before=self.g.copy()
        rename=Path.rename
        saved=self.home/'original-record'
        moved=[]
        def inject(src,dst):
            rename(src,dst)
            if src==self.save:
                moved.append(dst)
                rename(marker,saved)
                marker.write_bytes(saved.read_bytes())
        with patch.object(Path,'rename',inject),self.assertRaises(ValueError):
            app.restore(self.g,self.first,manual=True)
        self.assertEqual(self.g,before)
        self.assertEqual(marker.read_bytes(),saved.read_bytes())
        self.assertFalse(self.save.exists())
        self.assertEqual((moved[0]/'game.bin').read_text(),'B')
        self.assertEqual(self.slot.read_text(),'B')

    def test_slots_and_trial(self):
        self.assertEqual('Legion', app.info(self.first)['device'])
        self.assertNotIn(str(self.home), str(app.info(self.first)))
        app.begin_trial(self.g)
        self.write('C')
        app.rollback(self.g)
        self.check('B')
        app.restore(self.g, self.first, manual=True)
        self.check('A')
        self.assertEqual(len(app.history(self.g)), 1)

    def test_terminate_between_roots(self):
        program = """
from pathlib import Path
import sys, json, os
import Partidas
native = Path.rename
def rename(p, dest):
    native(p, dest)
    if str(dest)==g['save']:
        os._exit(42)
g=json.loads(sys.argv[1])
Path.rename=rename
Partidas.restore(g,Path(sys.argv[2]))
"""
        child = subprocess.run([sys.executable, '-c', program, json.dumps(self.g), str(self.first)],
                               cwd=Path(__file__).parent, timeout=30)
        self.assertEqual(42, child.returncode)
        with self.assertRaises(ValueError):app.paths(self.g)
        app.recover_pending(self.g,app.recovery_plan(self.g),lambda:None)
        self.check('B')

    def test_browse_legacy_pending(self):
        items=roots(self.g)
        token='c'*16
        self.save.rename(previous(self.save,token))
        marker=journal(items)
        marker.write_text(json.dumps(dict(token=token,present=[True,True])))
        self.assertEqual(app.history(self.g),[self.first])
        self.assertEqual(app.graph(self.g)[0],[self.first.name])
        self.assertTrue(marker.exists())
        self.assertFalse(self.save.exists())
        with self.assertRaises(ValueError):app.backup(self.g)
        self.assertTrue(marker.exists())

    def test_stale_or_dirty_apply(self):
        app.backup(self.g)
        app.restore(self.g, self.first)
        newer = app.candidate(self.g)
        self.write('local')
        with self.assertRaises(ValueError):
            app.apply_ready(self.g, newer.name, lambda: None)
        self.check('local')

    def test_incompatible_layout(self):
        with self.assertRaises(ValueError):
            app.restore(dict(save=str(self.save),cloud=str(self.cloud)), self.first)
        self.check('B')

    def test_wrong_game_is_rejected_before_replacement(self):
        self.g['game_key']='one'
        app.backup(self.g)
        self.write('C')
        with self.assertRaises(ValueError):
            app.restore(dict(self.g,game_key='another'),self.cloud/self.g['id'])
        self.check('C')

    def test_restart_during_commit(self):
        def guard():
            if self.slot.exists() and (self.save / 'game.bin').read_text()=='A':
                raise ValueError()
        with self.assertRaises(ValueError):
            app.restore(self.g,self.first,require_closed=guard)
        self.check('B')

    def test_two_devices_restore_by_id_not_order_or_physical_folder_name(self):
        pc_game = self.home / 'progress-pc'
        pc_settings = self.home / 'settings-pc'
        go_game = self.home / 'different-game-folder'
        go_settings = self.home / 'different-options-folder'
        for folder in (pc_game, pc_settings, go_game, go_settings):
            folder.mkdir()
        (pc_game / 'partida.sav').write_text('nivel 3')
        (pc_settings / 'opciones.ini').write_text('audio=70')
        (go_game / 'partida.sav').write_text('nivel 1')
        (go_settings / 'opciones.ini').write_text('audio=10')

        def profile(first, second):
            rows = [dict(path=str(p), kind='folder', label=k) for p, k in (first, second)]
            return dict(save=rows[0]['path'], cloud=str(self.cloud), game_key='separate-game', locations=rows)

        pc = profile((pc_game, 'Progress'), (pc_settings, 'SetTings'))
        go = profile((go_settings, 'settings'), (go_game, 'PROGRESS'))
        app.backup(pc)
        app.restore(go, self.cloud / pc['id'])
        self.assertEqual((go_game / 'partida.sav').read_text(), 'nivel 3')
        self.assertEqual((go_settings / 'opciones.ini').read_text(), 'audio=70')
        self.assertEqual({f.name for f in go_game.iterdir()}, {'partida.sav'})
        self.assertEqual({f.name for f in go_settings.iterdir()}, {'opciones.ini'})

    def test_same_kind_but_unmatched_ids_dont_restore(self):
        altered = [dict(row) for row in self.g['locations']]
        altered[0]['label'] = 'different-id'
        target = dict(self.g, locations=altered)
        with self.assertRaises(ValueError):
            app.restore(target, self.first)
        self.check('B')

    def test_duplicate_ids_are_rejected_case_insensitively(self):
        same_ids = [dict(row, label=value) for row, value in
                    zip(self.g['locations'], ('Duplicado', 'DUPLICADO'))]
        with self.assertRaises(ValueError):
            app.backup(dict(self.g, locations=same_ids))
        self.check('B')

    def test_legacy_positional_multilocation_is_not_autointerpreted(self):
        archive = self.home / 'legacy.zip'
        with zipfile.ZipFile(self.first) as current, zipfile.ZipFile(archive, 'w') as old:
            for name in current.namelist():
                data = current.read(name)
                if name == 'index.json':
                    index = json.loads(data)
                    index['layout'] = ['/', self.slot.name]
                    data = json.dumps(index)
                old.writestr(name, data)
        with self.assertRaises(ValueError):
            app.restore(self.g, archive)
        self.check('B')

    def test_pending_legacy_local_journal_is_recovered_in_legacy_order(self):
        raw = [(self.save, 'folder'), (self.slot, 'file')]
        g = dict(self.g, locations=[dict(self.g['locations'][0], label='z-last'),
                                    dict(self.g['locations'][1], label='a-first')])
        token = '0123456789abcdef'
        marker = journal(raw)
        self.save.rename(previous(self.save, token))
        marker.write_text(json.dumps(dict(token=token, present=[True, True])))
        with self.assertRaises(ValueError):app.paths(g)
        app.recover_pending(g,app.recovery_plan(g),lambda:None)
        self.check('B')
        self.assertFalse(marker.exists())

    def test_unchanged_local_progress_can_be_resaved_into_identity_layout(self):
        self.write('A')
        with zipfile.ZipFile(self.first) as current:
            contents = {name: current.read(name) for name in current.namelist()}
        index = json.loads(contents['index.json'])
        index['layout'] = ['/', self.slot.name]
        contents['index.json'] = json.dumps(index)
        with zipfile.ZipFile(self.first, 'w') as old:
            for name, content in contents.items():
                old.writestr(name, content)
        self.assertTrue(app.backup(self.g))
        newer = self.cloud / self.g['id']
        self.assertNotEqual(self.first, newer)
        self.assertTrue(all(key.startswith('v2:') for key in app.info(newer)['layout']))
        self.assertFalse(app.backup(self.g))
        self.assertEqual(len(app.history(self.g)), 2)
