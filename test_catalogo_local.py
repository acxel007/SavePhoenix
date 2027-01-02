import ctypes
import stat
import gc
import time
import steam_local
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

import catalogo_local as catalog
import Partidas
from perfil_db import ProfileDB


class KnownFolders(unittest.TestCase):
    def test_shell_ownership(self):
        from uuid import UUID
        buffer = ctypes.create_unicode_buffer(r'C:\Users\Demo\Documents')
        def resolve(guid, flags, token, out):
            self.assertEqual(ctypes.string_at(guid,16), UUID(catalog._FOLDERS['Documents']).bytes_le)
            self.assertEqual((flags,token),(0x4000,None))
            ctypes.cast(out,ctypes.POINTER(ctypes.c_void_p))[0]=ctypes.addressof(buffer)
            return status
        with patch.object(ctypes,'windll',create=True) as api:
            api.shell32.SHGetKnownFolderPath.side_effect=resolve
            for status in (0,-1):
                api.ole32.CoTaskMemFree.reset_mock()
                if status:
                    with self.assertRaises(OSError):catalog._known_folder('Documents')
                else:
                    self.assertEqual(catalog._known_folder('Documents'),buffer.value)
                api.ole32.CoTaskMemFree.assert_called_once()
                self.assertEqual(api.ole32.CoTaskMemFree.call_args.args[0].value,ctypes.addressof(buffer))

    def test_current_local_profile_only(self):
        profile=r'C:\Users\Demo User'
        for kind,sub in [('LocalAppData',r'AppData\Local'),('Roaming',r'AppData\Roaming'),('Documents','Documents'),('Saved Games','Saved Games')]:
            self.assertTrue(catalog._trusted_profile(profile,profile+'\\'+sub,kind))
            for base in (r'C:\Users\Public',r'\\server\share\Users\Demo',r'D:\Custom\Demo',r'C:\Users\Demo\..'):
                self.assertFalse(catalog._trusted_profile(base,base+'\\'+sub,kind))
            for redirected in (profile+r'\OneDrive',r'D:\Users\Other',r'\\server\share'):
                self.assertFalse(catalog._trusted_profile(profile,redirected+'\\'+sub,kind))
        self.assertFalse(catalog._trusted_profile(r'D:\Users\Demo',r'D:\Users\Demo\AppData\Local','LocalAppData'))
        with (patch.object(catalog,'os',name='os') as system,
              patch.object(ctypes,'windll',create=True) as api,
              patch.object(catalog,'_known_folder') as known):
            system.name='nt'
            folder=profile+r'\Documents'
            for drive in (0,2,3,4):
                known.side_effect=[profile,folder]
                api.kernel32.GetDriveTypeW.return_value=drive
                self.assertEqual(catalog._root('Documents'),Path(folder) if drive==3 else None)
            known.side_effect=OSError()
            self.assertIsNone(catalog.locate('377160'))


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
                    patch.object(catalog, '_root', return_value=self.home),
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
        first, second = catalog.CATALOG[:2]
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
        with patch.object(catalog,'_root',return_value=None):
            self.assertIsNone(catalog.locate('427520'))
        for change in (dict(root='HOME'), dict(relative='../saves'), dict(relative='C:/saves')):
            with patch.object(catalog,'CATALOG',(dict(catalog.CATALOG[1],**change),)):
                self.assertIsNone(catalog.locate('427520'))

    def test_static_locations(self):
        expected={'1091500':'Saved Games/CD Projekt Red/Cyberpunk 2077',
                  '292030':'Documents/The Witcher 3/gamesaves',
                  '1145350':'Saved Games/Hades II',
                  '377160':'Documents/My Games/Fallout4/Saves',
                  '1086940':"LocalAppData/Larian Studios/Baldur's Gate 3/PlayerProfiles/Public/Savegames/Story",
                  '72850':'Documents/My Games/Skyrim/Saves',
                  '1145360':'Documents/Saved Games/Hades',
                  '237930':'Documents/Saved Games/Transistor'}
        catalog._root.side_effect=lambda kind:self.home/kind
        for key,relative in expected.items():
            self.assertIsNone(catalog.locate(key))
            folder=self.home/relative
            folder.mkdir(parents=True)
            with patch.object(Path,'open',side_effect=AssertionError),patch('os.scandir',side_effect=AssertionError):
                self.assertEqual(catalog.locate(key)[1],folder)
            self.assertEqual(catalog.candidates(lambda:None,appid=key),[])
            self.assertEqual(catalog.candidates(lambda:None,appid=key,advanced=True)[0][2],folder)
            (self.base/f'appmanifest_{key}.acf').write_text(
                f'"AppState" {{ "appid" "{key}" "StateFlags" "4" "installdir" "Demo" "buildid" "12" }}')
        self.assertEqual({k:p for k,_,p in catalog.candidates(lambda:None)},
                         {k:self.home/v for k,v in expected.items()})
        self.assertIsNone(catalog.locate('489830'))  # Skyrim Special Edition
        original=Path.lstat
        def reparse(path):
            if path in (self.home/'Documents',self.home/'LocalAppData'/'Larian Studios'):
                from types import SimpleNamespace
                return SimpleNamespace(st_mode=stat.S_IFDIR,st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path,'lstat',reparse):
            for key in ('377160','292030','1086940','72850','1145360','237930'):
                self.assertIsNone(catalog.locate(key))
            self.assertIsNotNone(catalog.locate('1145350'))

    def test_bg3_exception_is_exact(self):
        bg=next(row for row in catalog.CATALOG if row['appid']=='1086940')
        for change in (dict(appid='999'),dict(root='Documents'),dict(relative='A/B'),
                       dict(appid='999',relative='A/B'),dict(relative=bg['relative'].replace('Public','Other')),
                       dict(relative=bg['relative']+'/More'),dict(relative=bg['relative'].replace('Public','..')),
                       dict(appid='999',root='Documents',relative="Game's/Saves")):
            row=bg|change
            with patch.object(catalog,'CATALOG',(row,)):
                self.assertIsNone(catalog.locate(row['appid']))
        catalog._root.assert_not_called()

    def test_invalid_template_never_probes(self):
        for value in ('','My Games','A/*','X/Y/Z/Q','../a','A/ B','A/B ','A/B:','A//B','A/%USER%','A/B?'):
            with patch.object(catalog,'CATALOG',(dict(catalog.CATALOG[1],relative=value),)):
                self.assertIsNone(catalog.locate('427520'))
        catalog._root.assert_not_called()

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
        with patch.object(steam_local,'installed',side_effect=AssertionError):
            self.assertEqual(catalog.candidates(lambda:None,appid='Unknown',advanced=True),[])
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

    def test_ten_results_and_manual_picker(self):
        import arcade
        import idiomas
        from test_main_window import descendants
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        root.update()
        for row in catalog.CATALOG:
            (self.home/row['root']/row['relative']).mkdir(parents=True)
            key=row['appid']
            (self.base/f'appmanifest_{key}.acf').write_text(
                f'"AppState" {{ "appid" "{key}" "StateFlags" "4" "installdir" "Demo" "buildid" "12" }}')
        catalog._root.side_effect=lambda kind:self.home/kind
        extra=self.home/'other'
        extra.mkdir()
        errors=[]
        def widget(parent,kind):
            return next(w for w in descendants(parent) if isinstance(w,kind))
        def button(parent,key):
            return next(w for w in descendants(parent) if isinstance(w,ttk.Button) and w['text']==idiomas.tr(key))
        def visit(pane):
            try:
                if not pane.winfo_exists():return  # Synchronous revalidation already finished.
                pane.update()
                mode=steps.pop(0)
                if mode in ('by_title','installed','dismiss','close'):
                    self.assertFalse(any(isinstance(w,tk.Listbox) for w in descendants(pane)))
                    self.assertLessEqual(pane.winfo_reqheight(),pane.winfo_screenheight()-65)
                    self.assertLessEqual(pane.winfo_reqwidth(),pane.winfo_screenwidth()-32)
                    for key in ('Elegir por nombre sin Steam','Buscar juegos instalados en Steam (opcional)',
                                'Explorar carpetas locales y Steam (avanzado)','Cancelar'):
                        b=button(pane,key)
                        self.assertTrue(b.winfo_ismapped())
                        self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth())
                    if mode=='close':pane.destroy()
                    else:button(pane,{'by_title':'Elegir por nombre sin Steam','dismiss':'Cancelar',
                                      'installed':'Buscar juegos instalados en Steam (opcional)'}[mode]).invoke()
                    return
                if mode=='none':
                    self.assertFalse(any(isinstance(w,tk.Listbox) for w in descendants(pane)))
                    button(pane,'Cancelar').invoke()
                    return
                names=widget(pane,tk.Listbox)
                detail=widget(pane,tk.Text)
                if mode=='folder':
                    self.assertEqual(names.get(0,'end'),('Hades II',))
                    self.assertIn(str(hades),detail.get('1.0','end'))
                    button(pane,'Revisar carpeta').invoke()
                    return
                self.assertEqual(names.size(),10)
                self.assertTrue(names.cget("yscrollcommand"))
                self.assertFalse(names.curselection())
                action=button(pane,'Buscar carpeta' if mode=='manual' else 'Revisar carpeta')
                self.assertTrue(action.instate(['disabled']))
                action.invoke()
                for index in range(10):
                    names.see(index)
                    names.selection_clear(0,'end')
                    names.selection_set(index)
                    names.event_generate('<<ListboxSelect>>')
                    pane.update()
                    entry=next(r for r in catalog.CATALOG if r['title']==names.get(index))
                    self.assertIsNotNone(names.bbox(index))
                    self.assertEqual(any(isinstance(w,ttk.Label) and idiomas.tr('+ Archivos') in w['text']
                                         for w in descendants(pane)),entry['appid'] in ('1145350','1145360','237930'))
                    contents=detail.get('1.0','end')
                    self.assertIn(entry['source'],contents)
                    if mode!='manual':
                        self.assertIn(str(self.home/entry['root']/entry['relative']),contents)
                    self.assertLessEqual(pane.winfo_reqheight(),pane.winfo_screenheight()-65)
                    self.assertLessEqual(pane.winfo_reqwidth(),pane.winfo_screenwidth()-32)
                    for b in (action,button(pane,'Cancelar')):
                        self.assertTrue(b.winfo_ismapped())
                        self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth())
                names.selection_clear(0,'end')
                names.selection_set(names.get(0,'end').index('Hades II'))
                names.event_generate('<<ListboxSelect>>')
                pane.update()
                self.assertTrue(any(isinstance(w,ttk.Label) and idiomas.tr('+ Archivos') in w['text']
                                    for w in descendants(pane)))
                if mode=='cancel':
                    for _ in range(2):
                        names.event_generate('<Button-1>',x=10,y=5)
                        names.event_generate('<ButtonRelease-1>',x=10,y=5)
                    pane.update()
                    confirm.assert_not_called()
                    button(pane,'Cancelar').invoke()
                elif mode=='manual':
                    action.invoke()
                else:
                    button(pane,'Elegir por nombre sin Steam').invoke()
            except Exception as exc:
                errors.append(exc)
                if pane.winfo_exists():pane.destroy()

        hades=self.home/'Saved Games'/'Hades II'
        def edit(win):
            win.update()
            title=next(w for w in descendants(win) if type(w) is ttk.Entry)
            title.insert(0,'Demo')
            button(win,'+ Carpeta').invoke()
            locations=widget(win,tk.Listbox)
            for actions in (['dismiss'],['close'],['installed','cancel'],['by_title','manual','none'],
                            ['installed','steam','manual','folder']):
                steps.extend(actions)
                if actions[0]=='installed':
                    button(win,'Buscar partidas conocidas').invoke()
                else:
                    with (patch.object(steam_local,'installed',side_effect=AssertionError) as scan,
                          patch.object(steam_local,'idle',side_effect=AssertionError) as idle,
                          patch.object(arcade,'suggestions',side_effect=AssertionError) as legacy):
                        hades.rmdir()
                        button(win,'Buscar partidas conocidas').invoke()
                        hades.mkdir()
                        scan.assert_not_called()
                        idle.assert_not_called()
                        legacy.assert_not_called()
                    self.assertEqual(locations.size(),1)
                    confirm.assert_not_called()
                if errors:raise errors[0]
                self.assertFalse(steps)
                self.assertEqual(title.get(),'Demo')
                self.assertIn(str(extra),locations.get(0))
            self.assertEqual(locations.size(),2)
            self.assertEqual(confirm.call_args.kwargs['default'],'no')
            accept.assert_not_called()
            with (patch.object(steam_local,'installed',side_effect=AssertionError) as scan,
                  patch.object(steam_local,'libraries',side_effect=AssertionError) as libraries):
                # Repeat directly by title, including successful revalidation without Steam.
                locations.selection_set(1)
                button(win,'Quitar selección').invoke()
                self.assertEqual(locations.size(),1)
                steps.extend(['by_title','manual','folder'])
                button(win,'Buscar partidas conocidas').invoke()
                if errors:raise errors[0]
                self.assertFalse(steps)
                self.assertEqual(locations.size(),2)
                self.assertEqual(title.get(),'Demo')
                hades.rmdir()
                button(win,'Guardar configuración').invoke()
                error.assert_called_once()
                accept.assert_not_called()
                hades.mkdir()
                button(win,'Guardar configuración').invoke()
                accept.assert_called_once()
                scan.assert_not_called()
                libraries.assert_not_called()
                self.assertEqual(accept.call_args.args[1]['locations'][1]['path'],str(hades))
        def background(task,done):
            done(task())
        for lang in ('es','en','pt','fr','de','zh-CN','ja'):
            steps=[]
            errors.clear()
            with (self.subTest(lang=lang),patch.object(idiomas,'current',lang),
                  patch.object(root,'wait_window',side_effect=edit),
                  patch.object(tk.Toplevel,'wait_window',side_effect=visit),
                  patch('tkinter.filedialog.askdirectory',return_value=str(extra)),
                  patch('tkinter.messagebox.askyesno',return_value=True) as confirm,
                  patch('tkinter.messagebox.showerror') as error,
                  patch('socket.socket.connect',side_effect=AssertionError)):
                accept=Mock()
                arcade.editor(root,'',{},None,accept,background,lambda:None)

    def test_tk_offline_add_english(self):
        with patch('idiomas.current','en'):
            self.offline_add()

    def test_tk_offline_add(self):
        self.offline_add()

    def test_first_add_detection(self):
        self.offline_add(first=True)

    def test_first_add_manual(self):
        self.offline_add(first=True,manual_only=True)

    def offline_add(self,first=False,manual_only=False):
        from idiomas import tr
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        cyber=self.home/'Saved Games'/'CD Projekt Red'/'Cyberpunk 2077'
        cyber.mkdir(parents=True)
        catalog._root.side_effect=lambda kind:self.home if kind=='Roaming' else self.home/kind
        manual=self.home/'manual'
        manual.mkdir()
        (manual/'progress').write_bytes(b'level 1')
        def tree(parent):
            for w in parent.winfo_children():
                yield w
                yield from tree(w)
        def click(text):
            next(w for w in tree(root.grab_current() or root) if isinstance(w,ttk.Button) and w.cget('text')==tr(text)).invoke()
        def choose(title,action,attempt=0):
            pane=root.grab_current()
            try:
                if attempt<100 and (not pane or not any(isinstance(w,ttk.Button)
                        and w['text']==tr(action) and w.winfo_ismapped() for w in tree(pane))):
                    root.after(20,lambda:choose(title,action,attempt+1))
                    return
                names=next(w for w in tree(pane) if isinstance(w,tk.Listbox))
                names.selection_set(names.get(0,'end').index(title))
                names.event_generate('<<ListboxSelect>>')
                pane.update()
                if title=='Cyberpunk 2077' and action=='Revisar carpeta':
                    self.assertIn(str(cyber),next(w for w in tree(pane) if isinstance(w,tk.Text)).get('1.0','end'))
                click(action)
            except Exception as exc:
                errors.append(exc)
                pane.destroy()
        def add(known):
            def edit():
                win=root.grab_current()
                try:
                    self.assertTrue(any(isinstance(w,ttk.Label) and tr('SavePhoenix crea el historial local automáticamente. No hace falta indicar una ruta.') in w.cget('text') for w in tree(win)))
                    if known:
                        if first:
                            win.update_idletasks()
                            invite=next(w for w in tree(win) if isinstance(w,ttk.Label) and 'detectá juegos compatibles' in w.cget('text'))
                            self.assertTrue(invite.winfo_viewable())
                            self.assertLess(invite.winfo_rooty(),next(w for w in tree(win) if type(w) is ttk.Entry).winfo_rooty())
                        box=next(w for w in tree(win) if isinstance(w,tk.Listbox))
                        self.assertFalse(scan.called)
                        root.after(40,lambda:click('Cancelar'))
                        click('Buscar partidas conocidas')
                        self.assertIs(root.grab_current(),win)
                        scan.assert_not_called()
                        with (patch.object(steam_local,'installed',side_effect=AssertionError) as installed,
                              patch.object(steam_local,'libraries',side_effect=AssertionError) as libraries,
                              patch.object(steam_local,'idle',side_effect=AssertionError) as idle):
                            root.after(40,lambda:click('Elegir por nombre sin Steam'))
                            root.after(120,lambda:choose('Cyberpunk 2077','Buscar carpeta'))
                            root.after(260,lambda:choose('Cyberpunk 2077','Revisar carpeta'))
                            click('Buscar partidas conocidas')
                            installed.assert_not_called()
                            libraries.assert_not_called()
                            idle.assert_not_called()
                        self.assertEqual(consent.call_args.kwargs['default'],'no')
                        self.assertEqual(box.size(),0)
                        scan.assert_called_once()
                        self.assertTrue(scan.call_args.kwargs['advanced'])
                        self.assertEqual(scan.call_args.kwargs['appid'],'1091500')
                        started=time.monotonic()
                        root.after(100,lambda:ticks.append(time.monotonic()-started))
                        root.after(40,lambda:click('Buscar juegos instalados en Steam (opcional)'))
                        root.after(500,lambda:choose('Factorio','Revisar carpeta'))
                        click('Buscar partidas conocidas')
                        self.assertLess(ticks[0],.25)
                        self.assertIn(str(self.save),consent.call_args.args[1])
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
            root.after(120,edit)
            click('Agregar juego' if first else 'Agregar')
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
              patch('tkinter.messagebox.askyesno',side_effect=[False,True]) as consent,
              patch('tkinter.messagebox.showerror') as error):
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            root.update()
            if first:
                button=next(w for w in tree(root) if isinstance(w,ttk.Button) and w['text']==tr('Agregar juego'))
                panel=button.master
                self.assertTrue(button.winfo_viewable())
                self.assertIn(tr('Buscar partidas conocidas'),panel.itemcget('invite','text'))
                x,y,r,b=panel.bbox('invite')
                self.assertGreaterEqual(y,button.winfo_y()+button.winfo_height())
                self.assertLessEqual(b,panel.winfo_height())
                scan.assert_not_called()
                consent.assert_not_called()
            add(not manual_only)
            if first:
                root.update_idletasks()
                self.assertFalse(panel.winfo_viewable())
                note=next(w for w in tree(root) if isinstance(w,ttk.Label) and '¿Tenés copias anteriores?' in w.cget('text'))
                self.assertIn('copia previa y tu confirmación',note['text'])
                self.assertTrue(note.winfo_viewable())
                self.assertGreaterEqual(note.winfo_height(),note.winfo_reqheight())
                if manual_only:
                    scan.assert_not_called()
                    consent.assert_not_called()
                    self.assertEqual(db.load_games()['Manual']['save'],str(manual))
                else:
                    self.assertEqual(db.load_games()['Factorio']['save'],str(self.save))
                self.assertEqual(self.slot.read_bytes(),b'example')
                self.assertFalse(list(self.home.rglob('*.zip')))
                connect.assert_not_called()
                network.assert_not_called()
                error.assert_not_called()
                return
            with patch.object(steam_local,'installed',side_effect=AssertionError) as steam:
                add(False)
                steam.assert_not_called()
            self.assertEqual(db.load_games()['Factorio']['save'],str(self.save))
            self.assertEqual(db.load_games()['Manual']['save'],str(manual))
            self.assertEqual(self.slot.read_bytes(),b'example')
            self.assertFalse(list(self.home.rglob('*.zip')))
            with patch('tkinter.messagebox.askokcancel',side_effect=[False,True]) as confirm:
                click('Respaldar ahora')
                self.assertFalse(list(self.home.rglob('*.zip')))
                click('Respaldar ahora')
                self.assertIn(tr('Sin ejecutable no se puede comprobar el cierre. Cerrá el juego antes de continuar.'),confirm.call_args.args[1])
            self.assertFalse({'mirror','external','account'} & db.load_games()['Manual'].keys())
            self.assertEqual(len(list(Path(db.load_games()['Manual']['cloud']).glob('PG-*.zip'))),1)
            connect.assert_not_called()
            network.assert_not_called()
            error.assert_not_called()
