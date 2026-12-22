import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import Partidas
import first_use
import idiomas
from perfil_db import ProfileDB
from test_main_window import descendants


class Welcome(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for context in (patch.dict(os.environ, HOME=tmp.name, LOCALAPPDATA=tmp.name),
                        patch.object(Path, 'home', return_value=self.home),
                        patch.object(idiomas, 'current', 'es'),
                        patch.object(idiomas, 'settings', self.home/'language'),
                        patch.object(Partidas, 'monitor_supported', return_value=False)):
            context.start()
            self.addCleanup(context.stop)

    def test_revision(self):
        db = ProfileDB()
        for suffix, expected in [('',(False,True)),('/skip',(False,False)),('/done',(False,False))]:
            db.save_intro(first_use.REVISION+suffix)
            self.assertEqual(first_use.pending(ProfileDB()), expected)
            with patch.object(first_use, 'REVISION','beta-2'):
                self.assertEqual(first_use.pending(ProfileDB()), (True,True))

    def launch(self, actions, *, declines=False):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        errors = []
        steps = iter(actions)
        def fail(*exc):
            errors.append(exc[1])
            if 'terms' in root.children:
                root.children['terms'].destroy()
            elif 'tour' in root.children:
                root.children['tour'].destroy()
                root.after_idle(root.destroy)
            else:
                root.destroy()
        root.report_callback_exception = fail

        def tick():
            root.update_idletasks()
            action = next(steps, None)
            if action is None:
                root.destroy()
                return
            if not declines:
                root.after_idle(lambda:root.after(160, tick))
            action(root)

        root.after_idle(lambda:root.after(170,tick))
        with (patch.object(tk, 'Tk', return_value=root), patch('nube.connect') as connect,
              patch('nube.credentials_path', return_value=self.home/'missing'),
              patch('Partidas.backup') as backup, patch('Partidas.restore') as restore,
              patch('tkinter.messagebox.showerror') as error):
            Partidas.main()
            connect.assert_not_called()
            backup.assert_not_called()
            restore.assert_not_called()
            error.assert_not_called()
        if errors:
            raise errors[0]
        self.assertIsNone(next(steps, None))

    def accept(self, root):
        panel = root.children['terms']
        buttons = {w.winfo_name():w for w in descendants(panel) if isinstance(w, ttk.Button)}
        self.assertTrue(buttons['accept'].instate(['disabled']))
        self.assertFalse(panel.children['agree'].instate(['selected']))
        for w in [*buttons.values(),panel.children['agree']]:
            self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth())
            self.assertGreaterEqual(w.winfo_height(),w.winfo_reqheight())
        panel.children['agree'].invoke()
        buttons['accept'].invoke()

    def step(self, index, action='next'):
        def inspect(root):
            tour = root.children['tour']
            self.assertEqual(root.grab_current(), tour)
            self.assertTrue(tour.winfo_children()[0]['text'].startswith(str(index)+' / 5'))
            self.assertGreaterEqual(tour.winfo_height(),tour.winfo_reqheight())
            self.assertLessEqual(tour.winfo_y()+tour.winfo_height(),root.winfo_height())
            for w in descendants(tour):
                if isinstance(w,ttk.Button):
                    self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth())
            if index in (2,3):
                preview = next(w for w in root.winfo_children() if hasattr(w, 'preview_values'))
                timing = next(w for w in descendants(preview) if isinstance(w,ttk.Combobox))
                self.assertEqual(timing.get(),idiomas.tr('Al pulsar Respaldar ahora'))
                self.assertFalse(any(w['command'] for w in descendants(preview) if isinstance(w,ttk.Button)))
            if index in (4,5):
                label = 'Respaldar ahora' if index==4 else 'Restaurar versión seleccionada'
                control = next(w for w in descendants(root) if isinstance(w,ttk.Button)
                               and w['text']==idiomas.tr(label))
                self.assertTrue(control.winfo_ismapped())
                control.invoke()  # Even a direct dispatch must do nothing during the tour.
            if index==2:
                root.geometry('900x460')
            if action.startswith('<'):
                root.focus_force()
                root.focus_set()
                next(w for w in descendants(tour) if w.winfo_name()=='next').focus_force()
                root.focus_get().event_generate(action)
            else:
                next(w for w in descendants(tour) if w.winfo_name()==action).invoke()
        return inspect

    def direct(self, root):
        self.assertNotIn('terms',root.children)
        self.assertNotIn('tour',root.children)
        self.assertIsNone(root.grab_current())
        self.assertTrue(any(isinstance(w,ttk.Button) and w.winfo_ismapped()
                            and w['text']==idiomas.tr('Agregar juego') for w in descendants(root)))

    def test_direct(self):
        for lang in idiomas.names:
            with self.subTest(lang=lang):
                idiomas.current=lang
                ProfileDB().save_intro('previous')
                self.launch([self.accept, self.step(1),self.step(2,'back'),self.step(1),
                             self.step(2),self.step(3),self.step(4),self.step(5),self.direct])
                self.assertEqual(ProfileDB().intro_state(),first_use.REVISION+'/done')
                self.assertFalse(ProfileDB().load_games())
        self.launch([self.direct])

    def test_exit_skip_replay(self):
        def leave(root):
            next(w for w in descendants(root) if w.winfo_name()=='leave').invoke()
        self.launch([leave], declines=True)
        self.assertEqual(ProfileDB().intro_state(),'')
        self.launch([lambda root:root.tk.call(root.protocol('WM_DELETE_WINDOW'))], declines=True)
        self.assertEqual(ProfileDB().intro_state(),'')
        self.launch([self.accept,self.step(1,'<Tab>'),self.step(1,'<Escape>'),self.direct])
        self.assertEqual(ProfileDB().intro_state(),first_use.REVISION+'/skip')
        def button(key):
            return lambda root: next(w for w in descendants(root)
                                     if isinstance(w,ttk.Button) and w['text']==idiomas.tr(key)).invoke()
        self.launch([self.direct,button('Configuración'),button('Tutorial'),self.step(1),
                     self.step(2,'skip'),self.direct])

    def test_language_change_clears_choice(self):
        def change(root):
            panel = root.children['terms']
            panel.children['agree'].invoke()
            combo = next(w for w in descendants(panel) if isinstance(w,ttk.Combobox))
            combo.current(1)
            combo.event_generate('<<ComboboxSelected>>')
            self.assertEqual(idiomas.current, 'en')
            self.assertFalse(panel.children['agree'].instate(['selected']))
            root.event_generate('<Escape>')
        self.launch([change],declines=True)
        self.assertEqual(ProfileDB().intro_state(),'')

    def test_shortcut(self):
        def click(root):
            next(w for w in descendants(root) if isinstance(w,ttk.Button)
                 and w['text']=='Agregar juego').invoke()
        def cancel(root):
            editor=root.grab_current()
            self.assertEqual(editor.title(),'Configurar juego')
            next(w for w in descendants(editor) if isinstance(w,ttk.Button)
                 and w['text']=='Cancelar').invoke()
        self.launch([self.accept,self.step(1,'skip'),click,cancel,self.direct])
        self.assertFalse(ProfileDB().load_games())

    def test_existing(self):
        save=self.home/'save'
        cache=self.home/'cache'
        save.mkdir()
        cache.mkdir()
        (save/'demo').write_bytes(b'first')
        game=dict(save=str(save),cloud=str(cache),mode='manual',on_exit=False,
                  device='test',game_key=Partidas.digest(b'demo'))
        ProfileDB().save_games({'Demo':game})
        def check(root):
            self.assertTrue(any(isinstance(w,ttk.Button) and w.winfo_ismapped()
                                and w['text']=='Respaldar ahora' for w in descendants(root)))
        self.launch([self.accept,self.step(1,'skip'),check])
        self.launch([check])
        self.assertEqual(ProfileDB().load_games(),{'Demo':game})
        self.assertEqual((save/'demo').read_bytes(),b'first')
        self.assertFalse(list(cache.iterdir()))
