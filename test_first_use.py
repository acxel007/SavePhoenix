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
            with patch.object(first_use, 'REVISION','future'):
                self.assertEqual(first_use.pending(ProfileDB()), (True,True))

    def launch(self, actions, *, declines=False, close_last=False):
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
            if not declines and not (close_last and action is actions[-1]):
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
        body=next(w for w in descendants(panel) if isinstance(w,tk.Text))
        self.accepted_text=body.get('1.0','end')
        self.assertIn('drive.file',self.accepted_text)
        body.yview_moveto(1)
        root.update_idletasks()
        self.assertAlmostEqual(body.yview()[1],1.0,places=2)
        panel.children['agree'].invoke()
        buttons['accept'].invoke()

    def step(self, index, action='next'):
        def inspect(root):
            tour = root.children['tour']
            self.assertEqual(root.grab_current(), tour)
            if index == 1 and root.winfo_width() >= 990:
                language=next(w for w in descendants(root) if isinstance(w,ttk.Combobox)
                              and tuple(w['values'])==tuple(idiomas.names.values()))
                for item in language.master.winfo_children():
                    self.assertGreaterEqual(item.winfo_width(),item.winfo_reqwidth())
            self.assertTrue(tour.winfo_children()[0]['text'].startswith(str(index)+' / 6'))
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
            if index in (4,5,6):
                label = {4:'Respaldar ahora',5:'Restaurar versión seleccionada',6:'Biblioteca de Drive'}[index]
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

    def test_optional_name_and_local_edit(self):
        def enter(root):
            entry=next(w for w in descendants(root.children['tour']) if isinstance(w,ttk.Entry))
            self.assertTrue(entry.winfo_viewable())
            self.assertGreaterEqual(entry.winfo_width(),entry.winfo_reqwidth())
            entry.insert(0,'  Lu\u0301na 星  ')
            self.step(1)(root)
        def edit(root):
            self.click('Usuario actual')(root)
            root.update_idletasks()
            link=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Conectar con Google')
            self.assertTrue(link.winfo_viewable())
            self.assertTrue(any(isinstance(w,ttk.Label) and w['text']=='Lúna 星' for w in descendants(link.master)))
            self.assertLessEqual(link.master.winfo_rooty()+link.master.winfo_height(),root.winfo_rooty()+root.winfo_height())
            with patch('tkinter.simpledialog.askstring',return_value='Demo') as prompt:
                self.click('Editar nombre')(root)
                self.assertEqual(prompt.call_args.kwargs['initialvalue'],'Lúna 星')
            self.assertFalse(link.winfo_viewable())
        self.launch([self.accept,enter,self.step(2,'skip'),self.direct])
        self.assertEqual(ProfileDB().profile_name(None),'Lúna 星')
        self.launch([self.direct,edit])
        self.assertEqual(ProfileDB().profile_name(None),'Demo')

    def test_profile_contexts(self):
        import sqlite3
        db=ProfileDB()
        db.profile_name('A','Demo')
        db.profile_name('B','B')
        db.profile_name(None,'Local')
        with self.assertRaises(sqlite3.Error):
            with patch.object(db,'_connect',side_effect=sqlite3.OperationalError):
                db.profile_name('A','Lost')
        self.assertEqual([ProfileDB().profile_name(k) for k in ('A','B',None)],['Demo','B','Local'])
        self.assertEqual(Partidas.export_alias('星'*24),'星'*24)
        for bad in ('a\n','LPT¹','a\u202eb','---','A\\B','x@x',None):
            with self.assertRaises(ValueError):Partidas.export_alias(bad)

    def test_direct(self):
        for lang in idiomas.names:
            with self.subTest(lang=lang):
                idiomas.current=lang
                ProfileDB().save_intro('previous')
                self.launch([self.accept, self.step(1),self.step(2,'back'),self.step(1),
                             self.step(2),self.step(3),self.step(4),self.step(5),self.step(6),self.direct])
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

    def test_legacy_import_after_consent_only(self):
        import sqlite3
        import json
        legacy=self.home/'.partidas-pg.json'
        legacy.write_text(json.dumps({'A':{'mode':'manual'}}))
        def decline(root):
            next(w for w in descendants(root) if w.winfo_name()=='leave').invoke()
        def failed(root):
            with patch.object(ProfileDB,'save_intro',side_effect=sqlite3.OperationalError), \
                 patch('tkinter.messagebox.showerror') as error:
                self.accept(root)
                error.assert_called_once()
            decline(root)
        for action in (decline,self.close_window,failed):
            with patch.object(ProfileDB,'open_profiles',side_effect=AssertionError):
                self.launch([action],declines=True)
            db=ProfileDB(metadata_only=True)
            self.assertEqual(db.intro_state(),'')
            with db._connect() as con:
                self.assertFalse(con.execute("SELECT key FROM meta WHERE key LIKE 'legacy_imported/%'").fetchall())
        second=json.dumps({'B':{'mode':'manual'}})
        legacy.write_text(second)
        with patch.object(tk.Tk,'mainloop') as loop:
            self.launch([self.accept,self.close_window],close_last=True)
            loop.assert_not_called()
        self.assertEqual(legacy.read_text(),second)
        self.assertEqual(list(ProfileDB().load_games()),['B'])
        self.assertEqual(ProfileDB().intro_state(),first_use.REVISION)

    @staticmethod
    def close_window(root):
        root.tk.call(root.protocol('WM_DELETE_WINDOW'))

    @staticmethod
    def click(key):
        def invoke(root):
            next(w for w in descendants(root) if isinstance(w,ttk.Button)
                 and w['text']==idiomas.tr(key)).invoke()
        return invoke

    def test_first_x_with_existing_google_profile(self):
        db=ProfileDB()
        db.remember_account('A')
        game={'mode':'manual','account':'A','drive_root':'root','game_key':'key'}
        db.save_games({'Demo':game})
        with patch.object(tk.Tk,'mainloop') as loop,patch.object(ProfileDB,'allows_drive') as drive, \
             patch('Partidas.backup_on_close') as automatic,patch('vigilancia.snapshot') as monitor:
            self.launch([self.accept,self.close_window],close_last=True)
            loop.assert_not_called()
            drive.assert_not_called()
            automatic.assert_not_called()
            monitor.assert_not_called()
        self.assertEqual(db.load_games(),{'Demo':game})
        self.assertEqual(db.last_account(),'A')
        self.assertEqual(db.intro_state(),first_use.REVISION)

    def test_replay_x_and_local_review(self):
        db=ProfileDB()
        db.remember_account('A')
        self.launch([self.accept,self.step(1,'skip'),self.direct])
        client=self.home/'missing'
        client.touch()
        with patch.object(ProfileDB,'save_intro',side_effect=AssertionError):
            self.launch([self.click('Configuración'),self.click('Tutorial'),
                         self.step(1),self.close_window],close_last=True)
        client.unlink()
        self.assertEqual(db.intro_state(),first_use.REVISION+'/skip')
        self.assertEqual(db.last_account(),'A')
        def inspect(root):
            pane=root.grab_current()
            body=next(w for w in descendants(pane) if isinstance(w,tk.Text))
            self.assertEqual(body['state'],'disabled')
            self.assertEqual(self.accepted_text,body.get('1.0','end'))
            self.assertFalse(any(isinstance(w,ttk.Checkbutton) for w in descendants(pane)))
            self.close_window(pane)
        with patch.object(ProfileDB,'save_intro',side_effect=AssertionError):
            self.launch([self.click('Configuración'),self.click('Condiciones y privacidad beta'),
                         inspect,self.direct])

    def test_replay_close_respects_cancel_and_minimize(self):
        db=ProfileDB()
        db.save_intro(first_use.REVISION+'/done')
        save=self.home/'save'
        cache=self.home/'cache'
        save.mkdir()
        cache.mkdir()
        exe=str(self.home/'game.exe')
        db.save_games({'Demo':dict(save=str(save),cloud=str(cache),exe=exe,observe=True)})
        def check(root):
            self.assertIsNone(root.grab_current())
            self.assertEqual(root.state(),'normal')
        def minimized(root):
            self.assertEqual(root.state(),'iconic')
            root.deiconify()
        start=[self.click('Configuración'),self.click('Tutorial'),self.close_window]
        with patch.object(Partidas,'monitor_supported',return_value=True), \
             patch('vigilancia.snapshot',return_value={exe:False}), \
             patch('tkinter.messagebox.askyesnocancel',side_effect=[None,True,False]) as ask:
            self.launch(start+[check]+start+[minimized,lambda root:self.close_window(root)],close_last=True)
            self.assertEqual(ask.call_count,3)
