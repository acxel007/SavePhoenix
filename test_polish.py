import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Partidas as app
import intercambio


class SafetyAndUsability(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.save, self.cache, self.share = (
            root / name for name in ("saves", "cache", "sync")
        )
        for folder in (self.save, self.cache, self.share):
            folder.mkdir()
        self.g = dict(
            save=str(self.save), cloud=str(self.cache), mirror=str(self.share)
        )
        self.slot = self.save / "level.sav"
        self.slot.write_bytes(b"1")
        app.backup(self.g)
        self.first = self.cache / self.g["id"]

    def test_damaged_archive_is_not_reported_as_unchanged(self):
        self.assertFalse(app.backup(self.g))
        self.first.write_bytes(b"damaged")
        self.assertTrue(app.backup(self.g))
        self.assertEqual(b"damaged", self.first.read_bytes())
        self.assertTrue(app.verified_base(self.g, app.local_files(self.g), self.cache))

    def test_changed_since_confirmation_aborts(self):
        self.slot.write_bytes(b"2")
        before = app.local_files(self.g)
        self.assertIn("level.sav", app.preview(self.g, self.first, before))
        self.slot.write_bytes(b"3")
        with self.assertRaises(ValueError):
            app.restore(self.g, self.first, expected=before)
        self.assertEqual(b"3", self.slot.read_bytes())

    def test_automatic_poll_skips_unchanged_bytes_but_manual_check_reads(self):
        def poll(background=True):
            intercambio.exchange(self.g, None, lambda: None, background=background)

        poll()
        poll()
        with patch.object(intercambio, "hash_file", wraps=app.hash_file) as hashed:
            poll()
            hashed.assert_not_called()
            poll(False)
            self.assertEqual(2, hashed.call_count)
        peer = self.share / self.first.name
        peer.write_bytes(b"?" * peer.stat().st_size)
        with self.assertRaises(ValueError):
            poll()

    def test_preview_includes_files_added_removed_and_changed(self):
        self.slot.write_bytes(b"2")
        (self.save / "extra.sav").write_bytes(b"extra")
        app.backup(self.g)
        self.slot.unlink()
        (self.save / "extra.sav").write_bytes(b"next")
        (self.save / "third.sav").write_bytes(b"other")
        text = app.preview(self.g, self.cache / self.g["id"])
        for name in ("level.sav", "extra.sav", "third.sav"):
            self.assertIn(name, text)
