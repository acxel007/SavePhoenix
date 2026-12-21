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

    def test_advanced_search_preserves_manual_fields(self):
        def edit(win,control,widgets):
            title,_,exe=[w for w in widgets if type(w) is ttk.Entry][:3]
            title.insert(0,'Manual')
            exe.insert(0,'manual.exe')
            with patch.object(arcade.fd,'askdirectory',return_value=self.old['save']):
                control('+ Carpeta').invoke()
            box=next(w for w in widgets if isinstance(w,tk.Listbox))
            before=box.get(0,'end')
            with (patch.object(arcade,'suggestions',return_value={'Other':(str(self.home/'other'),'other.exe')}) as scan,
                  patch.object(win,'wait_window',side_effect=lambda pane:control(next(actions)).invoke())):
                actions=iter(['Explorar carpetas locales y Steam (avanzado)','Usar sugerencia'])
                control('Buscar partidas conocidas').invoke()
                scan.assert_called_once()
            self.assertEqual((title.get(),exe.get(),box.get(0,'end')),('Manual','manual.exe',before))
        self.run_editor({},edit)
        self.assertFalse(self.saved)

    def test_empty_source_and_disconnected(self):
        def edit(win,control,widgets):
            next(w for w in widgets if type(w) is ttk.Entry).insert(0,'Demo')
            self.assertTrue(control('Solo en esta PC').instate(['selected']))
            self.assertTrue(any(isinstance(w,ttk.Label) and '· Opcional' in w.cget('text') for w in widgets))
            with patch.object(arcade.msg,'showerror') as error:
                control('Guardar configuración').invoke()
                self.assertIn('+ Carpeta',error.call_args.args[1])
                with patch.object(arcade.fd,'askdirectory',return_value=self.old['save']):
                    control('+ Carpeta').invoke()
                control('Sincronizar copias').invoke()
                control('Guardar configuración').invoke()
                self.assertIn('Drive sin conectar',error.call_args.args[1])
                self.assertFalse(self.saved)
                self.assertFalse((self.home/'.partidas-cache').exists())
                control('Solo en esta PC').invoke()
                control('Guardar configuración').invoke()
        self.run_editor({},edit)
        self.assertNotIn('account',self.saved[0])
        self.assertTrue(Path(self.saved[0]['cloud']).is_dir())

    def test_preserve_existing_and_cancel(self):
        for extra,mode in [({},'Solo en esta PC'),({'mirror':str(self.home/'mirror')},'Carpeta sincronizada (avanzado)'),
                           (dict(account='A',key='a'*64,game_key='a'*64,drive_root='chosen'),'En esta PC + Google Drive')]:
            old=dict(self.old,**extra)
            before=old.copy()
            def edit(win,control,widgets):
                self.assertTrue(control(mode).instate(['selected']))
                self.assertEqual(control('Sincronizar copias').instate(['selected']),bool(extra))
                self.assertEqual(next(w for w in widgets if type(w) is ttk.Combobox).current(),0)
                control('Sincronizar copias').invoke()
                control('Solo en esta PC').invoke()
                if extra:control('Sincronizar copias').invoke()
                control(mode).invoke()
                control('Guardar configuración').invoke()
            self.run_editor(old,lambda w,c,_:(c('Solo en esta PC').invoke(),c('Cancelar').invoke()))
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
            self.assertTrue(control('Solo en esta PC').instate(['disabled']))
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

    def test_auto_local_and_synchronized(self):
        exe=self.home/'Game.exe'
        exe.touch()
        for mirror in (False,True):
            old=dict(self.old,exe=str(exe))
            if mirror:old['mirror']=str(self.home/'mirror')
            def edit(win,control,widgets):
                timing=next(w for w in widgets if type(w) is ttk.Combobox)
                timing.current(1)
                timing.event_generate('<<ComboboxSelected>>')
                self.assertTrue(any(isinstance(w,ttk.Label) and '· Requerido' in w.cget('text') for w in widgets))
                win.update_idletasks()
                self.assertTrue(control('Sincronizar copias' if mirror else 'Solo en esta PC').instate(['selected']))
                control('Guardar configuración').invoke()
            self.run_editor(old,edit)
            saved=self.saved.pop()
            self.assertTrue(saved['observe'] and saved['on_exit'])
            self.assertEqual(saved.get('mirror'),old.get('mirror'))

    def test_pending_and_declined_sync_change(self):
        old=dict(self.old,mirror=str(self.home/'mirror'),pending_upload=True)
        def edit(win,control,widgets):
            control('Solo en esta PC').invoke()
            with patch.object(arcade.msg,'showerror') as error, patch.object(arcade.msg,'askyesno',return_value=False) as confirm:
                control('Guardar configuración').invoke()
                self.assertFalse(self.saved)
                if old['pending_upload']:error.assert_called_once()
                else:confirm.assert_called_once()
        self.run_editor(old,edit)
        self.assertTrue(old['pending_upload'])
        old['pending_upload']=False
        self.run_editor(old,edit)
        self.assertEqual(old['id'],'old')
