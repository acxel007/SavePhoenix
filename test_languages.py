import ast
import os
import string
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import tkinter as tk
from tkinter import ttk, simpledialog, filedialog, messagebox

import idiomas
import Partidas

class Languages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for ctx in (patch.object(idiomas, 'settings', self.home/'.savephoenix-lang'),
                    patch.object(idiomas, 'current', 'es'),
                    patch.object(Path, 'home', return_value=self.home),
                    patch.dict(os.environ,LOCALAPPDATA=str(self.home))):
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_catalog(self):
        used = set()
        for name in ['Partidas.py', 'first_use.py', 'Demo.py', 'arcade.py', 'intercambio.py', 'ubicaciones.py', 'nube.py', 'drive_folders.py', 'report_ui.py', 'metricas.py', 'diagnostico.py']:
            tree = ast.parse(Path(__file__).with_name(name).read_text(encoding='utf-8'))
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and getattr(n.func, 'id', '') in ('transfer_action','hint'):
                    if len(n.args)>1 and isinstance(n.args[1],ast.Constant) and n.args[1].value:
                        used.add(n.args[1].value)
                if isinstance(n, ast.Call) and getattr(n.func, 'id', '') in ('tr','label','option','button'):
                    if n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value:
                        used.add(n.args[0].value)
        self.assertEqual(used, set(idiomas.catalog))
        def fields(s):
            return sorted((k,fmt,conv) for _,k,fmt,conv in string.Formatter().parse(s) if k is not None)
        for key, values in idiomas.catalog.items():
            self.assertEqual(set(values), {'en','pt','fr','de','zh-CN','ja'})
            for text in values.values():
                self.assertTrue(text.strip())
                self.assertEqual(fields(key),fields(text))
                self.assertEqual(key.count('\n'),text.count('\n'))

    def test_japanese_locale_and_report(self):
        import diagnostico
        with patch.object(idiomas,'os') as system, patch('idiomas.locale.getlocale') as locale:
            system.name='posix'
            for value in ('ja','ja_JP','ja-JP'):
                locale.return_value=(value,'UTF-8')
                self.assertEqual(idiomas.detect(),'ja')
            system.name='nt'
            with patch('ctypes.windll',create=True) as api:
                api.kernel32.GetUserDefaultUILanguage.return_value=0x0411
                self.assertEqual(idiomas.detect(),'ja')
        idiomas.select('ja')
        self.assertEqual(idiomas.detect(),'ja')
        self.assertEqual(idiomas.names['ja'],'日本語')
        report=diagnostico.report_text('Demo','テスト')
        self.assertIn('ユーザーコメント：',report)
        self.assertIn('ローカル診断',report)

    def test_chinese_locale_and_report(self):
        import diagnostico
        with patch.object(idiomas,'os') as system, patch('idiomas.locale.getlocale') as locale:
            system.name='posix'
            for value in ('zh_CN','zh-CN','zh_Hans_CN','zh_SG'):
                locale.return_value=(value,'UTF-8')
                self.assertEqual(idiomas.detect(),'zh-CN')
            locale.return_value=('zh_TW','UTF-8')
            self.assertEqual(idiomas.detect(),'es')
            system.name='nt'
            with patch('ctypes.windll',create=True) as api:
                api.kernel32.GetUserDefaultUILanguage.return_value=0x0804
                self.assertEqual(idiomas.detect(),'zh-CN')
        idiomas.select('zh-CN')
        self.assertEqual(idiomas.detect(),'zh-CN')
        self.assertIn('用户留言：',diagnostico.report_text('Demo','测试'))
        self.assertIn('本地诊断',diagnostico.report_text('Demo','测试'))

    def test_french_locale_and_fallback(self):
        with patch.object(idiomas, 'os') as system, patch('idiomas.locale.getlocale') as locale:
            system.name='posix'
            for value in ('fr_FR','fr-FR'):
                locale.return_value=(value,'UTF-8')
                self.assertEqual(idiomas.detect(),'fr')
            locale.return_value=('zz_ZZ','UTF-8')
            self.assertEqual(idiomas.detect(),'es')
            system.name='nt'
            with patch('ctypes.windll',create=True) as api:
                api.kernel32.GetUserDefaultUILanguage.return_value=0x040c
                self.assertEqual(idiomas.detect(),'fr')
                idiomas.settings.write_text('pt')
                self.assertEqual(idiomas.detect(),'pt')
        with patch.object(idiomas,'current','fr'):
            self.assertEqual(idiomas.tr('Unknown'),'Unknown')

    def test_french_report(self):
        import diagnostico
        from urllib.parse import urlsplit, parse_qs
        with patch.object(idiomas,'current','fr'):
            report=diagnostico.report_text('Demo','Essai')
            self.assertIn('Diagnostic local',report)
            self.assertIn('Commentaire de l’utilisateur :',report)
            draft=diagnostico.draft_email('demo@example.invalid','Demo')
            self.assertIn('joindre le ZIP manuellement',parse_qs(urlsplit(draft).query)['body'][0])

    def test_german_locale_and_fallback(self):
        with patch.object(idiomas, 'os') as system, patch('idiomas.locale.getlocale') as locale:
            system.name='posix'
            for value in ('de_DE','de-DE'):
                locale.return_value=(value,'UTF-8')
                self.assertEqual(idiomas.detect(),'de')
            locale.return_value=('zz_ZZ','UTF-8')
            self.assertEqual(idiomas.detect(),'es')
            system.name='nt'
            with patch('ctypes.windll',create=True) as api:
                api.kernel32.GetUserDefaultUILanguage.return_value=0x0407
                self.assertEqual(idiomas.detect(),'de')
                idiomas.settings.write_text('pt')
                self.assertEqual(idiomas.detect(),'pt')
        with patch.object(idiomas,'current','de'):
            self.assertEqual(idiomas.tr('Unknown'),'Unknown')

    def test_german_report(self):
        import diagnostico
        from urllib.parse import urlsplit, parse_qs
        with patch.object(idiomas,'current','de'):
            report=diagnostico.report_text('Demo','Essai')
            self.assertIn('Lokale Diagnose',report)
            self.assertIn('Dein Kommentar:',report)
            draft=diagnostico.draft_email('demo@example.invalid','Demo')
            self.assertIn('manuell anhängen',parse_qs(urlsplit(draft).query)['body'][0])

    def test_preferences(self):
        idiomas.settings.write_bytes(b'\xff')
        self.assertIn(idiomas.detect(), idiomas.names)
        for code in idiomas.names:
            idiomas.select(code)
            self.assertEqual(idiomas.detect(),code)
        with self.assertRaises(ValueError):
            idiomas.select('unknown')

    def test_switch_and_restore(self):
        buttons = {}
        def button(*args, **kw):
            widget = MagicMock()
            buttons[kw['text']] = widget,kw['command']
            return widget
        language, pick, history = MagicMock(),MagicMock(),MagicMock()
        pick.get.return_value='Pokémon Æ'
        history.curselection.return_value=(0,)
        save = self.home/'Jogo ñ'
        copies = self.home/'Backups'
        save.mkdir()
        copies.mkdir()
        slot = save/'slot.sav'
        slot.write_bytes(b'original')
        with patch.multiple(tk,Tk=MagicMock(),Listbox=MagicMock(return_value=history),
                            BooleanVar=lambda value=False:MagicMock(get=lambda:value)), \
             patch.multiple(ttk,Frame=MagicMock(),Label=MagicMock(),Scrollbar=MagicMock(),
                            Button=button,Checkbutton=button,Combobox=MagicMock(return_value=language)), \
             patch.object(simpledialog,'askstring',return_value=pick.get()), \
             patch.object(filedialog,'askdirectory',side_effect=[str(save),str(copies)]), \
             patch.object(messagebox,'askokcancel',return_value=True), \
             patch.object(messagebox,'showerror',side_effect=AssertionError), \
             patch.object(messagebox,'askyesno',return_value=True) as confirm:
            with patch('arcade.GameLibrary',return_value=pick), patch('arcade.shell'):
                with patch('first_use.pending', return_value=(False, False)):
                    Partidas.main()
            def add_game(parent,name,g,conn,accept,*args):
                accept(pick.get(),dict(save=str(save),cloud=str(copies)))
            with patch('arcade.editor',side_effect=add_game):
                buttons['Agregar'][1]()
            buttons['Respaldar ahora'][1]()
            import time
            deadline=time.monotonic()+3
            while tk.Tk.return_value.after.call_args.args[1].__name__=='poll':
                calls=tk.Tk.return_value.after.call_count
                self.assertLess(time.monotonic(),deadline)
                time.sleep(.005)
                tk.Tk.return_value.after.call_args.args[1]()
                if tk.Tk.return_value.after.call_count==calls:break
            switch = language.bind.call_args.args[1]
            for index,code in enumerate(idiomas.names):
                language.current.return_value=index
                switch(None)
                # This test uses a mocked Tk loop. Dispatch the real reader's poll.
                import time
                deadline=time.monotonic()+3
                while history.loading and time.monotonic()<deadline:
                    time.sleep(.005)
                    poll=next(call.args[1] for call in reversed(tk.Tk.return_value.after.call_args_list) if call.args[1].__name__=='poll_inventory')
                    self.assertEqual(poll.__name__,'poll_inventory')
                    poll()
                self.assertFalse(history.loading)
                self.assertEqual(idiomas.current,code)
                buttons['Respaldar ahora'][0].config.assert_called_with(text=idiomas.tr('Respaldar ahora'))
                slot.write_bytes(b'changed')
                buttons['Restaurar versión seleccionada'][1]()
                self.assertIn(str(save),confirm.call_args.args[1])
                self.assertIn('.zip',confirm.call_args.args[1])
                self.assertEqual(slot.read_bytes(),b'original')
            self.assertEqual(len(list(copies.glob('*.zip'))),1)

if __name__=='__main__':
    unittest.main()
