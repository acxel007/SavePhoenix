"""Check the portable layout without building binaries or loading OAuth data."""
import json
import os
import subprocess
import sys
from pathlib import Path
import re
import tempfile
import unittest
from zipfile import ZipFile

from build_windows import portable_build as build
import diagnostico
import metricas
from version_savephoenix import VERSION


class PortableBuild(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = self.root / 'SavePhoenix'
        self.stage.mkdir()

    def test_isolated_stage_startup(self):
        build.stage_resources(self.stage)
        app = self.stage/'app'
        env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                   LOCALAPPDATA=str(self.root), APPDATA=str(self.root))
        script = """
import os, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path.cwd()))
import Partidas, first_use
from recovery_protocol import session
assert Path(session.__file__).resolve() == Path.cwd()/'recovery_protocol'/'session.py'
if sys.platform != 'linux' or not os.environ.get('DISPLAY'):
    sys.exit(0)
import tkinter as tk
from tkinter import ttk
def widgets(parent):
    for w in parent.winfo_children():
        yield w
        yield from widgets(w)
def smoke(root):
    root.update_idletasks()
    assert any(isinstance(w, ttk.Button) and w.winfo_viewable() and
               w['text']==Partidas.tr('Agregar juego') for w in widgets(root))
    root.destroy()
with patch.object(first_use,'pending',return_value=(False,False)), patch.object(
        Partidas,'monitor_supported',return_value=False), patch('socket.socket.connect',
        side_effect=AssertionError), patch('nube.connect',side_effect=AssertionError), patch.object(
        tk.Tk,'mainloop',autospec=True,side_effect=smoke) as loop:
    Partidas.main()
    loop.assert_called_once()
"""
        subprocess.run([sys.executable, '-I', '-B', '-c', script], cwd=app,
                       env=env, check=True, timeout=15)

    def test_standard_resources_and_guides(self):
        self.assertEqual(VERSION, 'Beta privada - Rescate 01')
        build.stage_resources(self.stage)
        archive = build.write_portable(self.stage, self.root)
        self.assertEqual(archive.name, 'SavePhoenix-BetaPrivada-Rescate01-Windows-x64.zip')
        self.assertEqual((self.root/'SHA256SUMS.txt').read_text().strip(),
                         f'{build.hash_file(archive)}  {archive.name}')
        with ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            z.extractall(self.root/'extracted')
        tree = self.root/'extracted'/'SavePhoenix'
        app = tree/'app'
        self.assertEqual({p.name for p in app.iterdir()}, set(build.APP)|{'boot_savephoenix.py','recovery_protocol'})
        package = app/'recovery_protocol'
        source = build.SOURCE/package.name
        expected = {name+'.py' for name in build.RECOVERY}
        self.assertEqual(expected, {p.name for p in source.glob('*.py')})
        self.assertEqual({p.name for p in package.iterdir()}, expected|{'__init__.py'})
        self.assertEqual((package/'__init__.py').read_bytes(), b'')
        for name in expected:
            self.assertEqual((package/name).read_bytes(), (source/name).read_bytes())
        modules = {p.name for p in build.SOURCE.glob('*.py') if not p.name.startswith('test_')}
        self.assertEqual(modules - {'Demo.py','prueba.py'}, set(build.APP)-{'mensajes.json'})
        catalog = json.loads((app/'mensajes.json').read_text(encoding='utf-8'))
        self.assertTrue(catalog)
        # Spanish keys carry the source text. All six translations ship together.
        for key, translations in catalog.items():
            self.assertEqual(set(translations), {'en', 'pt', 'fr', 'de', 'zh-CN', 'ja'}, key)
        self.assertEqual((app/'version_savephoenix.py').read_bytes(),
                         (build.SOURCE/'version_savephoenix.py').read_bytes())
        self.assertEqual(metricas.VERSION, VERSION)
        self.assertIn(VERSION, diagnostico.report_text(VERSION))
        guides = tree/'Guías'
        for name in ('README.md','README.en.md','README.pt.md','LEEME.txt','build_windows/README.md',
                     'docs/GUIA.md','docs/GUIDE.en.md','docs/GUIDE.fr.md','docs/GUIDE.de.md', 'docs/GUIDE.zh-CN.md', 'docs/GUIDE.ja.md','docs/PRUEBA-RAPIDA.md','docs/PRUEBAS.md'):
            text = (guides/name).read_text(encoding='utf-8')
            self.assertIn(VERSION, text.splitlines()[0])
            if 'README' in name or 'RAPIDA' in name:
                self.assertIn(archive.name, text)
        quick = (guides/'docs/PRUEBA-RAPIDA.md').read_text(encoding='utf-8')
        self.assertIn(f"$lineas[1] -cne 'Version: {VERSION}'", quick)
        self.assertIn('$hora -lt $inicio -or $hora -gt $fin', quick)
        kits = guides/'docs'/'voluntarios'
        self.assertEqual({p.name for p in kits.iterdir()}, {'TESTERS-PRIVADOS.md','TESTERS-PRIVADOS.en.md'})
        for suffix in ('', '.en'):
            relative = f'docs/voluntarios/TESTERS-PRIVADOS{suffix}.md'
            self.assertEqual((guides/relative).read_bytes(), (build.SOURCE/relative).read_bytes())
            self.assertIn(VERSION, (guides/relative).read_text(encoding='utf-8').splitlines()[0])
            self.assertIn(f']({relative})', (guides/f'README{suffix}.md').read_text(encoding='utf-8'))
        intro = (tree/'ABRIR.txt').read_text(encoding='utf-8')
        self.assertIn(VERSION, intro)
        for language in ("Español", "English", "Português (Brasil)", "Français", "Deutsch", "简体中文", "日本語"):
            self.assertIn(language, intro)
        self.assertNotIn('PRUEBA AUTORIZADA', intro)
        for source in (build.SOURCE/'docs').iterdir():
            if source.suffix in ('.md', '.png'):
                self.assertEqual((guides/'docs'/source.name).read_bytes(), source.read_bytes(), source.name)
        for page in guides.rglob('*.md'):
            for link in re.findall(r'\]\(([^)]+)\)',page.read_text(encoding='utf-8')):
                path = link.split('#')[0]
                if '://' not in path and path.lower().endswith(('.md','.png','.txt')):
                    target = (page.parent/path).resolve()
                    self.assertTrue(target.is_relative_to(tree) and target.is_file(), (page.name,link))

    def test_private_variant_requires_explicit_selection(self):
        self.assertEqual(build.portable_name(True),
                         'SavePhoenix-BetaPrivada-Rescate01-Google-Test-Windows-x64.zip')
        build.stage_resources(self.stage, desktop=b'fixture')
        self.assertIn('PRUEBA AUTORIZADA', (self.stage/'ABRIR.txt').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            build.write_portable(self.stage, self.root)
        self.assertFalse(list(self.root.glob('*.zip')))

    def test_normal_rejects_unexpected_private_files_before_writing(self):
        build.stage_resources(self.stage)
        for name in ('credentials.json','credentials.desktop.json','client_secret_demo.json',
                     'token.json','settings.sqlite3','profile.db','.partidas-pg.json','demo.pyc'):
            with self.subTest(name=name):
                path = self.stage/'app'/name
                path.touch()
                with self.assertRaises(ValueError):
                    build.write_portable(self.stage, self.root)
                path.unlink()
        (self.stage/'app'/'__pycache__').mkdir()
        with self.assertRaises(ValueError):
            build.write_portable(self.stage,self.root)
        self.assertFalse(list(self.root.glob('*.zip')))
