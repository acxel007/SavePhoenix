from pathlib import Path
import os
import tempfile
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import unittest
from unittest.mock import patch

import Partidas
import drive_folders as folders
import steam_local as steam
from perfil_db import ProfileDB
from test_drive_folders import Drive, Reply


class SteamAlerts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.base = self.home/'steamapps'
        (self.base/'common'/'Demo').mkdir(parents=True)
        for ctx in (patch.dict(os.environ, LOCALAPPDATA=tmp.name, HOME=tmp.name),
                    patch.object(Path, 'home', return_value=self.home),
                    patch.object(steam, '_steam', return_value=self.home)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.drive = Drive()
        self.conn = self.drive, dict(permissionId='A')
        self.drive.folder('rootA','Demo')
        for n in 'abc':
            key = n*64
            folder = folders.ensure_game_folder(self.conn,'rootA',key,'Same')
            self.drive.archive(n,'PG-20261218-061500-012345abcd.zip',b'demo',key,folder['id'])
        self.drive.patch = self.update
        self.items = self.discover()
        self.db = ProfileDB()
        self.db.remember_account('A')
        self.db.save_root('A','rootA','Demo')
        self.db.library_seen('A',mark=True)

    def discover(self):
        return folders.discover(self.conn,'A','rootA')

    def update(self,url,params,timeout,json):
        props = json['appProperties']
        self.assertEqual(list(props),['sp_steam'])
        entry = self.drive.entries[url.split('/')[-1]]
        entry['appProperties'].update(props)
        return Reply(entry)

    def manifest(self,number,flags=4,extra='',base=None):
        path = (base or self.base)/f'appmanifest_{number}.acf'
        path.write_text(f'"AppState"\n{{\n"appid" "{number}"\n"name" "Same"\n'
                        f'"StateFlags" "{flags}"\n"installdir" "Demo"\n"buildid" "12"\n{extra}\n}}')
        return path

    def test_complete_only_and_additional_library(self):
        for flags in (0,2,6,1024):
            self.manifest(42,flags)
            self.assertFalse(steam.complete(self.base,'42'))
        self.manifest(42,extra='"BytesToDownload" "300" "BytesDownloaded" "200"')
        self.assertFalse(steam.complete(self.base,'42'))
        self.manifest(42,extra='"BytesToStage" "200" "BytesStaged" "0"')
        self.assertFalse(steam.complete(self.base,'42'))
        self.manifest(41).replace(self.base/'appmanifest_42.acf')
        self.assertFalse(steam.complete(self.base,'42'))
        other = self.home/'second'
        (other/'steamapps/common/Demo').mkdir(parents=True)
        (self.base/'libraryfolders.vdf').write_text('"libraryfolders"\n{\n"1"\n{\n"path" "'+str(other)+'"\n}\n}')
        self.manifest(42,base=other/'steamapps')
        item = dict(self.items[0],steam_id='42')
        self.assertEqual(list(steam.installed([item],lambda:None)),[item])
        self.manifest(42)
        self.assertFalse(list(steam.installed([item],lambda:None)))

    def test_legacy_duplicate_and_scope(self):
        self.manifest(42)
        self.assertFalse(steam.unique(self.items))
        self.assertEqual(folders.discover(self.conn,'A','rootA',steam_only=True),[])
        first,second,_ = self.items
        folders.set_steam_id(self.conn,first,'42',lambda:None)
        with self.assertRaises(ValueError):
            folders.set_steam_id(self.conn,second,'42',lambda:None)
        item = self.discover()[0]
        self.assertEqual(item['game_id'],first['game_id'])
        self.db.steam_setting('A','rootA',item,enabled=True)
        self.assertTrue(ProfileDB().steam_setting('A','rootA',item))
        self.assertFalse(ProfileDB(device='other').steam_setting('A','rootA',item))
        self.assertFalse(self.db.steam_setting('B','rootA',item))
        self.assertFalse(self.db.steam_setting('A','other',item))
        self.drive.entries[second['drive_folder']]['appProperties']['sp_steam']='42'
        self.assertFalse(steam.unique(self.discover()))
        folders.set_steam_id(self.conn,item,None,lambda:None)
        self.assertNotIn('steam_id',self.discover()[0])

    def test_tk_opt_in_existing_new_offline_and_busy(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        timers=[]
        clock=0
        schedule=root.after
        def after(ms,callback,*args):
            if getattr(callback,'__name__','')=='watch_tick':timers.append(callback)
            else:return schedule(ms,callback,*args)
        def tree(parent):
            for w in parent.winfo_children():
                yield w
                yield from tree(w)
        def button(title):
            return next((w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==title),None)
        def wait(predicate):
            end=time.perf_counter()+4
            while time.perf_counter()<end:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('timeout')
        def tick():
            nonlocal clock
            clock+=65
            timers.pop()()
            done=[]
            schedule(250,lambda:done.append(True))
            wait(lambda:done)
        def close():
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
        folders.set_steam_id(self.conn,self.items[1],'43',lambda:None)
        folders.set_steam_id(self.conn,self.items[2],'44',lambda:None)
        self.manifest(42)
        self.manifest(43,flags=2)
        self.manifest(44,flags=2)
        self.drive.calls.clear()
        with (patch('idiomas.current','es'),patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(root,'after',side_effect=after),
              patch('time.monotonic',side_effect=lambda:clock),
              patch.object(Partidas,'monitor_supported',return_value=True),
              patch.object(steam,'idle',return_value=True) as idle,
              patch.object(simpledialog,'askstring',return_value='42'),
              patch.object(messagebox,'askyesno',return_value=True),
              patch.object(messagebox,'askyesnocancel',side_effect=[False,None,True]) as alert,
              patch.object(messagebox,'showerror') as error,
              patch.object(Partidas,'restore') as restore,patch('nube.sync') as sync):
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            wait(lambda:button('Biblioteca de Drive') and self.db.last_account()=='A')
            done=[]
            schedule(1200,lambda:done.append(True))
            wait(lambda:done)
            tick()
            idle.assert_not_called()
            def configure(title):
                sizes=[]
                def choose():
                    pane=root.grab_current()
                    try:
                        sizes.append((pane.winfo_reqwidth(),pane.winfo_reqheight()))
                        button(title).invoke()
                    finally:pane.destroy()
                root.after(100,choose)
                button('Configuración').invoke()
                self.assertLessEqual(sizes[0][1],root.winfo_screenheight()-50)
            button('Biblioteca de Drive').invoke()
            wait(lambda:button('Restaurar seleccionados'))
            self.assertIsNone(button('Activar avisos de Steam'))
            self.assertIsNone(button('Steam opcional · AppID'))
            close()
            configure('Steam · AppID')
            wait(lambda:button('Same · aaaaaaaaaaaa · AppID'))
            button('Same · aaaaaaaaaaaa · AppID').invoke()
            wait(lambda:button('Same · aaaaaaaaaaaa · 42'))
            close()
            configure('Activar avisos de Steam')
            self.assertTrue(self.db.steam_setting('A','rootA'))
            self.assertFalse(self.db.steam_setting('A','rootB'))
            button('Biblioteca de Drive').invoke()
            wait(lambda:button('Restaurar seleccionados'))
            self.assertFalse(any(isinstance(w,ttk.Button) and 'Steam' in w['text'] for w in tree(root.grab_current())))
            close()
            idle.return_value=False
            tick()
            alert.assert_not_called()
            idle.return_value=True
            with patch.object(self.drive,'get',side_effect=ConnectionError):
                tick()
                alert.assert_not_called()
            tick()
            self.assertEqual(alert.call_count,1)
            self.assertIn('Steam 42',alert.call_args.args[1])
            tick()
            self.assertEqual(alert.call_count,1)
            self.manifest(43)
            tick()
            self.assertEqual(alert.call_count,2)
            tick()
            self.assertEqual(alert.call_count,2)
            self.assertFalse(self.db.steam_setting('A','rootA',self.discover()[1]))
            self.manifest(44)
            tick()
            wait(lambda:button('Restaurar seleccionados'))
            self.assertIsNone(button('Steam opcional · 44'))
            self.assertEqual(alert.call_count,3)
            close()
            configure('Desactivar avisos de Steam')
            self.assertFalse(self.db.steam_setting('A','rootA'))
            self.assertTrue(all(c[0]=='get' and 'alt' not in c[2] for c in self.drive.calls))
            self.assertFalse(list(self.home.rglob('*.zip')))
            restore.assert_not_called()
            sync.assert_not_called()
            error.assert_not_called()
