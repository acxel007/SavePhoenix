from contextlib import nullcontext
import gc
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox
import unittest
from unittest.mock import patch

import idiomas
import inicio_windows as start
import Partidas
from test_main_window import descendants


class Registry:
    HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ, REG_BINARY = range(5)

    def __init__(self):
        self.values = {}
        self.writes = []
        self.fail_read = False

    def OpenKey(self, hive, key, reserved, access):
        assert hive == self.HKEY_CURRENT_USER
        if key not in self.values:
            raise FileNotFoundError()
        return nullcontext(key)

    def CreateKeyEx(self, hive, key, reserved, access):
        assert key == start.RUN
        self.values.setdefault(key, None)
        return self.OpenKey(hive, key, reserved, access)

    def QueryValueEx(self, key, name):
        assert name == 'PartidasPG'
        if self.fail_read:
            self.fail_read = False
            raise PermissionError()
        if not self.values[key]:
            raise FileNotFoundError()
        return self.values[key]

    def SetValueEx(self, key, name, reserved, kind, value):
        assert key == start.RUN and name == 'PartidasPG'
        self.writes.append(value)
        self.values[key] = (value, kind)

    def DeleteValue(self, key, name):
        assert key == start.RUN and name == 'PartidasPG'
        self.writes.append(None)
        self.values[key] = None


