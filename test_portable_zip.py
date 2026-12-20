"""Manual, offline transfer of a single verified SavePhoenix snapshot."""
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import Partidas as app


class PortableZipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.save, self.cache, self.usb, self.other, self.history = [
            Path(tmp.name)/n for n in ('first', 'cache', 'usb', 'another-path', 'history')]
        for folder in (self.save, self.cache, self.usb, self.other, self.history):
            folder.mkdir()
        self.g = dict(save=str(self.save), cloud=str(self.cache), game_key=app.digest(b'game'),
                      account='private-account', device='alias@example.invalid', key='local-id')
        self.target = dict(save=str(self.other), cloud=str(self.history),
                           game_key=self.g['game_key'], mode='manual')
        self.slot = self.save/'slot.sav'
        for level in (b'one', b'two', b'three'):
            self.slot.write_bytes(level)
            app.backup(self.g)
            if level == b'two':
                self.selected = self.cache/self.g['id']

    def test_history_stays_responsive_and_unlocks_after_cancel_and_error(self):
        import threading
        import time
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
        import perfil_db

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        home = self.save.parent
        real_transfer = app.portable_zip

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def wait_idle():
            deadline = time.monotonic() + 4
            while export.instate(['disabled']) and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(export.instate(['disabled']))

        import metricas
        session=metricas.Session()
        session.consent(True)
        def count(outcome):
            rows=json.loads(session.preview() or '{"totals":[]}')['totals']
            return sum(r['count'] for r in rows if r['operation']=='import' and r['result']==outcome)

        with (patch('metricas.Session',return_value=session),
              patch.dict(os.environ, LOCALAPPDATA=str(home), HOME=str(home)),
              patch.object(Path, 'home', return_value=home),
              patch('idiomas.current', 'es'),
              patch('nube.credentials_path', return_value=home/'absent'),
              patch.object(app, 'monitor_supported', return_value=False),
              patch.object(tk, 'Tk', return_value=root),
              patch.object(root, 'mainloop'),
              patch.object(filedialog, 'askdirectory', return_value='') as folder,
              patch.object(messagebox, 'askyesno', return_value=True) as confirm,
              patch.object(messagebox, 'showerror') as error):
            db = perfil_db.ProfileDB()
            db.save_games({'Demo': dict(self.g, mode='manual'), 'Destino': self.target})
            db.close()
            app.main()
            root.update()
            buttons = {w.cget('text'): w for w in widgets(root) if isinstance(w, ttk.Button)}
            export = buttons['Exportar respaldo']
            versions = next(w for w in widgets(root) if isinstance(w, tk.Listbox))
            versions.selection_set(1)
            export.invoke()
            self.assertFalse(export.instate(['disabled']))
            folder.return_value = str(self.usb)
            with patch.object(app, 'portable_zip', side_effect=OSError):
                export.invoke()
                wait_idle()
            error.assert_called_once()

            def exercise(button):
                tick = threading.Event()
                responsive = []

                def slow(*args, **kwargs):
                    responsive.append(tick.wait(2))
                    return real_transfer(*args, **kwargs)

                with patch.object(app, 'portable_zip', side_effect=slow):
                    root.after(100, tick.set)
                    button.invoke()
                    for label in ('Restaurar versión seleccionada', 'Cambiar de cuenta de Google',
                                  'Importar respaldo PG (.zip)', 'Exportar respaldo'):
                        self.assertTrue(buttons[label].instate(['disabled']))
                    if button==import_zip:
                        self.assertEqual(count('ok'),0)
                        button.invoke()  # Disabled while reserved. No second operation.
                    wait_idle()
                    self.assertEqual(responsive, [True])

            import_zip=buttons['Importar respaldo PG (.zip)']
            exercise(export)
            picker = next(w for w in widgets(root) if isinstance(w, ttk.Combobox) and w.get() == 'Demo')
            picker.set('Destino')
            picker.event_generate('<<ComboboxSelected>>')
            root.update()
            with patch.object(filedialog,'askopenfilename',return_value='') as choose:
                import_zip.invoke()
                self.assertEqual(count('cancel'),1)
                choose.return_value=str(next(self.usb.iterdir()))
                confirm.return_value=False
                import_zip.invoke()
                self.assertEqual(count('cancel'),2)
                self.assertEqual(count('ok'),0)
                self.assertEqual(list(self.history.iterdir()),[])
                self.assertEqual(versions.size(),0)
                confirm.return_value=True
                with patch.object(app,'portable_zip',side_effect=OSError):
                    import_zip.invoke()
                    wait_idle()
                self.assertEqual(count('error'),1)
                self.assertEqual(list(self.history.iterdir()),[])
                exercise(import_zip)
            self.assertEqual(versions.size(),1)
            self.assertEqual([count(k) for k in ('cancel','error','ok')],[2,1,1])
            self.assertEqual(error.call_count,2)
            self.assertEqual(self.slot.read_bytes(), b'three')

    def export(self, guard=lambda:None):
        return app.portable_zip(self.g, self.selected, self.usb, guard)

    def test_one_independent_snapshot_and_manual_restore_without_drive(self):
        before = app.scan(self.save)
        with patch('nube.connect', side_effect=AssertionError):
            exported = self.export()
            self.assertEqual(self.export(), exported)
            self.assertEqual(list(self.usb.iterdir()), [exported])
            self.assertEqual(app.scan(self.save), before)
            self.assertEqual(len(list(self.cache.iterdir())), 3)
            self.assertIsNotNone(app.info(self.selected)['parent'])
            manifest = app.info(exported)
            self.assertEqual(set(manifest), {'parent','files','created','game_key','layout'})
            self.assertIsNone(manifest['parent'])
            for private in (self.g['account'], self.g['device'], self.g['key'], self.g['save']):
                self.assertNotIn(private, str(manifest))
            (self.other/'slot.sav').write_bytes(b'local')
            imported = app.portable_zip(self.target, exported, self.history, lambda:None, importing=True)
            self.assertEqual((self.other/'slot.sav').read_bytes(), b'local')
            self.assertEqual(app.graph(self.target)[0], [imported.name])
            old = app.restore(self.target, imported, manual=True)
            self.assertEqual((old/'slot.sav').read_bytes(), b'local')
            self.assertEqual((self.other/'slot.sav').read_bytes(), b'two')

    def test_wrong_game_and_nonempty_or_connected_history(self):
        exported = self.export()
        for changes in (dict(game_key='a'*64),dict(account='A'),dict(auto=True),dict(observe=True)):
            with self.assertRaises(ValueError):
                app.portable_zip(self.target | changes, exported, self.history, lambda:None, importing=True)
        self.assertEqual(list(self.history.iterdir()), [])
        (self.history/'existing').touch()
        with self.assertRaises(ValueError):
            app.portable_zip(self.target, exported, self.history, lambda:None, importing=True)

    def test_incompatible_locations_and_damaged_import_leave_empty_history(self):
        exported=self.export()
        other=dict(self.target, locations=[dict(kind='file',path=str(self.other/'slot.sav'),label='main')],
                   save=str(self.other/'slot.sav'))
        with self.assertRaises(ValueError):
            app.portable_zip(other,exported,self.history,lambda:None,importing=True)
        exported.write_bytes(exported.read_bytes()[:32])
        with self.assertRaises(zipfile.BadZipFile):
            app.portable_zip(self.target,exported,self.history,lambda:None,importing=True)
        self.assertEqual(list(self.history.iterdir()),[])
        self.assertEqual(list(self.other.iterdir()),[])

    def test_no_overwrite_and_no_writes_inside_saves(self):
        with self.assertRaises(ValueError):
            app.portable_zip(self.g,self.selected,self.save,lambda:None)
        dest = self.export()
        dest.write_bytes(b'keep')
        with self.assertRaises(ValueError): self.export()
        self.assertEqual(dest.read_bytes(),b'keep')

    def test_bad_hash_or_sensitive_filename_cannot_be_exported(self):
        manifest = app.info(self.selected)
        with zipfile.ZipFile(self.selected,'w') as z:
            z.writestr('index.json',json.dumps(manifest))
            z.writestr('data/slot.sav',b'bad')
        with self.assertRaises(ValueError): self.export()
        (self.save/'credentials.json').write_bytes(b'not a credential')
        app.backup(self.g)
        self.selected = self.cache/self.g['id']
        with self.assertRaises(ValueError): self.export()
        self.assertEqual(list(self.usb.iterdir()), [])

    def test_interrupted_truncated_and_full_destination(self):
        with patch('shutil.disk_usage') as space:
            space.return_value.free=0
            with self.assertRaises(ValueError): self.export()
        with patch('intercambio.os.fsync',side_effect=lambda fd:os.ftruncate(fd, 8)):
            with self.assertRaises(ValueError): self.export()
        def guard():
            if list(self.usb.glob('*.partial')):
                raise ValueError('game running')
        with self.assertRaises(ValueError): self.export(guard)
        self.assertEqual(list(self.usb.iterdir()), [])
        def running():
            raise ValueError('game running')
        with self.assertRaises(ValueError):self.export(running)
        self.assertTrue(self.export().is_file())
