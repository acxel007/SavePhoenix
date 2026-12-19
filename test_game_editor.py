import gc
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import arcade


class GameEditor(unittest.TestCase):
    def setUp(self):
        try:self.root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(self.root.destroy)
        arcade.theme(self.root)
        self.root.geometry('900x480')
        self.root.update()
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        for name in ('save','cache','mirror','other'):
            (self.home/name).mkdir()
        self.old=dict(save=str(self.home/'save'),cloud=str(self.home/'cache'),
                      mode='manual',id='old')
        self.saved=[]

    def run_editor(self,profile,action,connection=None):
        errors=[]
        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)
        def edit():
            pane=self.root.grab_current()
            def control(text):
                return next(w for w in widgets(pane) if isinstance(w,(ttk.Button,ttk.Checkbutton,
                            ttk.Radiobutton)) and w.cget('text')==text)
            try:
                pane.update_idletasks()
                self.assertLessEqual(pane.winfo_rooty()+pane.winfo_height(),pane.winfo_screenheight())
                save=control('Guardar configuración')
                self.assertTrue(save.winfo_viewable())
                action(pane,control,list(widgets(pane)))
            except Exception as exc:errors.append(exc)
            finally:
                if pane.winfo_exists():pane.destroy()
        self.root.after(80,edit)
        with patch.object(Path,'home',return_value=self.home),patch('idiomas.current','es'):
            arcade.editor(self.root,'Demo' if profile.get('save') else '',profile,connection,
                          lambda n,g:self.saved.append(g),None,None)
        if errors:raise errors[0]

    def test_empty_source_and_disconnected(self):
        def edit(win,control,widgets):
            next(w for w in widgets if type(w) is ttk.Entry).insert(0,'Demo')
            self.assertTrue(control('En esta PC').instate(['selected']))
            with patch.object(arcade.msg,'showerror') as error:
                control('Guardar configuración').invoke()
                self.assertIn('+ Carpeta',error.call_args.args[1])
                with patch.object(arcade.fd,'askdirectory',return_value=self.old['save']):
                    control('+ Carpeta').invoke()
                control('En esta PC + Google Drive').invoke()
                control('Guardar configuración').invoke()
                self.assertIn('Drive sin conectar',error.call_args.args[1])
                self.assertFalse(self.saved)
                self.assertFalse((self.home/'.partidas-cache').exists())
                control('En esta PC').invoke()
                control('Guardar configuración').invoke()
        self.run_editor({},edit)
        self.assertNotIn('account',self.saved[0])
        self.assertTrue(Path(self.saved[0]['cloud']).is_dir())

    def test_preserve_existing_and_cancel(self):
        for extra,mode in [({},'En esta PC'),({'mirror':str(self.home/'mirror')},'Carpeta sincronizada (avanzado)'),
                           (dict(account='A',key='a'*64,game_key='a'*64,drive_root='chosen'),'En esta PC + Google Drive')]:
            old=dict(self.old,**extra)
            before=old.copy()
            def edit(win,control,widgets):
                self.assertTrue(control(mode).instate(['selected']))
                control('En esta PC + Google Drive').invoke()
                control('En esta PC').invoke()
                control(mode).invoke()
                control('Guardar configuración').invoke()
            self.run_editor(old,lambda w,c,_:(c('En esta PC').invoke(),c('Cancelar').invoke()))
            self.assertEqual(old,before)
            self.assertFalse(self.saved)
            self.run_editor(old,edit)
            result=self.saved.pop()
            for key,value in before.items():self.assertEqual(result[key],value)

    def test_custom_migration_decline_then_accept(self):
        def edit(win,control,widgets):
            control('Opciones avanzadas').invoke()
            field=next(w for w in widgets if type(w) is ttk.Entry and w.get()==self.old['cloud'])
            field.delete(0,'end')
            field.insert(0,str(self.home/'other'))
            with patch.object(arcade.msg,'askyesno',side_effect=[False,True]):
                control('Guardar configuración').invoke()
                self.assertFalse(self.saved)
                control('Guardar configuración').invoke()
        self.run_editor(self.old,edit)
        self.assertEqual(self.saved[0]['cloud'],str(self.home/'other'))
        self.assertNotIn('id',self.saved[0])

    def test_library_destination_locked(self):
        exe=self.home/'Demo.exe'
        exe.touch()
        profile=dict(account='A',game_name='Demo',game_key='a'*64,drive_folder='folderA')
        def edit(win,control,widgets):
            self.assertTrue(control('En esta PC').instate(['disabled']))
            self.assertTrue(control('En esta PC + Google Drive').instate(['selected','disabled']))
            entries=[w for w in widgets if type(w) is ttk.Entry]
            entries[2].insert(0,str(exe))
            with patch.object(arcade.fd,'askdirectory',return_value=self.old['save']):
                control('+ Carpeta').invoke()
            with patch.object(arcade.msg,'askyesno',return_value=True) as confirm:
                control('Guardar configuración').invoke()
                confirm.assert_called_once()
        self.run_editor(profile,edit,(object(),{'permissionId':'A'}))
        self.assertEqual(self.saved[0]['drive_folder'],'folderA')
        self.assertEqual(self.saved[0]['key'],profile['game_key'])
        self.assertIn('linked-',self.saved[0]['cloud'])
