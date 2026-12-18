"""Exercise the actual Tk controls on Windows or under a virtual display."""
import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk, messagebox
from unittest.mock import patch

import idiomas
import Partidas


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


@unittest.skipUnless(os.name == 'nt' or os.getenv('DISPLAY'), 'Tk needs a display')
class WindowTests(unittest.TestCase):
    def test_compare_cancel_and_restore(self):
        for lang in idiomas.names:
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as td, \
                    patch.object(idiomas, 'current', lang), \
                    patch('nube.credentials_path', return_value=Path(td) / 'absent.json'), \
                    patch.object(Partidas, 'monitor_supported', return_value=False):
                self.check_controls(Path(td))

    def check_controls(self, home):
        save = home / 'save'
        copies = home / 'copies'
        save.mkdir()
        copies.mkdir()
        slot = save / 'demo.sav'
        slot.write_bytes(b'first')
        profile = dict(save=str(save), cloud=str(copies))
        Partidas.backup(profile)
        slot.write_bytes(b'second')
        cfg = home / 'profiles.json'
        Partidas.persist(cfg, {'Demo': profile})
        root = tk.Tk()
        try:
            with patch.object(root, 'mainloop'), patch.object(messagebox, 'showerror') as error, \
                    patch.object(messagebox, 'showinfo') as info, \
                    patch.object(messagebox, 'askyesno', side_effect=[False, True]) as confirm:
                Partidas.show_window(root, cfg)
                root.update()
                widgets = list(descendants(root))
                buttons = {w['text']: w for w in widgets if isinstance(w, ttk.Button)}
                history = next(w for w in widgets if isinstance(w, tk.Listbox))
                compare = buttons[idiomas.tr('Verificar y comparar')]
                restore = buttons[idiomas.tr('Restaurar versión seleccionada')]
                self.assertTrue(restore.instate(['disabled']))
                history.selection_set(0)
                history.event_generate('<<ListboxSelect>>')
                root.update()
                compare.invoke()
                info.assert_called_once()
                self.assertEqual(history.curselection(), (0,))
                restore.invoke()
                self.assertEqual(slot.read_bytes(), b'second')
                self.assertEqual(confirm.call_args.kwargs['default'], 'no')
                restore.invoke()
                error.assert_not_called()
                self.assertEqual(slot.read_bytes(), b'first')
                self.assertEqual(next(home.glob('save.previa-*/demo.sav')).read_bytes(), b'second')
        finally:
            root.destroy()
