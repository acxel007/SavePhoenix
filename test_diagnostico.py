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
            self.assertEqual(diag.export_report(target, '08', 'Comentario voluntario', [photo]), target)
            with ZipFile(target) as z:
                self.assertEqual(z.namelist(), ['diagnostico.txt', 'foto-01.png'])
                self.assertEqual(z.read('foto-01.png'), PIXEL)
                report = z.read('diagnostico.txt').decode()
                self.assertIn('Comentario voluntario', report)
                self.assertIn('conflicto: 1', report)
                self.assertNotIn(photo.name, report)
            with self.assertRaises(FileExistsError):
                diag.export_report(target, '08')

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

    def test_email_draft_never_encodes_path_or_injected_headers(self):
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
