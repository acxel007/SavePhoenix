import tempfile
import unittest
import subprocess
import json
import sys
from pathlib import Path
from unittest.mock import patch

import Partidas as app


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
