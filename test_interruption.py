import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from build_windows import boot_savephoenix as boot
import diagnostico
import idiomas
import Partidas
import report_ui
from version_savephoenix import VERSION
from test_main_window import descendants


class Interruption(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.directory = self.home/'SavePhoenix'
        self.path = self.directory/'run-v1.state'
        for ctx in (patch.dict(os.environ, HOME=tmp.name, USERPROFILE=tmp.name, LOCALAPPDATA=tmp.name),
                    patch.object(Path, 'home', return_value=self.home)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def child(self, code):
        subprocess.run([sys.executable, '-c', 'import Partidas,os;'+code],
                       cwd=Path(__file__).parent, timeout=12, check=True)

    def test_abrupt_and_deferred(self):
        self.child('Partidas._window=lambda *args:os._exit(0);Partidas.main()')
        def check(cfg, marker):
            self.assertTrue(marker.pending)
        with patch('Partidas._window',side_effect=check):
            Partidas.main()
            Partidas.main()
        with patch('Partidas._window',side_effect=lambda cfg,m:self.assertTrue(m.discard())):
            Partidas.main()
        with patch('Partidas._window',side_effect=lambda cfg,m:self.assertFalse(m.pending)):
            Partidas.main()
            Partidas.main()
        self.assertEqual(self.path.read_bytes(),diagnostico.RunMarker.prefix+b'0')

    def test_secondary(self):
        def window(cfg,marker):
            self.assertFalse(marker.pending)
            self.child('import tkinter.messagebox as msg;msg.showwarning=lambda *args:None;'
                       'Partidas._window=lambda *args:os._exit(2);Partidas.main()')
            self.assertEqual(self.path.read_bytes(),diagnostico.RunMarker.prefix+b'1')
        with patch('Partidas._window',side_effect=window):
            Partidas.main()

    def test_boot_failure_and_self_test(self):
        self.directory.mkdir()
        old=self.directory/'startup-error.txt'
        old.write_text('legacy')
        code=('import runpy,sys,ctypes,types,Partidas;sys.modules["google_auth_oauthlib"]=None;'
              'ctypes.windll=getattr(ctypes,"windll",types.SimpleNamespace());'
              'ctypes.windll.user32=types.SimpleNamespace(MessageBoxW=lambda *a:0);'
              'Partidas._window=lambda *a:1/0;'
              'runpy.run_path("build_windows/boot_savephoenix.py",run_name="__main__")')
        for args in (['--self-test'],[]):
            result=subprocess.run([sys.executable,'-c',code,*args],cwd=Path(__file__).parent,timeout=15)
            self.assertEqual(result.returncode,1)
            self.assertEqual(self.path.exists(),not args)
        self.assertEqual(old.read_text(),'legacy')
        self.assertEqual((self.directory/'startup-error-v1.txt').read_text(),f'STARTUP_ERROR {VERSION}\n')
        marker=diagnostico.RunMarker(self.directory)
        self.assertTrue(marker.pending)
        marker.close(True)

    def test_invalid_permission_and_repeated_close(self):
        self.directory.mkdir()
        self.path.write_bytes(b'unrelated'*1000)
        before=self.path.read_bytes()
        with patch('Partidas._window',side_effect=lambda cfg,m:self.assertFalse(m.pending)):
            Partidas.main()
        self.assertEqual(self.path.read_bytes(),before)
        with patch.object(Path,'open',side_effect=PermissionError):
            marker=diagnostico.RunMarker(self.directory)
            self.assertFalse(marker.pending)
            marker.close(True)
            marker.close(True)
        self.path.unlink()
        other=self.home/'other'
        other.write_bytes(diagnostico.RunMarker.prefix+b'1')
        os.link(other,self.path)
        marker=diagnostico.RunMarker(self.directory)
        self.assertFalse(marker.pending)
        marker.close(True)
        self.assertEqual(other.read_bytes(),diagnostico.RunMarker.prefix+b'1')

    def check_redirect(self, base):
        with patch.dict(os.environ, LOCALAPPDATA=str(base)):
            boot.startup_error()
            marker=diagnostico.RunMarker(base/'SavePhoenix')
            self.assertFalse(marker.pending)
            self.assertIsNone(marker.stream)
            marker.close(True)

    def test_redirected_parent_and_final(self):
        target=self.home/'target'
        target.mkdir()
        try:
            self.directory.symlink_to(target,target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.check_redirect(self.home)
        self.check_redirect(self.directory)
        self.check_redirect(self.directory/'missing')
        self.assertEqual(list(target.iterdir()),[])

    def test_reparse_without_symlink_privileges(self):
        # Simulate the Windows reparse attribute on a normal directory.
        from types import SimpleNamespace
        import stat
        self.directory.mkdir()
        original=Path.lstat
        def lstat(path):
            if path==self.directory:
                return SimpleNamespace(st_mode=stat.S_IFDIR,
                                       st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path,'lstat',lstat):
            self.check_redirect(self.home)
            self.check_redirect(self.directory)
        self.assertEqual(list(self.directory.iterdir()),[])

    def test_linked_marker_and_existing_startup_file(self):
        self.directory.mkdir()
        other=self.home/'other'
        other.write_bytes(diagnostico.RunMarker.prefix+b'1')
        startup=self.directory/'startup-error-v1.txt'
        os.link(other,startup)
        boot.startup_error()
        self.assertEqual(other.read_bytes(),diagnostico.RunMarker.prefix+b'1')
        try:
            self.path.symlink_to(other)
        except OSError as exc:
            self.skipTest(str(exc))
        self.check_redirect(self.home)
        self.assertEqual(other.read_bytes(),diagnostico.RunMarker.prefix+b'1')

    def test_main_minimized_then_restored(self):
        try: root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        diagnostico.RunMarker(self.directory).close(False)
        seen=[]
        def restore():
            seen.append(root.grab_current() is None)
            root.deiconify()
        def finish():
            pane=root.grab_current()
            seen.append(isinstance(pane,tk.Toplevel))
            if pane:pane.destroy()
            root.destroy()
        with patch.object(tk,'Tk',return_value=root),patch.object(sys,'argv',['Partidas.py','--minimized']), \
             patch('nube.credentials_path',return_value=self.home/'absent'),patch('Partidas.monitor_supported',return_value=False):
            root.after(400,restore)
            root.after(1350,finish)
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
        self.assertEqual(seen,[True,True])
        self.assertEqual(self.path.read_bytes(),diagnostico.RunMarker.prefix+b'3')

    def test_tk(self):
        try: root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.update()
        mirror=self.home/'mirror'
        mirror.mkdir()
        blocked=mirror/'report.zip'
        for lang in ('es','en','pt','fr','de','zh-CN','ja'):
            with patch.object(idiomas,'current',lang),patch('webbrowser.open') as browser:
                diagnostico.RunMarker(self.directory).close(False)
                def show():
                    marker=diagnostico.RunMarker(self.directory)
                    self.assertTrue(marker.pending)
                    report_ui.interruption(root,VERSION,marker,profiles=[dict(save=str(self.home/'save'),mirror=str(mirror))])
                    root.update()
                    return marker
                def click(key):
                    btn=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                             and w['text']==idiomas.tr(key))
                    self.assertTrue(btn.winfo_ismapped())
                    self.assertLessEqual(btn.winfo_toplevel().winfo_reqheight(),500)
                    self.assertLessEqual(btn.winfo_toplevel().winfo_reqwidth(),960)
                    btn.invoke()
                    root.update()
                marker=show()
                click('Posponer')
                marker.close(True)
                marker=show()
                click('Revisar informe')
                label=idiomas.tr('Versión actual de SavePhoenix. La sesión anterior pudo usar otra versión.')
                self.assertTrue(any(isinstance(w,ttk.Label) and w['text']==label and w.winfo_ismapped()
                                    for w in descendants(root)))
                out=self.home/(lang+'.zip')
                with patch.object(filedialog,'asksaveasfilename',side_effect=['',str(blocked),str(out)]), \
                     patch.object(messagebox,'showinfo'), patch.object(messagebox,'showerror') as error:
                    click('Guardar ZIP local (solo texto)')
                    self.assertTrue(marker.pending)
                    click('Guardar ZIP local (solo texto)')
                    self.assertTrue(marker.pending)
                    error.assert_called_once()
                    self.assertFalse(blocked.exists())
                    self.assertFalse(out.exists())
                    click('Guardar ZIP local (solo texto)')
                self.assertFalse(marker.pending)
                with ZipFile(out) as z:
                    self.assertEqual(z.namelist(),['diagnostico.txt'])
                    self.assertEqual(z.read('diagnostico.txt').decode(),diagnostico.interruption_text(VERSION))
                marker.close(False)
                marker=show()
                click('Descartar aviso')
                self.assertFalse(marker.pending)
                marker.close(True)
                browser.assert_not_called()
