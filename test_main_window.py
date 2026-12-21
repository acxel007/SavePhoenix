"""Run on a real Tk display at both 1024x576 and 1280x800."""
import gc
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import idiomas
import Partidas
from perfil_db import ProfileDB


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class MainWindow(unittest.TestCase):
    def test_backup_footer_and_window_modes(self):
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        save,cache=home/'demo',home/'history'
        save.mkdir()
        cache.mkdir()
        (save/'level.txt').write_text('level 1')
        width,height=root.winfo_screenwidth(),root.winfo_screenheight()

        def settle():
            end=time.monotonic()+.18
            while time.monotonic()<end:
                root.update()
                time.sleep(.01)

        def visible(w):
            self.assertTrue(w.winfo_viewable(),str(w))
            x,y=w.winfo_rootx(),w.winfo_rooty()
            self.assertGreaterEqual(min(x,y),0)
            self.assertLessEqual(x+w.winfo_width(),width)
            self.assertLessEqual(y+w.winfo_height(),height)
            self.assertGreaterEqual(w.winfo_height(),w.winfo_reqheight())
            self.assertEqual(root.winfo_containing(x+w.winfo_width()//2,y+w.winfo_height()//2),w)

        with (patch.dict(os.environ,LOCALAPPDATA=tmp.name,HOME=tmp.name),
              patch.object(Path,'home',return_value=home),
              patch.object(idiomas,'current','es'),patch.object(idiomas,'settings',home/'language'),
              patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=home/'absent'),
              patch.object(Partidas,'monitor_supported',return_value=False),
              patch('tkinter.messagebox.askokcancel',return_value=True),
              patch('tkinter.messagebox.showerror') as error):
            ProfileDB().save_games({'Demo':dict(save=str(save),cloud=str(cache),mode='manual',on_exit=False)})
            Partidas.main()
            settle()
            controls={w.cget('text'):w for w in descendants(root) if isinstance(w,ttk.Button)}
            language=next(w for w in descendants(root) if isinstance(w,ttk.Combobox)
                          and tuple(w.cget('values'))==tuple(idiomas.names.values()))
            for index,code in enumerate(idiomas.names):
                language.current(index)
                language.event_generate('<<ComboboxSelected>>')
                settle()
                self.assertEqual(idiomas.current,code)
                controls['Respaldar ahora'].invoke()
                status=next(w for w in descendants(root) if isinstance(w,ttk.Label)
                            and w.cget('text')==idiomas.tr('Copia local verificada o sin cambios. '))
                for action in (None,'Pantalla completa · F11','Ventana media'):
                    if action:controls[action].invoke()
                    settle()
                    if action=='Pantalla completa · F11':
                        self.assertTrue(root.attributes('-fullscreen'))
                        self.assertEqual((root.winfo_width(),root.winfo_height()),(width,height))
                    else:
                        self.assertEqual(root.winfo_height(),min(690,height-88))
                        self.assertLessEqual(root.winfo_rooty()+root.winfo_height(),height)
                    for label in ('Agregar','Configuración','Respaldar ahora','Restaurar versión seleccionada',
                                  'Importar partida existente','Restaurar importada','Importar respaldo PG (.zip)'):
                        visible(controls[label])
                        self.assertGreaterEqual(controls[label].winfo_width(),controls[label].winfo_reqwidth())
                    history=next(w for w in descendants(root) if isinstance(w,tk.Listbox))
                    self.assertTrue(history.winfo_viewable())
                    self.assertGreaterEqual(history.winfo_height(),40)
                    visible(status)
            self.assertEqual(len(list(cache.glob('PG-*.zip'))),1)
            for code,label,closed in [('fr','Sauvegarder','jeu est fermé'),('de','Jetzt sichern','Spiel beendet'),('zh-CN','立即备份','游戏已退出'),('ja','今すぐバックアップ','ゲームは終了')]:
                language.current(list(idiomas.names).index(code))
                language.event_generate('<<ComboboxSelected>>')
                settle()
                self.assertEqual(idiomas.detect(),code)
                self.assertEqual(controls['Respaldar ahora']['text'],label)
                if code in ('zh-CN','ja'):
                    visible(controls['Restaurar versión seleccionada'])
                    self.assertGreaterEqual(history.winfo_height(),40)
                slot=save/'level.txt'
                slot.write_text('niveau 2')
                with patch('tkinter.messagebox.askyesno',side_effect=[False,True]) as confirm:
                    for expected in ('niveau 2','level 1'):
                        history.selection_set(0)
                        controls['Restaurar versión seleccionada'].invoke()
                        self.assertEqual(slot.read_text(),expected)
                        self.assertEqual(confirm.call_args.kwargs['default'],'no')
                        self.assertIn(closed,confirm.call_args.args[1])
            error.assert_not_called()
