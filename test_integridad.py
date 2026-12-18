import json
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

import idiomas
from integridad import verify, validate_paths
from Partidas import backup, digest, preview_restore, restore, scan


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save = self.root / 'save'
        self.copies = self.root / 'copies'
        self.save.mkdir()
        self.copies.mkdir()
        self.slot = self.save / 'a.sav'
        self.slot.write_bytes(b'original')
        self.g = dict(save=str(self.save), cloud=str(self.copies))
        backup(self.g)
        self.path = self.copies / self.g['id']

    def rewrite(self, data, expected=None):
        files = {'a.sav': digest(data) if expected is None else expected}
        with zipfile.ZipFile(self.path, 'w') as archive:
            archive.writestr('index.json', json.dumps(dict(files=files, parent=None)))
            archive.writestr('data/a.sav', data)

    def assert_untouched(self, content=b'original'):
        self.assertEqual(self.slot.read_bytes(), content)
        self.assertEqual(set(self.root.iterdir()), {self.save, self.copies})
        self.assertNotIn('manual_restore', self.g)

    def test_preview_counts_without_writing(self):
        self.slot.write_bytes(b'now')
        (self.save / 'b').write_bytes(b'same')
        (self.save / 'c').write_bytes(b'from backup')
        backup(self.g)
        (self.save / 'c').unlink()
        (self.save / 'd').write_bytes(b'local only')
        self.slot.write_bytes(b'changed')
        before = scan(self.save)
        plan = preview_restore(self.g, self.copies / self.g['id'])
        with patch.object(idiomas, 'current', 'es'):
            self.assertEqual(plan.summary(), 'Archivos verificados: 3\nNuevos: 1    Modificados: 1    Sin cambios: 1\nSolo en la carpeta anterior: 1')
        self.assertEqual(before, scan(self.save))
        self.assert_untouched(b'changed')

    def test_changed_after_prompt(self):
        plan = preview_restore(self.g, self.path)
        self.slot.write_bytes(b'new progress')
        with self.assertRaises(ValueError):
            restore(self.g, self.path, manual=True, preview=plan)
        self.assert_untouched(b'new progress')

    def test_different_valid_zip_after_prompt(self):
        plan = preview_restore(self.g, self.path)
        self.rewrite(b'other version')
        with self.assertRaises(ValueError):
            restore(self.g, self.path, manual=True, preview=plan)
        self.assert_untouched()

    def test_changed_at_last_process_check(self):
        def change():
            self.slot.write_bytes(b'last write')
        with self.assertRaises(ValueError):
            restore(self.g, self.path, manual=True, require_closed=change)
        self.assert_untouched(b'last write')

    def test_replaces_neither_local_nor_damaged_backup(self):
        self.path.write_bytes(b'interrupted')
        backup(self.g)
        self.assertNotEqual(self.path.name, self.g['id'])
        self.assertEqual(self.path.read_bytes(), b'interrupted')
        self.assertEqual(verify(self.copies / self.g['id']), scan(self.save))
        backup(self.g)
        self.assertEqual(len(list(self.copies.iterdir())), 2)
        self.assert_untouched()

    def test_valid_zip_with_wrong_hash(self):
        self.rewrite(b'other', digest(b'original'))
        with self.assertRaises(ValueError):
            preview_restore(self.g, self.path)
        with self.assertRaises(ValueError):
            restore(self.g, self.path, manual=True)
        self.assert_untouched()
        backup(self.g)
        self.assertNotEqual(self.path.name, self.g['id'])

    def test_duplicate_zip_entry_or_extra_file(self):
        for name in ['index.json', 'data/a.sav', 'data/extra']:
            self.rewrite(b'original')
            with warnings.catch_warnings(), zipfile.ZipFile(self.path, 'a') as z:
                warnings.simplefilter('ignore', UserWarning)
                z.writestr(name, b'original')
            with self.assertRaises(ValueError):
                verify(self.path)
            with self.assertRaises(ValueError):
                restore(self.g, self.path, manual=True)
            self.assert_untouched()

    def test_index_missing_file_or_repeated_key(self):
        for index in ['{"files":{"x":"' + digest(b'x') + '"}}',
                      '{"files":{},"files":{"a.sav":"' + digest(b'original') + '"}}']:
            with zipfile.ZipFile(self.path, 'w') as z:
                z.writestr('index.json', index)
                z.writestr('data/a.sav', b'original')
            with self.assertRaises(ValueError):
                verify(self.path)
            self.assert_untouched()

    def test_windows_names(self):
        for names in [['a', 'A'], ['slot', 'Slot/a'], ['../a'], ['NUL.txt'], ['x/COM¹'],
                      ['file:stream'], ['bad.'], ['a//b'], ['a\\b'], ['AUX .sav']]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                validate_paths(names)
        validate_paths(['Español/進捗.sav', 'Game/a', 'Game/b'])

    def test_multiblock_and_empty_file(self):
        self.slot.write_bytes(b'x' * (3 * 1024 * 1024 + 17))
        (self.save / 'empty').touch()
        with patch.object(Path, 'read_bytes', side_effect=AssertionError):
            backup(self.g)
            self.assertEqual(verify(self.copies / self.g['id']), scan(self.save))
