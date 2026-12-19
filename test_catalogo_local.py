import gc
import time
import steam_local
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
        self.base=self.home/'steamapps'
        (self.base/'common'/'Demo').mkdir(parents=True)
        for ctx in (patch.object(steam_local,'_steam',return_value=self.home),
                    patch.object(steam_local,'idle',return_value=True),
                    patch.object(catalog, '_roaming', return_value=self.home),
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

    def manifest(self, flags=4, base=None):
        path=(base or self.base)/'appmanifest_427520.acf'
        path.write_text(f'"AppState" {{ "appid" "427520" "StateFlags" "{flags}" '
                        '"installdir" "Demo" "buildid" "12" }')
        return path

    def test_installed_only(self):
        def scan():return catalog.candidates(lambda:None)
        expected=[('427520','Factorio',self.save)]
        self.assertEqual(scan(),[])
        self.assertEqual(catalog.candidates(lambda:None,appid='427520',advanced=True),expected)
        self.manifest(2)
        self.assertEqual(scan(),[])
        self.manifest()
        self.assertEqual(scan(),expected)
        with patch.object(steam_local,'idle',return_value=False):
            with self.assertRaises(ValueError):scan()
        other=self.home/'other'
        (other/'common'/'Demo').mkdir(parents=True)
        self.manifest(base=other)
        with patch.object(steam_local,'libraries',return_value=[self.base,other]):
            self.assertEqual(scan(),[])
        self.save.rename(self.home/'old')
        self.assertEqual(scan(),[])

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
            next(w for w in tree(root.grab_current() or root) if isinstance(w,ttk.Button) and w.cget('text')==text).invoke()
        def add(known):
            def edit():
                win=root.grab_current()
                try:
                    self.assertTrue(any(isinstance(w,ttk.Label) and 'historial local automáticamente' in w.cget('text') for w in tree(win)))
                    if known:
                        box=next(w for w in tree(win) if isinstance(w,tk.Listbox))
                        self.assertFalse(scan.called)
                        root.after(40,lambda:click('Cancelar'))
                        click('Buscar partidas conocidas')
                        self.assertIs(root.grab_current(),win)
                        root.after(40,lambda:click('Avanzado · Buscar por AppID'))
                        click('Buscar partidas conocidas')
                        self.assertEqual(box.size(),0)
                        started=time.monotonic()
                        root.after(100,lambda:ticks.append(time.monotonic()-started))
                        root.after(500,lambda:click('Factorio · Steam 427520'))
                        click('Buscar partidas conocidas')
                        self.assertLess(ticks[0],.25)
                        self.assertIn(str(self.save),box.get(0))
                        self.assertFalse(db.load_games())
                        self.assertFalse((self.home/'.partidas-cache').exists())
                        self.manifest(2)
                        click('Guardar configuración')
                        error.assert_called_once()
                        error.reset_mock()
                        self.assertFalse(db.load_games())
                        self.assertFalse((self.home/'.partidas-cache').exists())
                        self.manifest()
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
        self.manifest()
        errors=[]
        ticks=[]
        real=catalog.candidates
        def delayed(*args,**kwargs):
            time.sleep(.25)
            return real(*args,**kwargs)
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch.object(Partidas,'monitor_supported',return_value=False),
              patch('nube.credentials_path',return_value=self.home/'missing.json'),
              patch.object(catalog,'candidates',side_effect=delayed) as scan,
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
            with patch('tkinter.messagebox.askokcancel',side_effect=[False,True]) as confirm:
                click('Respaldar ahora')
                self.assertFalse(list(self.home.rglob('*.zip')))
                click('Respaldar ahora')
                self.assertIn('Cerrá el juego',confirm.call_args.args[1])
            self.assertFalse({'mirror','external','account'} & db.load_games()['Manual'].keys())
            self.assertEqual(len(list(Path(db.load_games()['Manual']['cloud']).glob('PG-*.zip'))),1)
            connect.assert_not_called()
            network.assert_not_called()
            error.assert_not_called()
