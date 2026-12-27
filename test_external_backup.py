"""Offline tests with temporary directories standing in for Windows volumes."""
import os
from pathlib import Path, PureWindowsPath
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import unittest
from unittest.mock import patch

import Partidas as app
import intercambio
from perfil_db import ProfileDB


class ExternalBackup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.save, self.cache, self.usb, self.other = [
            self.home/n for n in ('save', 'history', 'volume1', 'volume2')]
        for p in (self.save, self.cache, self.usb, self.other):
            p.mkdir()
        self.slot = self.save/'slot.sav'
        self.slot.write_bytes(b'one')
        self.game = dict(save=str(self.save), cloud=str(self.cache), game_key=app.digest(b'Demo'),
                         exe=str(self.home/'test.exe'), mode='auto', observe=True)
        Path(self.game['exe']).touch()
        self.binding = dict(volume=str(self.usb), parts=[], pending=[])
        for ctx in (patch.dict(os.environ, LOCALAPPDATA=str(self.home), HOME=str(self.home)),
                    patch.object(Path, 'home', return_value=self.home),
                    patch.object(os, 'listvolumes', create=True, return_value=[str(self.usb)])):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_mount_selection_and_reused_letter(self):
        drive = PureWindowsPath('E:/')
        with (patch.object(os, 'listmounts', create=True, return_value=[str(drive)]) as mounts,
              patch.object(Path, 'samefile', return_value=True)):
            binding = intercambio.bind_external(drive)
            self.assertEqual(binding, self.binding)
            os.listvolumes.return_value = [str(self.other)]
            with self.assertRaises(OSError):
                intercambio.external_folder(binding)
            mounts.return_value = ['F:/']
            os.listvolumes.return_value.append(str(self.usb))
            self.assertEqual(intercambio.external_folder(binding), self.usb)
            self.assertEqual(mounts.call_count, 1)
        binding['parts'] = ['missing']
        with self.assertRaises(OSError):
            intercambio.external_folder(binding)
        self.assertFalse((self.usb/'missing').exists())
        for forbidden in (self.save, self.cache):
            with self.assertRaises(ValueError):
                app.validate_external_folder(forbidden, [self.game])

    def test_queue_survives_restart_and_preserves_versions(self):
        self.game.update(external=self.binding)
        for value in (b'one', b'two', b'two'):
            self.slot.write_bytes(value)
            app.backup_on_close(self.game, lambda: None)
        db = ProfileDB()
        db.save_games({'Demo': self.game})
        db.close()
        versions = ProfileDB().load_games()['Demo']['external']['pending']
        self.assertEqual(len(versions), 2)
        for version in versions:
            for _ in range(2):
                app.portable_zip(self.game, self.cache/version, self.usb, lambda: None)
        self.assertEqual(len(list(self.usb.iterdir())), 2)

    def test_close_and_automatic_retry_from_tk(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        self.game.update(account='demo', key='a'*64)
        db = ProfileDB()
        db.save_games({'Demo': self.game})
        running, clock = False, 0
        timers = []
        schedule = root.after

        def after(delay, callback, *args):
            if callback.__name__ == 'watch_tick':
                timers.append(callback)
            else:
                return schedule(delay, callback, *args)

        def tick(now):
            nonlocal clock
            clock = now
            timers.pop()()

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def wait_idle():
            deadline = time.perf_counter()+4
            while buttons['Agregar'].instate(['disabled']) and time.perf_counter()<deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(buttons['Agregar'].instate(['disabled']))

        def pending():
            return db.load_games()['Demo']['external']['pending']

        with (patch('idiomas.current','es'), patch('nube.credentials_path',return_value=self.home/'absent'),
              patch.object(app,'monitor_supported',return_value=True),
              patch('vigilancia.snapshot',side_effect=lambda paths:{p:running for p in paths}),
              patch('time.monotonic',side_effect=lambda:clock),
              patch.object(tk,'Tk',return_value=root), patch.object(root,'mainloop'),
              patch.object(root,'after',side_effect=after),
              patch.object(filedialog,'askdirectory',return_value=str(self.usb)),
              patch.object(messagebox,'askyesno',return_value=True),
              patch.object(messagebox,'showerror') as error,
              patch.object(intercambio,'bind_external',return_value=self.binding),
              patch.object(intercambio,'exchange',return_value=None) as drive,
              patch.object(intercambio,'due',return_value=False) as due):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.update()
            buttons = {w.cget('text'):w for w in widgets(root) if isinstance(w,ttk.Button)}
            export = buttons['Exportar respaldo']
            buttons['Copia externa al cerrar'].invoke()
            self.assertEqual(pending(), [])
            for state in (True,None):
                # Sample a closed game, then change it between sample and click.
                running = False
                tick(0)
                self.assertFalse(buttons['Respaldar ahora'].instate(['disabled']))
                running = state
                buttons['Respaldar ahora'].invoke()
                error.assert_called_once()
                error.reset_mock()
                self.assertFalse(list(self.cache.iterdir()))
            running = True
            tick(0)
            self.assertFalse(list(self.cache.iterdir()))
            os.listvolumes.assert_not_called()
            running = False
            tick(1)
            os.listvolumes.return_value = []
            tick(10)
            wait_idle()
            self.assertEqual(len(pending()),1)
            self.assertTrue((self.cache/pending()[0]).is_file())
            os.listvolumes.return_value = [str(self.other)]
            tick(41)
            wait_idle()
            self.assertFalse(list(self.other.iterdir()))
            self.assertEqual(len(pending()),1)
            os.listvolumes.return_value = [str(self.usb)]
            with patch('shutil.disk_usage') as space:
                space.return_value.free = 0
                tick(72)
                wait_idle()
            self.assertEqual(len(pending()),1)
            self.assertFalse(list(self.usb.iterdir()))
            with patch('intercambio.os.fsync',side_effect=OSError):
                tick(103)
                wait_idle()
            self.assertEqual(len(pending()),1)
            self.assertFalse(list(self.usb.iterdir()))
            def reopen(fd):
                nonlocal running
                running = True

            with patch('intercambio.os.fsync',side_effect=reopen):
                tick(134)
                wait_idle()
            self.assertEqual(len(pending()),1)
            self.assertFalse(list(self.usb.iterdir()))
            running = False
            tick(165)
            due.return_value = True
            tick(166)
            export.invoke()
            buttons['Sincronizar y actualizar historial'].invoke()
            drive.assert_not_called()
            self.assertTrue(export.instate(['disabled']))
            wait_idle()
            self.assertEqual(pending(),[])
            self.assertEqual(len(list(self.usb.iterdir())),1)
            self.assertEqual(self.slot.read_bytes(),b'one')
            self.assertTrue(db.load_games()['Demo']['pending_upload'])
            tick(167)
            for t in threading.enumerate():
                if t.name == 'SavePhoenix-Sync':
                    t.join(2)
            drive.assert_called_once()
            error.assert_not_called()
