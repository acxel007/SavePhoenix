import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import idiomas
import Partidas
from perfil_db import ProfileDB
import vigilancia


class ExternalLaunchUI(unittest.TestCase):
    def test_external_close_saves_once_and_keeps_pending_drive_when_offline(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)
            save=home/'save'
            copies=home/'history'
            save.mkdir()
            copies.mkdir()
            exe=home/'Juego real.exe'
            exe.touch()
            slot=save/'slot.sav'
            slot.write_bytes(b'old')
            g=dict(save=str(save),cloud=str(copies),auto=True,account='demo',key='a'*64)
            Partidas.backup(g)
            slot.write_bytes(b'new')
            cfg=home/'.partidas-pg.json'
            cfg.write_text(json.dumps({'Demo':g}))
            buttons={}
            def button(*args,**kw):
                widget=MagicMock()
                buttons[kw['text']]=kw['command']
                return widget
            window=MagicMock()
            window.grab_current.return_value=None
            language,pick,versions=MagicMock(),MagicMock(),MagicMock()
            pick.get.return_value='Demo'
            versions.curselection.return_value=(0,)
            now=[0]
            running=[False]
            def snapshot(paths):
                return {p:running[0] for p in paths}
            def after(delay,callback):
                if delay in (500,3500):callbacks.append(callback)
            callbacks=[]
            window.after.side_effect=after
            with patch.dict('os.environ',LOCALAPPDATA=str(home)), patch.object(idiomas,'current','es'), patch.object(Path,'home',return_value=home), \
                    patch.object(Partidas,'monitor_supported',return_value=True), \
                    patch.object(Partidas.time,'monotonic',side_effect=lambda:now[0]), \
                    patch.object(vigilancia,'snapshot',side_effect=snapshot), \
                    patch.multiple(tk,Tk=MagicMock(return_value=window),Listbox=MagicMock(return_value=versions), \
                                   BooleanVar=lambda value=False:MagicMock(get=lambda:True)), \
                    patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),Button=button,Checkbutton=button, \
                                   Combobox=MagicMock(side_effect=[language,pick])), \
                    patch.object(filedialog,'askopenfilename',return_value=str(exe)), \
                    patch.object(messagebox,'askyesno',return_value=True), \
                    patch.object(messagebox,'showerror') as error, \
                    patch('nube.credentials_path',return_value=home/'absent.json'), \
                    patch('nube.sync') as cloud:
                with patch('arcade.shell'):
                    with patch('first_use.pending', return_value=(False, False)):
                        Partidas.main()
                buttons['Elegir ejecutable del juego']()
                buttons['Respaldar al cerrar, incluso desde Steam u otro acceso']()
                prefs=ProfileDB(legacy_path=cfg).load_games()['Demo']
                self.assertTrue(prefs['observe'])
                self.assertEqual(prefs['exe'],str(exe.resolve()))
                # Exercise the reversible startup command without touching HKCU.
                registry=MagicMock()
                registry.QueryValueEx.side_effect=[FileNotFoundError(),('existing',1)]
                with patch.dict('sys.modules',winreg=registry), patch.dict('os.environ',SAVEPHOENIX_PORTABLE_HOME=str(home)):
                    (home/'SavePhoenix.exe').touch()
                    buttons['Alternar inicio con Windows']()
                    command=registry.SetValueEx.call_args.args[-1]
                    self.assertIn('SavePhoenix.exe',command)
                    self.assertTrue(command.endswith('--minimized'))
                    buttons['Alternar inicio con Windows']()
                    self.assertEqual('PartidasPG',registry.DeleteValue.call_args.args[-1])
                # Launch the application outside SavePhoenix.
                running[0]=True
                callbacks[-1]()
                buttons['Restaurar versión seleccionada']()
                error.assert_called_once()
                self.assertEqual(slot.read_bytes(),b'new')
                self.assertEqual(len(list(copies.glob('*.zip'))),1)
                # A live external game never gets an automatic restore.
                now[0]=2
                running[0]=False
                callbacks[-1]()
                self.assertEqual(len(list(copies.glob('*.zip'))),1)
                now[0]=12
                callbacks[-1]()
                self.assertEqual(len(list(copies.glob('*.zip'))),2)
                self.assertEqual(slot.read_bytes(),b'new')
                self.assertTrue(ProfileDB(legacy_path=cfg).load_games()['Demo']['pending_upload'])
                cloud.assert_not_called()
                now[0]=42
                callbacks[-1]()
                self.assertEqual(len(list(copies.glob('*.zip'))),2)


if __name__=='__main__':
    unittest.main()

