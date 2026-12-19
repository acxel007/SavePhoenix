import gc
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import catalogo_local as catalog
import Partidas
from perfil_db import ProfileDB


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.save = self.home/'Factorio'/'saves'
        self.save.mkdir(parents=True)
        self.slot = self.save/'slot'
        self.slot.write_bytes(b'example')
        for ctx in (patch.object(catalog, '_roaming', return_value=self.home),
                    patch.object(Path, 'home', return_value=self.home),
                    patch.dict(os.environ, LOCALAPPDATA=tmp.name, APPDATA=tmp.name),
                    patch('idiomas.current', 'es')):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_exact_no_enumeration_or_content(self):
        with patch.object(Path,'open',side_effect=AssertionError), patch('os.scandir',side_effect=AssertionError):
            self.assertEqual(catalog.locate('427520'), ('Factorio',self.save))
            for value in ('Factorio','42752','0427520','413150','../427520'):
                self.assertIsNone(catalog.locate(value))
        first, second = catalog.CATALOG
        with patch.object(catalog,'CATALOG',(dict(first,title='Factorio'),second)):
            self.assertIsNone(catalog.locate('413150'))
        with patch.object(catalog,'CATALOG',(second,second)):
            self.assertIsNone(catalog.locate('427520'))
        other = self.home/'StardewValley'/'Saves'
        other.mkdir(parents=True)
        self.assertEqual(catalog.locate('413150'), ('Stardew Valley',other))

    def test_untrusted(self):
        profile = r'C:\Users\Demo'
        self.assertTrue(catalog._trusted_profile(profile,profile+r'\AppData\Roaming'))
        for path in (r'\\server\share',r'D:\Other',r'..\AppData',r'C:\Users\Other\AppData\Roaming'):
            self.assertFalse(catalog._trusted_profile(profile,path))
        with patch.object(catalog,'_roaming',return_value=None):
            self.assertIsNone(catalog.locate('427520'))
        for change in (dict(root='HOME'), dict(relative='../saves'), dict(relative='C:/saves')):
            with patch.object(catalog,'CATALOG',(dict(catalog.CATALOG[1],**change),)):
                self.assertIsNone(catalog.locate('427520'))

    def test_link_in_parent(self):
        real = self.home/'real'
        self.save.parent.rename(real)
        try:self.save.parent.symlink_to(real,target_is_directory=True)
        except OSError as exc:self.skipTest(str(exc))
        self.assertIsNone(catalog.locate('427520'))

    def test_tk_offline_add(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        manual=self.home/'manual'
        manual.mkdir()
        (manual/'progress').write_bytes(b'level 1')
        def tree(parent):
            for w in parent.winfo_children():
                yield w
                yield from tree(w)
        def click(text):
            next(w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==text).invoke()
        def add(known):
            def edit():
                win=root.grab_current()
                try:
                    self.assertTrue(any(isinstance(w,ttk.Label) and 'Drive sin conectar' in w.cget('text') for w in tree(win)))
                    if known:
                        box=next(w for w in tree(win) if isinstance(w,tk.Listbox))
                        click('Buscar partidas conocidas')
                        self.assertEqual(box.size(),0)
                        click('Buscar partidas conocidas')
                        self.assertIn(str(self.save),box.get(0))
                        self.assertFalse(db.load_games())
                        self.assertFalse((self.home/'.partidas-cache').exists())
                    else:
                        next(w for w in tree(win) if type(w) is ttk.Entry).insert(0,'Manual')
                        click('+ Carpeta')
                    click('Guardar configuración')
                except Exception as exc:
                    errors.append(exc)
                    win.destroy()
            root.after(30,lambda:click('Agregar juego'))
            root.after(120,edit)
            click('Agregar')
            if errors:raise errors[0]
        errors=[]
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch.object(Partidas,'monitor_supported',return_value=False),
              patch('nube.credentials_path',return_value=self.home/'missing.json'),
              patch('nube.connect') as connect,patch('socket.socket.connect') as network,
              patch('tkinter.filedialog.askdirectory',return_value=str(manual)),
              patch('tkinter.simpledialog.askstring',return_value='427520'),
              patch('tkinter.messagebox.askyesno',side_effect=[False,True]),
              patch('tkinter.messagebox.showerror') as error):
            Partidas.main()
            root.update()
            add(True)
            add(False)
            self.assertEqual(db.load_games()['Factorio']['save'],str(self.save))
            self.assertEqual(db.load_games()['Manual']['save'],str(manual))
            self.assertEqual(self.slot.read_bytes(),b'example')
            self.assertFalse(list(self.home.rglob('*.zip')))
            click('Respaldar ahora')
            self.assertEqual(len(list(Path(db.load_games()['Manual']['cloud']).glob('PG-*.zip'))),1)
            connect.assert_not_called()
            network.assert_not_called()
            error.assert_not_called()
