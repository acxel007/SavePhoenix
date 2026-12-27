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

    def _fixture(self, names, **metadata):
        source = self.usb/self.selected.name
        index = dict(parent=None, game_key=self.target['game_key'],
                     files=dict.fromkeys(names,app.digest(b'x')))
        index.update(metadata)
        with zipfile.ZipFile(source,'w') as archive:
            archive.writestr('index.json',json.dumps(index))
            for name in names:
                archive.writestr('data/'+name,b'x')
        return source

    def test_conflicting_components_rejected_before_import_or_restore(self):
        previous = self.save.with_name(self.save.name+'.previa-12345678')
        previous.mkdir()
        old = previous/'slot.sav'
        old.write_bytes(b'old')
        copies = {p:p.read_bytes() for p in self.cache.iterdir()}
        for pair in [('a','a/b'),('A','a/q'),('a/x','A/y'),('a/B/c','a/b/d'),
                     ('base/file','base/FILE/nested/slot')]:
            for names in (pair,pair[::-1]):
                with self.subTest(names=names):
                    source = self._fixture(names)
                    original = source.read_bytes()
                    with self.assertRaises(ValueError):
                        app.portable_zip(self.target,source,self.history,lambda:None,importing=True)
                    self.assertFalse(list(self.history.iterdir()))
                    with patch('tempfile.mkdtemp',side_effect=AssertionError('staged')), self.assertRaises(ValueError):
                        app.restore(self.g,source)
                    self.assertEqual(source.read_bytes(),original)
                    self.assertEqual(old.read_bytes(),b'old')
                    self.assertEqual(self.slot.read_bytes(),b'three')
                    self.assertEqual(copies,{p:p.read_bytes() for p in self.cache.iterdir()})

    def test_metadata_unicode_and_shared_directories(self):
        for key in ('device','created','game_key','layout'):
            with self.subTest(key=key):
                source = self._fixture(['slot'],**{key:['\udfff'] if key=='layout' else '\ud800'})
                with self.assertRaises(ValueError): app.info(source)
        names = ['Datos/日本語/a','Datos/日本語/b','Datos/otra/a','Datos2']
        source = self._fixture(names,device='PC ñ 🎮')
        self.assertEqual(app.info(source)['device'],'PC ñ 🎮')
        dest = app.portable_zip(self.target,source,self.history,lambda:None,importing=True)
        app.restore(self.target,dest)
        for name in names:
            self.assertEqual((self.other/name).read_bytes(),b'x')

    def test_history_extreme_date_is_displayable(self):
        from datetime import datetime
        source = self._fixture(['slot'],created='9999-12-31T23:59:59.999999+00:00')
        stamp = datetime.fromisoformat(app.info(source)['created']).timestamp()
        # Rounding to year 10000 UTC can still yield a valid local date west of UTC.
        try:
            local = datetime.fromtimestamp(stamp)
        except (ValueError,OverflowError,OSError):
            expected = '—'
        else:
            expected = f'{local:%d/%m/%Y   %H:%M:%S}'
        self.assertEqual(app._history_stamp(stamp),expected)
        for error in (ValueError,OverflowError,OSError):
            with self.subTest(error=error), patch.object(app,'datetime') as clock:
                clock.datetime.fromtimestamp.side_effect = error
                self.assertEqual(app._history_stamp(stamp),'—')
                clock.datetime.fromtimestamp.assert_called_once_with(stamp)
        historical = datetime(2000,2,29,12,34,56)
        self.assertEqual(app._history_stamp(historical.timestamp()),'29/02/2000   12:34:56')

    def test_index_limit_before_decode_and_publish(self):
        index = app.info(self.selected)
        source = self.usb/self.selected.name
        raw = json.dumps(index).encode() + b' ' * 4096
        with zipfile.ZipFile(source,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('index.json',raw)
            z.writestr('data/slot.sav',b'two')
        with patch.object(app,'MAX_INDEX_BYTES',1024), \
                patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('inflated')):
            with self.assertRaises(ValueError): app.info(source)
            with zipfile.ZipFile(source) as z, self.assertRaises(ValueError):
                app.verified_index(self.target,z)
        with patch.object(app,'MAX_INDEX_BYTES',len(raw)):
            self.assertEqual(app.info(source),index)
        previous = self.g.copy()
        self.slot.write_bytes(b'x' * 8192)
        with patch.object(app,'MAX_INDEX_BYTES',64), self.assertRaises(ValueError):
            app.backup(self.g)
        self.assertEqual(self.g,previous)
        self.assertEqual(len(list(self.cache.iterdir())),3)
        with patch.object(app,'MAX_INDEX_BYTES',1024):
            self.assertTrue(app.backup(self.g))
            app.restore(self.g,self.cache/self.g['id'])
        self.assertEqual(self.slot.read_bytes(),b'x' * 8192)

    def test_reject_bad_metadata_before_staging(self):
        import warnings
        index = app.info(self.selected)
        index['parent'] = None
        raw = json.dumps(index)
        cases = [('[1]',False),('{"files":{},'+raw[1:],False),(raw,True)]
        for field,value in [('parent',False),('parents','bad'),('device',[]),
                            ('created',{}),('game_key',1),('game_key',''),('layout',[None]),
                            ('files',[]),('files',{'slot.sav':'bad'})]:
            cases.append((json.dumps(dict(index,**{field:value})),False))
        for path in ('bad?.sav','CON .txt','COM¹.bin','name\x00x','a/../x','dir\\file','C:slot'):
            cases.append((json.dumps(dict(index,files={path:app.digest(b'two')})),False))
        cases.append((json.dumps(dict(index,files=dict.fromkeys(
            ['Slot.sav','slot.sav'],app.digest(b'two')))),False))
        path = self.history/self.selected.name
        for data,duplicate in cases:
            with self.subTest(data=data,duplicate=duplicate):
                with zipfile.ZipFile(path,'w') as z:
                    z.writestr('index.json',data)
                    with warnings.catch_warnings():
                        warnings.simplefilter('ignore',UserWarning)
                        if duplicate:z.writestr('index.json',data)
                    manifest = json.loads(data)
                    files = manifest.get('files') if isinstance(manifest,dict) else None
                    for name in files or ['slot.sav']:
                        z.writestr('data/'+name,b'two')
                original = path.read_bytes()
                with self.assertRaises(ValueError): app.info(path)
                with self.assertRaises(ValueError): app.graph(self.target)
                with patch('tempfile.mkdtemp',side_effect=AssertionError('staged')), self.assertRaises(ValueError):
                    app.restore(self.g,path)
                self.assertEqual(path.read_bytes(),original)
                self.assertEqual(self.slot.read_bytes(),b'three')

    def test_index_crc_and_staging_failure_preserve_progress(self):
        import errno
        index = app.info(self.selected)
        source = self.usb/self.selected.name
        with zipfile.ZipFile(source,'w') as z:
            z.writestr('index.json',json.dumps(index))
            z.writestr('data/slot.sav',b'two')
        source.write_bytes(source.read_bytes().replace(b'slot.sav',b'slot.SAV',1))
        original = source.read_bytes()
        with self.assertRaises(ValueError):
            app.portable_zip(self.target,source,self.history,lambda:None,importing=True)
        self.assertEqual(source.read_bytes(),original)
        self.assertFalse(list(self.history.iterdir()))
        prior = self.save.with_name(self.save.name+'.previa-12345678')
        prior.mkdir()
        (prior/'slot').write_bytes(b'previous')
        state = self.g.copy()
        copies = {p:p.read_bytes() for p in self.cache.iterdir()}
        def full(src,dst):
            dst.write(src.read(1))
            raise OSError(errno.ENOSPC,'full')
        with patch('shutil.copyfileobj',side_effect=full), self.assertRaises(OSError):
            app.restore(self.g,self.selected)
        self.assertEqual(self.g,state)
        self.assertEqual(self.slot.read_bytes(),b'three')
        self.assertEqual((prior/'slot').read_bytes(),b'previous')
        self.assertEqual(copies,{p:p.read_bytes() for p in self.cache.iterdir()})
        self.assertFalse(list(self.save.parent.glob('.savephoenix-stage-*')))

    def test_file_location_must_use_canonical_slot_before_import(self):
        target = dict(self.target, save=str(self.other/'slot.sav'))
        target['locations'] = [dict(path=target['save'],kind='file',label='demo')]
        source = self.usb/self.selected.name
        for name in ('00/slot','1/slot','0/other'):
            manifest = dict(files={name:app.digest(b'two')},layout=app.layout(target),
                            game_key=target['game_key'],parent=None)
            with zipfile.ZipFile(source,'w') as z:
                z.writestr('index.json',json.dumps(manifest))
                z.writestr('data/'+name,b'two')
            with self.subTest(name=name), self.assertRaises(ValueError):
                app.portable_zip(target,source,self.history,lambda:None,importing=True)
            self.assertFalse(list(self.history.iterdir()))
            self.assertFalse(list(self.other.iterdir()))

    def test_unsupported_data_rejected_before_open_or_publication(self):
        original={p:p.read_bytes() for p in self.cache.iterdir()}
        prior=self.save.with_name(self.save.name+'.previa-12345678')
        prior.mkdir()
        (prior/'slot.sav').write_bytes(b'prior')
        manifest=app.info(self.selected)
        for codec in (zipfile.ZIP_BZIP2,zipfile.ZIP_LZMA):
            with self.subTest(codec=codec):
                source=self.usb/self.selected.name
                with zipfile.ZipFile(source,'w') as z:
                    z.writestr('index.json',json.dumps(manifest))
                    z.writestr('data/slot.sav',b'two',compress_type=codec)
                raw=source.read_bytes()
                self.selected.write_bytes(raw)
                try:
                    with patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('opened a member')):
                        with self.assertRaises(ValueError):app.info(source)
                        with self.assertRaises(ValueError):app.restore(self.g,self.selected)
                        with self.assertRaises(ValueError):app.portable_zip(self.g,self.selected,self.history,lambda:None)
                        with self.assertRaises(ValueError):
                            app.portable_zip(self.target,source,self.history,lambda:None,importing=True)
                    self.assertEqual(self.selected.read_bytes(),raw)
                    self.assertEqual(source.read_bytes(),raw)
                    self.assertFalse(list(self.history.iterdir()))
                    self.assertFalse(list(self.other.iterdir()))
                    self.assertEqual(self.slot.read_bytes(),b'three')
                    self.assertEqual((prior/'slot.sav').read_bytes(),b'prior')
                    self.assertEqual({p:p.read_bytes() for p in self.cache.iterdir()},original|{self.selected:raw})
                finally:
                    self.selected.write_bytes(original[self.selected])

    def test_pg_member_flags_and_large_declared_size(self):
        for codec in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
            source=self.usb/self.selected.name
            with zipfile.ZipFile(source,'w',codec) as z:
                z.writestr('index.json',json.dumps(app.info(self.selected)))
                z.writestr('data/slot.sav',b'two')
            with zipfile.ZipFile(source) as z:
                member=z.getinfo('data/slot.sav')
                member.file_size=1<<34  # Metadata only. Never read this simulated payload.
                member.flag_bits=0x808 | (6 if codec==zipfile.ZIP_DEFLATED else 0)
                self.assertEqual(app.verified_index(self.g,z)['files'],{'slot.sav':app.digest(b'two')})
                for entry in z.infolist():
                    for flag in (1,0x20,0x40,0x2000,0x8000):
                        with self.subTest(codec=codec,entry=entry.filename,flag=flag), \
                             patch.object(entry,'flag_bits',flag),patch.object(z,'open') as opened:
                            with self.assertRaises(ValueError):app.verified_index(self.g,z)
                            opened.assert_not_called()
            imported=app.portable_zip(self.target,source,self.history,lambda:None,importing=True)
            self.assertEqual(app.info(imported)['files'],{'slot.sav':app.digest(b'two')})
            imported.unlink()

    def test_legacy_single_parent_and_bounded_read(self):
        index = app.info(self.selected)
        legacy = {key:index[key] for key in ('files','parent','created')}
        raw = json.dumps(legacy).encode()
        with zipfile.ZipFile(self.selected,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('index.json',raw)
            z.writestr('data/slot.sav',b'two')
        with patch.object(app,'MAX_INDEX_BYTES',1024), zipfile.ZipFile(self.selected) as z:
            with patch.object(z,'open') as opened:
                stream = opened.return_value.__enter__.return_value
                stream.read.return_value = raw + b' ' * (1025-len(raw))
                with self.assertRaises(ValueError): app.verified_index(self.g,z)
                stream.read.assert_called_once_with(1025)
        self.assertEqual(app.graph(self.g)[0],[self.g['id']])
        old = app.restore(self.g,self.selected)
        self.assertEqual(self.slot.read_bytes(),b'two')
        self.assertEqual((old/'slot.sav').read_bytes(),b'three')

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
            while buttons['Agregar'].instate(['disabled']) and time.monotonic() < deadline:
                root.update()
                time.sleep(.01)
            self.assertFalse(buttons['Agregar'].instate(['disabled']))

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
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            root.update()
            buttons = {w.cget('text'): w for w in widgets(root) if isinstance(w, ttk.Button)}
            export = buttons['Exportar respaldo']
            versions = next(w for w in widgets(root) if isinstance(w, tk.Listbox))
            from test_main_window import wait_history
            wait_history(root)
            versions.selection_set(1)
            versions.event_generate('<<ListboxSelect>>')
            book=next(w for w in widgets(root) if isinstance(w,ttk.Notebook))
            book.select(2)
            root.update()
            export.invoke()
            self.assertFalse(export.instate(['disabled']))
            folder.return_value = str(self.usb)
            with patch.object(app, 'portable_zip', side_effect=OSError):
                export.invoke()
                wait_idle()
            error.assert_called_once()

            picker = next(w for w in widgets(root) if isinstance(w,ttk.Treeview))
            def exercise(button):
                tick = threading.Event()
                responsive = []

                def slow(*args, **kwargs):
                    responsive.append(tick.wait(2))
                    return real_transfer(*args, **kwargs)

                with patch.object(app, 'portable_zip', side_effect=slow):
                    root.after(100, tick.set)
                    self.assertTrue(button.winfo_viewable())
                    for event in ('<Enter>','<ButtonPress-1>','<ButtonRelease-1>'):
                        button.event_generate(event,x=button.winfo_width()//2,y=button.winfo_height()//2)
                    for label in ('Restaurar versión seleccionada', 'Cambiar de cuenta de Google',
                                  'Importar ZIP de SavePhoenix', 'Exportar respaldo'):
                        self.assertTrue(buttons[label].instate(['disabled']))
                    self.assertTrue(picker.instate(['disabled']))
                    selected=picker.selection()
                    picker.selection_set(next(i for i in picker.get_children() if i not in selected))
                    root.update()
                    self.assertEqual(picker.selection(),selected)
                    if button==import_zip:
                        self.assertEqual(count('ok'),0)
                        button.invoke()  # Disabled while reserved. No second operation.
                    wait_idle()
                    self.assertEqual(responsive, [True])

            import_zip=buttons['Importar ZIP de SavePhoenix']
            exercise(export)
            picker.selection_set(next(i for i in picker.get_children() if picker.set(i,'game')=='Destino'))
            root.update()
            book.select(2)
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
                # A file arriving while the dialog is open must still block publication.
                marker=self.history/'.pending'
                def changed(*args, **kwargs):
                    marker.write_bytes(b'keep')
                    return True
                confirm.side_effect=changed
                import_zip.invoke()
                wait_idle()
                self.assertEqual(list(self.history.iterdir()),[marker])
                self.assertEqual(marker.read_bytes(),b'keep')
                self.assertEqual(count('error'),2)
                confirm.side_effect=None
                choose.reset_mock()
                confirm.reset_mock()
                import_zip.invoke()
                choose.assert_not_called()
                confirm.assert_not_called()
                self.assertIn('historial vacío',error.call_args.args[1])
                self.assertFalse(import_zip.instate(['disabled']))
                marker.unlink()
                exercise(import_zip)
                snapshot={p.name:p.read_bytes() for p in self.history.iterdir()}
                choose.reset_mock()
                confirm.reset_mock()
                import_zip.invoke()
                choose.assert_not_called()
                confirm.assert_not_called()
                self.assertIn('Restaurar versión seleccionada',error.call_args.args[1])
                self.assertEqual({p.name:p.read_bytes() for p in self.history.iterdir()},snapshot)
            wait_history(root)
            self.assertTrue(export.instate(['disabled']))
            self.assertEqual(versions.size(),1)
            self.assertEqual([count(k) for k in ('cancel','error','ok')],[2,4,1])
            self.assertEqual(error.call_count,5)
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
