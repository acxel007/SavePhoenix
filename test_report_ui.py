import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import idiomas
import metricas
import diagnostico
import report_ui
from test_diagnostico import PIXEL
from version_savephoenix import VERSION


def controls(window, kind):
    for child in window.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from controls(child, kind)


class ReportPrivacy(unittest.TestCase):
    def test_report_dialog(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.geometry('200x100')
        root.update()
        for lang in ('es', 'en', 'pt', 'fr', 'de', 'zh-CN', 'ja'):
            with self.subTest(lang=lang), patch.object(idiomas, 'current', lang), tempfile.TemporaryDirectory() as tmp:
                self.exercise(root, Path(tmp))

    def exercise(self, root, folder):
        photo = folder/'private.png'
        photo.write_bytes(PIXEL)
        target = folder/'report.zip'
        text = folder/'text.zip'
        errors = []
        def check(window):
            window.update_idletasks()
            self.assertLessEqual(window.winfo_reqheight(), 520)
            self.assertLessEqual(window.winfo_reqwidth(), 990)
            self.assertTrue(any('EXIF' in w['text'] for w in controls(window, ttk.Label)))

        def button(window, label):
            return next(w for w in controls(window, ttk.Button) if w['text'] == idiomas.tr(label))

        def drive(preview):
            try:
                check(preview)
                consent, = controls(preview, ttk.Checkbutton)
                save = button(preview, 'Guardar ZIP local (solo texto)')
                self.assertFalse(consent.instate(['selected']))
                consent.invoke()
                if mode == 'close':
                    return
                if mode == 'failure':
                    with patch.object(ZipFile, 'writestr', side_effect=OSError('disk full')):
                        save.invoke()
                    error.assert_called_once()
                    error.reset_mock()
                    self.assertFalse(target.exists())
                    self.assertFalse(consent.instate(['selected']))
                    return
                save.invoke()
                if mode == 'cancel':
                    self.assertFalse(target.exists())
                    self.assertFalse(consent.instate(['selected']))
                    save.invoke()
                if mode == 'existing':
                    error.assert_called_once()
                    self.assertFalse(consent.instate(['selected']))
            except Exception as exc:
                errors.append(exc)
            finally:
                if preview.winfo_exists():
                    preview.destroy()

        def main(dlg):
            nonlocal mode
            try:
                button(dlg, 'Elegir fotos').invoke()
                check(dlg)
                for mode in ('close', 'failure', 'cancel', 'accept', 'existing'):
                    button(dlg, 'Revisar y exportar').invoke()
                    if errors:
                        raise errors.pop()
                    if mode == 'close':
                        self.assertFalse(list(folder.glob('*.zip')))
                    if mode == 'accept':
                        original = target.read_bytes()
                self.assertEqual(target.read_bytes(), original)
                with ZipFile(text) as z:
                    self.assertEqual(z.namelist(), ['diagnostico.txt'])
                    self.assertIn(VERSION, z.read('diagnostico.txt').decode())
                    self.assertNotIn(b'private.png', z.read('diagnostico.txt'))
                with ZipFile(target) as z:
                    self.assertEqual(z.read('foto-01.png'), PIXEL)
                self.assertEqual(photo.read_bytes(), PIXEL)
                github = button(dlg, 'Formulario público de GitHub')
                github.invoke()
                browser.assert_not_called()
                self.assertEqual(ask.call_args.kwargs['default'], messagebox.NO)
                github.invoke()
                browser.assert_called_once_with(report_ui.ISSUE_FORM)
            finally:
                dlg.destroy()

        mode = None
        with patch.object(root, 'wait_window', side_effect=main), \
             patch.object(tk.Toplevel, 'wait_window', side_effect=drive), \
             patch.object(filedialog, 'askopenfilenames', return_value=(str(photo),)), \
             patch.object(filedialog, 'asksaveasfilename', side_effect=[str(target), '', str(text), str(target), str(target)]), \
             patch.object(messagebox, 'showinfo'), patch.object(messagebox, 'showerror') as error, \
             patch.object(messagebox, 'askyesno', side_effect=[False, True]) as ask, \
             patch.object(report_ui.webbrowser, 'open') as browser:
            report_ui.open_report(root, VERSION, profiles=())

    def test_session_attachments(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.update()
        for lang in ('es','en','pt','fr','de','zh-CN','ja'):
            with self.subTest(lang=lang), patch.object(idiomas,'current',lang), tempfile.TemporaryDirectory() as tmp:
                self.session_cases(root,Path(tmp))

    def session_cases(self, root, folder):
        session = metricas.Session()
        source=folder/'save'
        source.mkdir()
        profiles=[dict(save=str(source))]
        photo = folder/'private.png'
        photo.write_bytes(PIXEL)
        errors = []

        def button(w,key):
            return next(b for b in controls(w,ttk.Button) if b['text']==idiomas.tr(key))

        def choose(**kwargs):
            # An event arrives while the native file picker is open.
            diagnostico.record('conflicto')
            if mode=='change':
                session.start('backup')('error')
            if mode=='disable':
                session.consent(False)
            if mode in ('clear','recreate'):
                session.clear()
                if mode=='recreate':
                    session.start('add')('ok')
            if mode=='cancel':
                return ''
            return str(target)

        def preview(w):
            try:
                w.update()
                pages=list(controls(w,tk.Text))
                shown=pages[0].get('1.0','end-1c')
                save=button(w,'Guardar ZIP local (solo texto)')
                checks=list(controls(w,ttk.Checkbutton))
                for check in checks:
                    self.assertFalse(check.instate(['selected']))
                if mode in ('off','empty'):
                    self.assertEqual(len(checks),1)
                else:
                    self.assertEqual(len(checks),2)
                    tabs=next(controls(w,ttk.Notebook))
                    tabs.select(1)
                    w.update()
                    self.assertLessEqual(w.winfo_reqheight(),520)
                    self.assertLessEqual(w.winfo_reqwidth(),990)
                    self.assertTrue(save.winfo_ismapped())
                    snapshot=pages[1].get('1.0','end-1c')
                    self.assertEqual(snapshot,session.preview())
                    if mode!='decline':
                        checks[0].invoke()
                    if mode in ('both','fail','cancel','protected'):
                        checks[1].invoke()
                save.invoke()
                if mode in ('cancel','fail','protected'):
                    self.assertTrue(all(not b.instate(['selected']) for b in checks))
                    self.assertFalse(target.exists())
                    return
                if mode in ('change','clear','disable','recreate'):
                    self.assertFalse(target.exists())
                    return
                with ZipFile(target) as z:
                    self.assertEqual(z.read('diagnostico.txt'),shown.encode())
                    expected=['diagnostico.txt']
                    if mode in ('metrics','both'):
                        expected.append('metricas.json')
                        self.assertEqual(z.read('metricas.json'),snapshot.encode())
                    if mode=='both':
                        expected.extend(['foto-01.png','foto-02.png','foto-03.png'])
                        self.assertEqual(z.read('foto-01.png'),PIXEL)
                    self.assertEqual(z.namelist(),expected)
            except Exception as exc:
                errors.append(exc)
            finally:
                if w.winfo_exists():
                    w.destroy()

        def dialog(w):
            nonlocal mode,target
            try:
                button(w,'Elegir fotos').invoke()
                for mode in ('off','empty','decline','metrics','both','cancel','fail','protected','change','clear','disable','recreate'):
                    target=(source if mode=='protected' else folder)/(mode+'.zip')
                    session.clear()
                    session.consent(mode!='off')
                    if mode!='empty':
                        session.start('add')('ok')
                    if mode=='fail':
                        with patch.object(ZipFile,'writestr',side_effect=OSError):
                            button(w,'Revisar y exportar').invoke()
                    else:
                        button(w,'Revisar y exportar').invoke()
                    if errors:
                        raise errors.pop()
            finally:
                w.destroy()

        mode=target=None
        with (patch.object(root,'wait_window',side_effect=dialog),
              patch.object(tk.Toplevel,'wait_window',side_effect=preview),
              patch.object(filedialog,'askopenfilenames',return_value=(str(photo),)*3),
              patch.object(filedialog,'asksaveasfilename',side_effect=choose),
              patch.object(messagebox,'showinfo'),patch.object(messagebox,'showerror') as failure,
              patch.object(messagebox,'showwarning') as stale,
              patch.object(report_ui.webbrowser,'open') as browser,
              patch.object(diagnostico,'_counts',diagnostico.Counter()),
              patch.object(metricas.time,'monotonic',return_value=1)):
            report_ui.open_report(root,VERSION,session,profiles=profiles)
            browser.assert_not_called()
            self.assertEqual(stale.call_count,4)
            self.assertEqual(failure.call_count,2)
            self.assertEqual(photo.read_bytes(),PIXEL)
