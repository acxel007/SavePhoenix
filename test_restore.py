"""Regression checks for ordinary saves, restore interruptions and Windows launch."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Partidas import backup, candidate, paths, prepare_to_play, restore, restore_marker


class RestoreSafety(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save = self.root / 'Partidas ñ'
        self.copies = self.root / 'Copias'
        self.save.mkdir()
        self.copies.mkdir()
        self.slot = self.save / 'slot.sav'
        self.profile = dict(save=str(self.save), cloud=str(self.copies), auto=True)
        self.slot.write_bytes(b'Level 1')
        backup(self.profile)
        self.level1 = self.copies / self.profile['id']
        self.slot.write_bytes(b'Level 2')
        backup(self.profile)
        self.level2 = self.copies / self.profile['id']

    def test_manual_restore_keeps_local_choice_until_a_new_save(self):
        old = restore(self.profile, self.level1, manual=True)
        profile = json.loads(json.dumps(self.profile))
        self.assertIsNone(candidate(profile))
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        self.assertEqual((old / self.slot.name).read_bytes(), b'Level 2')
        backup(profile)  # No game progress: do not lift the manual choice.
        self.assertIsNone(candidate(profile))
        self.assertTrue(profile['manual_restore'])
        self.slot.write_bytes(b'An alternate route from level 1')
        backup(profile)
        self.assertNotIn('manual_restore', profile)
        self.assertEqual(len(list(self.copies.glob('*.zip'))), 3)
        self.assertEqual((old / self.slot.name).read_bytes(), b'Level 2')
        self.assertTrue(self.level2.is_file())

    def hard_exit_during_restore(self, phase):
        # No real saves: a child process stops abruptly after an ordinary rename.
        program = """
import json, os, sys
from pathlib import Path
from unittest.mock import patch
from Partidas import restore
profile, snapshot, phase = json.loads(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
target = Path(profile['save'])
rename = Path.rename
def interrupted(self, dst):
    result = rename(self, dst)
    if (phase == 'after-old' and self == target) or (phase == 'after-new' and Path(dst) == target):
        os._exit(42)
    return result
with patch.object(Path, 'rename', interrupted):
    restore(profile, snapshot, manual=True)
"""
        result = subprocess.run(
            [sys.executable, '-c', program, json.dumps(self.profile), str(self.level1), phase],
            cwd=Path(__file__).resolve().parent, timeout=30, check=False)
        self.assertEqual(result.returncode, 42)
        self.assertTrue(restore_marker(self.save).is_file())

    def test_hard_exit_after_original_move_recovers_previous_version(self):
        self.hard_exit_during_restore('after-old')
        self.assertFalse(self.save.exists())
        paths(self.profile)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())
        paths(self.profile)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')

    def test_hard_exit_after_new_move_keeps_both_complete_versions(self):
        self.hard_exit_during_restore('after-new')
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        paths(self.profile)
        self.assertEqual(self.slot.read_bytes(), b'Level 1')
        previous = list(self.root.glob(self.save.name+'.previa-*'))
        self.assertEqual(len(previous), 1)
        self.assertEqual((previous[0] / self.slot.name).read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())

    def test_ordinary_rename_failure_recovers_original_before_returning(self):
        rename = Path.rename
        def fail(self, dst):
            if self.name.startswith('.savephoenix-stage-'):
                raise PermissionError('Simulated directory lock')
            return rename(self, dst)
        with patch.object(Path, 'rename', fail):
            with self.assertRaises(PermissionError):
                restore(self.profile, self.level1, manual=True)
        self.assertEqual(self.slot.read_bytes(), b'Level 2')
        self.assertFalse(restore_marker(self.save).exists())
        self.assertNotIn('manual_restore', self.profile)

    def test_known_new_version_still_restores_automatically(self):
        peer = self.root / 'Legion Go'
        peer.mkdir()
        profile = dict(save=str(peer), cloud=str(self.copies), auto=True)
        self.assertEqual(candidate(profile), self.level2)
        restore(profile, candidate(profile))
        self.assertIsNone(candidate(profile))
        self.assertEqual((peer/'slot.sav').read_bytes(), b'Level 2')

    def test_unavailable_drive_requires_consent_and_never_replaces_local(self):
        # The selected profile points to cached copies but Drive isn't connected.
        restore(self.profile,self.level1)
        self.profile['account']='testing-account'
        def unexpected_sync():
            raise AssertionError('An unavailable connection must not sync')
        self.assertIsNone(prepare_to_play(self.profile,None,unexpected_sync,lambda:False))
        self.assertEqual(prepare_to_play(self.profile,None,unexpected_sync,lambda:True),'offline')
        self.assertEqual(self.slot.read_bytes(),b'Level 1')

    def test_unavailable_drive_does_not_silently_start_an_empty_game(self):
        self.profile['account']='testing-account'
        self.slot.unlink()
        with self.assertRaises(ValueError):
            prepare_to_play(self.profile,None,lambda:None,lambda:True)


if __name__ == '__main__':
    unittest.main()
