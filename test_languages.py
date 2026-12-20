import ast
import os
import string
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox

import idiomas
import Partidas

class Languages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for ctx in (patch.object(idiomas, 'settings', self.home/'.savephoenix-lang'),
                    patch.object(idiomas, 'current', 'es'),
                    patch.object(Path, 'home', return_value=self.home),
                    patch.dict(os.environ,LOCALAPPDATA=str(self.home))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_catalog(self):
        used = set()
        for name in ['Partidas.py', 'Demo.py', 'arcade.py', 'intercambio.py', 'ubicaciones.py', 'nube.py', 'drive_folders.py', 'report_ui.py', 'metricas.py']:
            tree = ast.parse(Path(__file__).with_name(name).read_text(encoding='utf-8'))
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, 'id', '') in ('tr','label','option','button'):
                    if n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value:
                        used.add(n.args[0].value)
        self.assertEqual(used, set(idiomas.catalog))
        def fields(s):
            return sorted(k for _,k,_,_ in string.Formatter().parse(s) if k)
        for key, values in idiomas.catalog.items():
            self.assertEqual(set(values), {'en','pt'})
            for text in values.values():
                self.assertTrue(text.strip())
                self.assertEqual(fields(key),fields(text))
                self.assertEqual(key.count('\n'),text.count('\n'))

    def test_preferences(self):
        idiomas.settings.write_bytes(b'\xff')
        self.assertIn(idiomas.detect(), idiomas.names)
        for code in idiomas.names:
            idiomas.select(code)
            self.assertEqual(idiomas.detect(),code)
        with self.assertRaises(ValueError):
            idiomas.select('unknown')

    def test_switch_and_restore(self):
        buttons = {}
        def button(*args, **kw):
            widget = MagicMock()
            buttons[kw['text']] = widget,kw['command']
            return widget
        language, pick, history = MagicMock(),MagicMock(),MagicMock()
        pick.get.return_value='Pokémon Æ'
        history.curselection.return_value=(0,)
        save = self.home/'Jogo ñ'
        copies = self.home/'Backups'
        save.mkdir()
        copies.mkdir()
        slot = save/'slot.sav'
        slot.write_bytes(b'original')
        with patch.multiple(tk,Tk=MagicMock(),Listbox=MagicMock(return_value=history),
                            BooleanVar=lambda value=False:MagicMock(get=lambda:value)), \
             patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),
                            Button=button,Checkbutton=button,Combobox=MagicMock(side_effect=[language,pick])), \
             patch.object(simpledialog,'askstring',return_value=pick.get()), \
             patch.object(filedialog,'askdirectory',side_effect=[str(save),str(copies)]), \
             patch.object(messagebox,'askokcancel',return_value=True), \
             patch.object(messagebox,'showerror',side_effect=AssertionError), \
             patch.object(messagebox,'askyesno',return_value=True) as confirm:
            with patch('arcade.shell'):
                Partidas.main()
            def add_game(parent,name,g,conn,accept,*args):
                accept(pick.get(),dict(save=str(save),cloud=str(copies)))
            with patch('arcade.editor',side_effect=add_game), patch('arcade.add_kind',return_value='game'):
                buttons['Agregar'][1]()
            buttons['Respaldar ahora'][1]()
            switch = language.bind.call_args.args[1]
            for index,code in enumerate(idiomas.names):
                language.current.return_value=index
                switch(None)
                self.assertEqual(idiomas.current,code)
                buttons['Respaldar ahora'][0].config.assert_called_with(text=idiomas.tr('Respaldar ahora'))
                slot.write_bytes(b'changed')
                buttons['Restaurar versión seleccionada'][1]()
                self.assertIn(str(save),confirm.call_args.args[1])
                self.assertIn('.zip',confirm.call_args.args[1])
                self.assertEqual(slot.read_bytes(),b'original')
            self.assertEqual(len(list(copies.glob('*.zip'))),1)

if __name__=='__main__':
    unittest.main()
