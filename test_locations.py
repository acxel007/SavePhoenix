import tempfile
import unittest
import subprocess
import json
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import Partidas as app
from ubicaciones import journal, previous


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
        app.paths(self.g)
        self.check('B')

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
        app.paths(g)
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
