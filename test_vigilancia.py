import unittest
from unittest.mock import patch

import vigilancia


class ProcessMatching(unittest.TestCase):
    expected = r"C:\Games\Example\game.exe"
    alternative = r"E:\Other\game.exe"

    def test_requires_exact_path_and_normalizes_windows_variants(self):
        matches = vigilancia._match(
            [self.expected, self.alternative],
            [('GAME.EXE', r'\\?\C:\GAMES\Example\.\\GAME.exe')])
        self.assertEqual(matches, {self.expected: True, self.alternative: False})

    def test_known_running_wins_over_unknown_same_name(self):
        matches = vigilancia._match(
            [self.expected, self.alternative, r"C:\Games\Other.exe"],
            [('game.exe', None), ('GAME.EXE', self.expected)])
        self.assertEqual(matches, {
            self.expected: True, self.alternative: None, r"C:\Games\Other.exe": False,
        })

    def test_windows_snapshot_error_is_not_absence(self):
        with patch.object(vigilancia.os, 'name', 'nt'), \
             patch.object(vigilancia, '_resolved_key', side_effect=vigilancia._path_key), \
             patch.object(vigilancia, '_windows_processes', side_effect=OSError):
            self.assertEqual(vigilancia.snapshot([self.expected]), {self.expected: None})

    def test_windows_queries_only_matching_basenames(self):
        with patch.object(vigilancia.os, 'name', 'nt'), \
             patch.object(vigilancia, '_resolved_key', side_effect=vigilancia._path_key), \
             patch.object(vigilancia, '_windows_processes',
                          return_value=[('game.exe', self.alternative)]) as procs:
            self.assertEqual(vigilancia.snapshot([self.expected]), {self.expected: False})
            procs.assert_called_once_with({'game.exe'})

    def test_extended_unc_paths(self):
        expected = r'\\server\share\Games\game.exe'
        exists = r'\\?\UNC\SERVER\SHARE\Games\game.exe'
        self.assertEqual(vigilancia._match([expected], [('game.exe', exists)]), {expected: True})


class WatcherTests(unittest.TestCase):
    def test_no_event_when_already_closed_at_startup(self):
        w = vigilancia.Watcher()
        self.assertEqual(w.update({'g': False}, now=0), [])
        self.assertEqual(w.update({'g': False}, now=20), [])

    def test_emits_once_per_confirmed_close(self):
        w = vigilancia.Watcher()
        timeline = [(0, True, []), (3, False, []), (9, False, []), (10, False, ['g']),
                    (13, False, []), (18, True, []), (21, False, []), (28, False, ['g'])]
        for at, state, events in timeline:
            with self.subTest(at=at):
                self.assertEqual(w.update({'g': state}, now=at), events)

    def test_unknown_and_quick_reopen_reset_quiet_timer(self):
        w = vigilancia.Watcher(quiet_seconds=6)
        timeline = [(0, True, []), (3, False, []), (5, None, []), (11, False, []),
                    (15, True, []), (18, False, []), (23, False, []), (24, False, ['g'])]
        for at, state, events in timeline:
            with self.subTest(at=at):
                self.assertEqual(w.update({'g': state}, now=at), events)

    def test_no_close_until_every_instance_has_exited(self):
        path = r'C:\Games\example.exe'
        w = vigilancia.Watcher(quiet_seconds=6)
        both = [('example.exe', path), ('example.exe', path)]
        for at, procs, result in [(0, both, []), (3, both[:1], []), (7, both[:1], []),
                                  (10, [], []), (16, [], [path])]:
            self.assertEqual(w.update(vigilancia._match([path], procs), now=at), result)

    def test_removing_a_game_drops_run_without_an_event(self):
        w = vigilancia.Watcher(quiet_seconds=0)
        self.assertEqual(w.update({'g': True}, now=0), [])
        self.assertEqual(w.update({}, now=3), [])
        self.assertEqual(w.update({'g': False}, now=8), [])


if __name__ == '__main__':
    unittest.main()

