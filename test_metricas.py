import gc
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import unittest
from unittest.mock import patch

import idiomas
import metricas
import Partidas
from perfil_db import ProfileDB
from test_main_window import descendants,wait_backup


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.session = metricas.Session()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_default_reject_clear_and_stale_completion(self):
        s = self.session
        with patch('metricas.time.monotonic') as clock:
            for consent in (None,False,1,'yes'):
                if consent is not None:s.consent(consent)
                s.start('sync')('ok')
                self.assertFalse(s.enabled)
                self.assertEqual(s.preview(),'')
            clock.assert_not_called()
        s.consent(True)
        stale = s.start('restore')
        s.start('import')('error')
        self.assertTrue(s.preview())
        s.clear()
        stale('ok')
        self.assertEqual(s.preview(),'')
        stale = s.start('backup')
        s.consent(False)
        s.consent(True)
        stale('ok')
        self.assertEqual(s.preview(),'')
        self.assertFalse(metricas.Session().enabled)

    def test_buckets_allowlist_limit_and_failure(self):
        s = self.session
        s.consent(True)
        for value in ('demo@example.invalid','C:/Games/slot.sav','token',123,[],None):
            s.start(value)('ok')
            s.start('sync')(value)
        with patch('metricas.time.monotonic',side_effect=RuntimeError):
            s.start('backup')('ok')
        self.assertFalse(s.preview())
        for duration in (.4,.7,1,5,30,120):
            with patch('metricas.time.monotonic',side_effect=[42,42+duration]):
                finish=s.start('backup')
                finish('ok')
                finish('error')
        rows=json.loads(s.preview())['totals']
        self.assertEqual({r['duration']:r['count'] for r in rows},
                         {'<1s':2,'1-5s':1,'5-30s':1,'30-120s':1,'120s+':1})
        for _ in range(1100):s.start('add')('cancel')
        self.assertEqual(sum(r['count'] for r in json.loads(s.preview())['totals']),1000)

    def test_export_access(self):
        s=self.session
        s.consent(True)
        s.start('restore')('error')
        out=self.home/'summary.json'
        shown=s.preview()
        for data,confirmed,profiles in [(shown,False,()),(shown+'secret',True,()),
                                        (shown,True,[dict(save=str(self.home))])]:
            with self.assertRaises(PermissionError):s.export(out,data,confirmed,profiles)
            self.assertFalse(out.exists())
        s.export(out,shown,True,())
        self.assertEqual(out.read_bytes(),shown.encode())
        if os.name!='nt':self.assertEqual(out.stat().st_mode&0o777,0o600)
        with self.assertRaises(ValueError):s.export(out,shown,True,())
        s.consent(False)
        with self.assertRaises(PermissionError):s.export(self.home/'other.json',shown,True,())

    def test_export_short_write_and_destination_race(self):
        s=self.session
        s.consent(True)
        s.start('import')('cancel')
        shown=s.preview()
        target=self.home/'summary.json'
        write=os.write
        def short(fd,data):
            return write(fd,data[:5])
        with patch('metricas.os.write',side_effect=short),self.assertRaises(OSError):
            s.export(target,shown,True,())
        self.assertEqual(list(self.home.iterdir()),[])
        with patch('metricas.os.fsync',side_effect=OSError('full')),self.assertRaises(OSError):
            s.export(target,shown,True,())
        self.assertEqual(list(self.home.iterdir()),[])
        def concurrent(fd):
            target.write_bytes(b'other')
        with patch('metricas.os.fsync',side_effect=concurrent),self.assertRaises(FileExistsError):
            s.export(target,shown,True,())
        self.assertEqual(list(self.home.iterdir()),[target])
        self.assertEqual(target.read_bytes(),b'other')

    def test_version_in_reports(self):
        import diagnostico
        self.session.consent(True)
        self.session.start('backup')('ok')
        self.assertNotIn('PL01',metricas.VERSION)
        self.assertIn(metricas.VERSION,diagnostico.report_text(metricas.VERSION))
        self.assertEqual(json.loads(self.session.preview())['version'],metricas.VERSION)

    def test_tk_consent_and_summary(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        home=self.home
        save,cache=home/'private-save',home/'cache'
        save.mkdir()
        cache.mkdir()
        (save/'private-slot').write_bytes(b'private')
        s=self.session
        out=home/'summary.json'
        def button(w,key):
            return next(child for child in descendants(w) if isinstance(child,ttk.Button)
                        and child.cget('text')==idiomas.tr(key))
        def visit(pane):
            pane.update()
            if pane.title()==idiomas.tr('Configuración'):
                button(pane,'Métricas locales').invoke()
            else:
                screen=pane.winfo_screenheight()
                self.assertLessEqual(pane.winfo_reqheight(),screen-50)
                self.assertLessEqual(pane.winfo_reqwidth(),pane.winfo_screenwidth()-30)
                self.assertTrue(any(idiomas.tr('Reportar fallo') in w.cget('text')
                                    for w in descendants(pane) if isinstance(w,ttk.Label)))
                for w in descendants(pane):
                    if isinstance(w,ttk.Button):
                        self.assertTrue(w.winfo_ismapped())
                        self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth())
                preview=next(w for w in descendants(pane) if isinstance(w,tk.Text))
                self.assertEqual(preview.get('1.0','end-1c'),s.preview())
                button(pane,action).invoke()
            if pane.winfo_exists():pane.destroy()
        with (patch.dict(os.environ,LOCALAPPDATA=str(home),HOME=str(home)),
              patch.object(Path,'home',return_value=home),patch('idiomas.settings',home/'lang'),
              patch('idiomas.current','es'),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch.object(root,'wait_window',side_effect=visit),
              patch.object(tk.Toplevel,'wait_window',lambda self,w:visit(w)),
              patch('metricas.Session',return_value=s),patch('nube.credentials_path',return_value=home/'absent'),
              patch('nube.connect') as network,patch('Partidas.monitor_supported',return_value=False),
              patch.object(messagebox,'askokcancel',return_value=True) as proceed,
              patch.object(messagebox,'askyesno',return_value=False) as confirm,
              patch.object(filedialog,'asksaveasfilename',return_value=str(out)) as destination,
              patch.object(messagebox,'showinfo'),patch.object(messagebox,'showerror') as error):
            db=ProfileDB()
            db.save_games({'private-game':dict(save=str(save),cloud=str(cache),mode='manual')})
            db.close()
            with patch('first_use.pending', return_value=(False, False)):
                Partidas.main()
            self.assertIn(metricas.VERSION,root.title())
            root.update()
            language=next(w for w in descendants(root) if isinstance(w,ttk.Combobox)
                          and tuple(w.cget('values'))==tuple(idiomas.names.values()))
            action='Cerrar'
            invitation=button(root,'Ver opciones')
            self.assertTrue(invitation.winfo_ismapped())
            invitation.invoke()
            root.update()
            self.assertFalse(invitation.winfo_ismapped())
            self.assertFalse(s.enabled)
            action='Continuar sin activar'
            button(root,'Configuración').invoke()
            button(root,'Respaldar ahora').invoke()
            wait_backup(root)
            self.assertEqual(s.preview(),'')
            for i in range(len(idiomas.names)):
                language.current(i)
                language.event_generate('<<ComboboxSelected>>')
                root.update()
                self.assertFalse(invitation.winfo_ismapped())
                self.assertFalse(s.enabled)
                for action in ('Cerrar','Continuar sin activar'):
                    button(root,'Configuración').invoke()
                    self.assertFalse(s.enabled)
                action='Activar esta sesión'
                button(root,'Configuración').invoke()
                self.assertTrue(s.enabled)
                proceed.return_value=False
                button(root,'Respaldar ahora').invoke()
                wait_backup(root)
                proceed.return_value=True
                button(root,'Respaldar ahora').invoke()
                wait_backup(root)
                self.assertNotIn('private',s.preview())
                self.assertEqual({r['result'] for r in json.loads(s.preview())['totals']},{'ok','cancel'})
                if i==0:
                    with patch.object(s,'start',side_effect=RuntimeError):
                        (save/'private-slot').write_bytes(b'changed')
                        button(root,'Respaldar ahora').invoke()
                        wait_backup(root)
                    self.assertEqual(len(list(cache.glob('PG-*.zip'))),2)
                    with patch('arcade.editor'),patch('metricas.time') as clock:
                        clock.monotonic.side_effect=[10,17,25,66]
                        button(root,'Agregar').invoke()
                        button(root,'Configurar juego').invoke()
                    with patch('intercambio.exchange',side_effect=ValueError('private')):
                        button(root,'Sincronizar y actualizar historial').invoke()
                    error.assert_called_once()
                    error.reset_mock()
                    totals=json.loads(s.preview())['totals']
                    self.assertEqual({r['operation']:r['duration'] for r in totals
                                      if r['operation'] in ('add','configure')},
                                     {'add':'5-30s','configure':'30-120s'})
                    for op,result in [('add','cancel'),('configure','cancel'),('sync','error')]:
                        self.assertTrue(any(r['operation']==op and r['result']==result for r in totals))
                    self.assertNotIn('private',s.preview())
                out=home/f'summary-{i}.json'
                destination.return_value=str(out)
                confirm.return_value=False
                action='Exportar resumen'
                button(root,'Configuración').invoke()
                self.assertFalse(out.exists())
                confirm.return_value=True
                button(root,'Configuración').invoke()
                self.assertEqual(out.read_bytes(),s.preview().encode())
                action='Borrar métricas'
                button(root,'Configuración').invoke()
                self.assertEqual(s.preview(),'')
                action='Dejar apagadas y borrar'
                button(root,'Configuración').invoke()
                self.assertFalse(s.enabled)
            network.assert_not_called()
            error.assert_not_called()