class Startup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Área de prueba ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.launcher = self.home/'SavePhoenix.exe'
        self.launcher.touch()
        for path in (self.home/'runtime'/'pythonw.exe', self.home/'app'/'boot_savephoenix.py'):
            path.parent.mkdir()
            path.touch()
        self.reg = Registry()
        self.cmd = f'"{self.launcher}" --minimized'
        ctx = patch.dict(os.environ, SAVEPHOENIX_PORTABLE_HOME=tmp.name, HOME=tmp.name, LOCALAPPDATA=tmp.name)
        ctx.start()
        self.addCleanup(ctx.stop)

    def read(self):
        return start.inspect(self.reg)

    def test_roundtrip_and_stale_confirmation(self):
        off = self.read()
        self.assertEqual(off, start.State('off', self.cmd))
        start.apply(off, self.reg)
        self.assertEqual(self.read().status, 'registered')
        with self.assertRaises(OSError):
            start.apply(off, self.reg)
        start.apply(self.read(), self.reg)
        self.assertEqual(self.read(), off)
        self.assertEqual(self.reg.writes, [self.cmd, None])

    def test_missing_launcher_and_pythonw(self):
        boot = self.home/'app'/'boot_savephoenix.py'
        boot.unlink()
        self.assertEqual(self.read().status, 'unavailable')
        boot.touch()
        self.launcher.unlink()
        self.assertEqual(self.read().status, 'unavailable')
        del os.environ['SAVEPHOENIX_PORTABLE_HOME']
        with patch.object(sys, 'executable', str(self.home/'python.exe')):
            self.assertEqual(self.read().status, 'unavailable')
            (self.home/'pythonw.exe').touch()
            self.assertIn('Partidas.py', self.read().command)

    def test_repair_only_exact_missing_command(self):
        old = r'"C:\Old folder\SavePhoenix.exe" --minimized'
        for bad in ('other.exe',old+' extra',r'C:\Other.exe --minimized'):
            self.reg.values[start.RUN] = (bad, self.reg.REG_SZ)
            self.assertEqual(self.read().status, 'foreign')
        self.reg.values[start.RUN] = (old, self.reg.REG_SZ)
        with patch.object(Path, 'stat', return_value=None), patch.object(start,'command',return_value=self.cmd):
            self.assertEqual(self.read().status,'foreign')
        with patch.object(Path, 'stat', side_effect=FileNotFoundError), patch.object(start,'command',return_value=self.cmd):
            self.assertEqual(self.read().status, 'moved')
            start.apply(self.read(), self.reg)
        self.assertEqual(self.reg.writes,[self.cmd])

    def test_approval_never_written(self):
        for data, permission in [(bytes([3])+bytes(11),'blocked'),(b'?','unknown'),(bytes([2])+bytes(11),'allowed')]:
            approval = (data, self.reg.REG_BINARY)
            self.reg.values[start.APPROVED] = approval
            for status in ('off','registered'):
                state = self.read()
                self.assertEqual((state.status,state.permission),(status,permission))
                start.apply(state,self.reg)
                self.assertEqual(self.reg.values[start.APPROVED],approval)
            self.assertEqual(self.read().status,'off')
        self.assertEqual(self.reg.writes,[self.cmd,None]*3)

    def test_blocked_stale_and_foreign(self):
        approval = (bytes([3])+bytes(11), self.reg.REG_BINARY)
        self.reg.values[start.APPROVED] = approval
        for remove in (True,False):
            self.reg.values[start.RUN] = (r'C:\Old\SavePhoenix.exe --minimized',self.reg.REG_SZ)
            with patch.object(Path,'stat',side_effect=FileNotFoundError), patch.object(start,'command',return_value=self.cmd):
                self.assertEqual(self.read().status,'moved')
                start.apply(self.read(),self.reg,remove_stale=remove)
            self.assertEqual(self.read().status,'off' if remove else 'registered')
            self.assertEqual(self.reg.values[start.APPROVED],approval)
        self.reg.values[start.RUN] = ('other.exe',self.reg.REG_SZ)
        with self.assertRaises(OSError):
            start.apply(self.read(),self.reg)
        self.assertEqual(self.reg.writes,[None,self.cmd])

    def test_concurrent_approval_change(self):
        before = self.read()
        self.reg.values[start.APPROVED] = (b'?',self.reg.REG_BINARY)
        with self.assertRaises(OSError):
            start.apply(before,self.reg)
        self.assertFalse(self.reg.writes)

    def test_permissions_and_readback(self):
        with patch.object(self.reg,'OpenKey',side_effect=PermissionError):
            self.assertEqual(self.read().status,'error')
        with patch.object(self.reg,'CreateKeyEx',side_effect=PermissionError), self.assertRaises(PermissionError):
            start.apply(self.read(), self.reg)
        write = self.reg.SetValueEx
        def fail(*args):
            write(*args)
            self.reg.fail_read = True
        with patch.object(self.reg,'SetValueEx',side_effect=fail), self.assertRaises(OSError):
            start.apply(self.read(), self.reg)
        self.assertEqual(self.read().status,'off')
        def concurrent(*args):
            self.reg.values[start.RUN] = ('other.exe', self.reg.REG_SZ)
        with patch.object(self.reg,'SetValueEx',side_effect=concurrent), self.assertRaises(OSError):
            start.apply(self.read(), self.reg)
        self.assertEqual(self.read().status,'foreign')

    def test_empty_settings(self):
        self.reg.values[start.APPROVED] = (bytes([3])+bytes(11),self.reg.REG_BINARY)
        inspect, apply = start.inspect, start.apply
        def fake(reg=None):
            return inspect(self.reg)
        for lang in ('es','en','pt','de','fr','ja','zh-CN'):
            try: root = tk.Tk()
            except tk.TclError as exc: self.skipTest(str(exc))
            with (self.subTest(lang=lang), patch.object(Path,'home',return_value=self.home),
                  patch.object(idiomas,'current',lang),patch.object(idiomas,'settings',self.home/'lang'),
                  patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
                  patch('nube.credentials_path',return_value=self.home/'absent'),
                  patch('first_use.pending',return_value=(False,False)),patch.object(Partidas,'monitor_supported',return_value=False),
                  patch.object(start,'inspect',fake),patch.object(start,'apply',lambda state,**kw:apply(state,self.reg,**kw)),
                  patch.object(messagebox,'showinfo') as info,patch.object(messagebox,'showwarning') as warning,
                  patch.object(messagebox,'askyesno',side_effect=[False,1,True,True]) as ask):
                Partidas.main()
                root.update()
                def button(parent,key):
                    return next(w for w in descendants(parent) if isinstance(w,ttk.Button)
                                and w.cget('text').startswith(idiomas.tr(key)))
                errors = []
                def check():
                    pane = root.grab_current()
                    try:
                        b = button(pane,'Inicio con Windows')
                        pane.update_idletasks()
                        self.assertTrue(b.winfo_viewable())
                        self.assertIn(idiomas.tr('Activar…'),b.cget('text'))
                        self.assertFalse(self.reg.writes)
                        self.assertLessEqual(pane.winfo_rooty()+pane.winfo_height(),pane.winfo_screenheight())
                        for label in ('Desactivado','Desactivado','Registrado','Desactivado'):
                            b.invoke()
                            self.assertIn(idiomas.tr(label),b.cget('text'))
                            self.assertIn(idiomas.tr('Bloqueado por Windows'),b.cget('text'))
                            self.assertIn(idiomas.tr('Bloqueado por Windows'),ask.call_args.args[1])
                            self.assertEqual(ask.call_args.kwargs['default'],'no')
                            action='Desactivar…' if label=='Registrado' else 'Activar…'
                            self.assertIn(idiomas.tr(action),b.cget('text'))
                        warning.assert_called_once()
                        self.assertIn(idiomas.tr('Bloqueado por Windows'),warning.call_args.args[1])
                        # The entry changed outside the dialog. Never invert the displayed action.
                        self.reg.values[start.RUN]=(self.cmd,self.reg.REG_SZ)
                        b.invoke()
                        self.assertEqual(ask.call_count,4)
                        self.assertIn(idiomas.tr('Desactivar…'),b.cget('text'))
                        self.assertIn(idiomas.tr('El estado cambió. Revisalo y volvé a pulsar el botón.'),info.call_args.args[1])
                        self.reg.values[start.RUN]=None
                    except Exception as exc: errors.append(exc)
                    finally: pane.destroy()
                root.after(80,check)
                button(root,'Configuración').invoke()
                self.assertFalse(errors,errors)
                self.assertEqual(self.reg.writes,[self.cmd,None])
                self.reg.writes.clear()
            root.destroy()
            gc.collect()
