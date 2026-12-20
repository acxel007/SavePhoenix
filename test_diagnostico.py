import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

import diagnostico as diag


PIXEL = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jAo0AAAAASUVORK5CYII=')


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(diag, '_counts', diag.Counter())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_auto_report_accepts_known_status_only(self):
        self.assertTrue(diag.record('subida_pendiente'))
        self.assertTrue(diag.record('subida_pendiente'))
        self.assertFalse(diag.record('Error at C:\\Users\\Private\\secret.sav'))
        self.assertFalse(diag.record(RuntimeError('raw exception details')))
        with patch('diagnostico.platform.system', return_value='Windows'), \
                patch('diagnostico.platform.release', return_value='11-hostname'), \
                patch('diagnostico.platform.version', return_value='10.0.22222'):
            report = diag.report_text('Beta 08')
        self.assertIn('subida_pendiente: 2', report)
        self.assertIn('Windows 11 10.0.22222', report)
        for private in ('secret.sav', 'hostname', 'Private', 'raw exception'):
            self.assertNotIn(private, report)

    def test_local_zip_uses_generic_filenames_and_optional_comment(self):
        diag.record('conflicto')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            photo = root / 'name-with-private-info.png'
            photo.write_bytes(PIXEL)
            target = root / 'diagnostic.zip'
            self.assertEqual(diag.export_report(target, '08', 'Comentario voluntario', [photo], profiles=()), target)
            with ZipFile(target) as z:
                self.assertEqual(z.namelist(), ['diagnostico.txt', 'foto-01.png'])
                self.assertEqual(z.read('foto-01.png'), PIXEL)
                report = z.read('diagnostico.txt').decode()
                self.assertIn('Comentario voluntario', report)
                self.assertIn('conflicto: 1', report)
                self.assertNotIn(photo.name, report)
            with self.assertRaises(FileExistsError):
                diag.export_report(target, '08', profiles=())

    def test_invalid_or_oversize_attachments_do_not_create_zip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / 'actual-text.png'
            bad.write_text('not a photo')
            target = root / 'diagnostic.zip'
            with self.assertRaises(ValueError):
                diag.export_report(target, '08', photos=[bad])
            self.assertFalse(target.exists())
            with self.assertRaises(ValueError):
                diag.export_report(target, '08', photos=[bad] * 4)
            with patch.object(diag, 'MAX_PHOTO_BYTES', 4):
                with self.assertRaises(ValueError):
                    diag.export_report(target, '08', photos=[bad])
            self.assertFalse(target.exists())

    def test_all_reports_respect_profile_boundaries(self):
        with TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)):
            home=Path(tmp)
            save,extra,cache,mirror,external,imports=[home/name for name in
                ('saves','extra','cache','mirror','external','.savephoenix-imports')]
            profiles=[dict(save=str(save),cloud=str(cache),mirror=str(mirror),
                           locations=[dict(path=str(folder),kind='folder') for folder in (save,extra)],
                           external=dict(volume='fake',parts=['external']))]
            forbidden=[save,extra,cache,mirror,external,imports,home/'.partidas-cache']
            for folder in forbidden:
                (folder/'sub').mkdir(parents=True)
            with patch('intercambio.external_folder',return_value=external):
                for minimal in (True,False):
                    for folder in forbidden:
                        for dest in (folder,folder/'sub'):
                            path=dest/'report.zip'
                            with self.subTest(path=path,minimal=minimal),self.assertRaises((OSError,ValueError)):
                                diag.export_report(path,'test',interruption=minimal,profiles=profiles)
                            self.assertFalse(path.exists())
                    for bad in ('https://example.invalid/r.zip','relative.zip',extra/'..'/'new.zip'):
                        with self.assertRaises((OSError,ValueError)):
                            diag.export_report(bad,'test',interruption=minimal,profiles=profiles)
                    path=home/f'local-{minimal}.zip'
                    for unavailable in (None,iter(()),[{}],[dict(save='relative')]):
                        with self.assertRaises(PermissionError):
                            diag.export_report(path,'test',profiles=unavailable,interruption=minimal)
                        self.assertFalse(path.exists())
                    diag.export_report(path,'test',profiles=profiles,interruption=minimal)
                    original=path.read_bytes()
                    with self.assertRaises(FileExistsError):
                        diag.export_report(path,'test',profiles=profiles,interruption=minimal)
                    self.assertEqual(path.read_bytes(),original)
            with patch('intercambio.external_folder',side_effect=OSError):
                with self.assertRaises(OSError):
                    diag.export_reviewed(home/'missing.zip','text',profiles=profiles)
                self.assertFalse((home/'missing.zip').exists())

    def test_redirect_and_directory_alias(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            source=folder/'save'
            source.mkdir()
            target=source/'report.zip'
            # Different spelling/device path but same directory identity.
            alias=folder/'alias'
            original=Path.stat
            with patch.object(Path,'stat',lambda p,*a,**kw: original(source if p==alias else p,*a,**kw)):
                with self.assertRaises(PermissionError):
                    diag.export_reviewed(target,'test',profiles=[dict(save=str(alias))])
                self.assertFalse(target.exists())
            try: alias.symlink_to(source,target_is_directory=True)
            except OSError as exc:self.skipTest(str(exc))
            for minimal in (True,False):
                with self.assertRaises((OSError,ValueError)):
                    diag.export_report(alias/'report.zip','test',profiles=(),interruption=minimal)
                self.assertFalse(target.exists())

    def test_email_draft_never_encodes_path_or_injected_headers(self):
        with patch('idiomas.current','en'):
            url = urlsplit(diag.draft_email('name+test@example.com', 'Beta 08'))
        fields = parse_qs(url.query)
        self.assertEqual(url.scheme, 'mailto')
        self.assertEqual(set(fields), {'subject', 'body'})
        self.assertIn('attach the ZIP manually', fields['body'][0])
        for bad in ('outside@example.com?bcc=third@example.com',
                    'outside@example.com\r\nBcc: third@example.com'):
            with self.assertRaises(ValueError):
                diag.draft_email(bad, 'Beta 08')


if __name__ == '__main__':
    unittest.main()
