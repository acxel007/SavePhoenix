import io
import itertools
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import metricas
from tools import feedback_summary as tool


def sample(*attempts):
    session = metricas.Session()
    session.consent(True)
    for op, outcome, seconds in attempts:
        with patch('metricas.time.monotonic', side_effect=[0, seconds]):
            session.start(op)(outcome)
    return session.preview()


class Feedback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / 'PRIVATE.json'
        self.good = sample(('backup', 'ok', 0.4))
        self.path.write_bytes(self.good.encode())

    def run_cli(self, code, *args):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(tool.main(list(map(str, args))), code)
        self.assertNotIn('PRIVATE', out.getvalue())
        return out.getvalue()

    def test_four_exports(self):
        reports = [self.good, sample(('backup', 'ok', 1), ('backup', 'error', 5)),
                   sample(('backup', 'cancel', 30), ('restore', 'ok', 120)),
                   self.good.replace('Preparacion 02', 'Preparacion 01')]
        paths = []
        for i, text in enumerate(reports):
            path = self.root / f'PRIVATE{i}.json'
            path.write_bytes(text.encode())
            paths.append(path)
        es = self.run_cli(0, *paths)
        self.assertIn('Preparacion 01 | Respaldar | intentos = 1', es)
        self.assertIn('Preparacion 02 | Respaldar | intentos = 4', es)
        self.assertIn('Éxito | 2 | 50.0% | 1 | 1 | 0 | 0 | 0', es)
        self.assertIn('Error | 1 | 25.0% | 0 | 0 | 1 | 0 | 0', es)
        self.assertIn('Cancelación | 1 | 25.0% | 0 | 0 | 0 | 1 | 0', es)
        en = self.run_cli(0, '--en', *paths)
        self.assertIn('Restore | attempts = 1', en)
        self.assertIn('Success | 1 | 100.0% | 0 | 0 | 0 | 0 | 1', en)

    def test_duplicate_stop(self):
        other = self.root / 'other.json'
        other.write_text(json.dumps(json.loads(self.good), sort_keys=True))
        self.assertIn('idénticos', self.run_cli(3, self.path, self.path))
        self.assertIn('Identical', self.run_cli(3, '--en', self.path, other))

    def test_limits(self):
        all_rows = sample(*itertools.product(metricas.OPERATIONS, metricas.RESULTS, (0, 1, 5, 30, 120)))
        self.assertEqual(len(tool.parse(all_rows.encode())), 90)
        self.assertEqual(sum(tool.parse(self.good.replace('"count": 1', '"count": 1000').encode()).values()), 1000)
        self.path.write_bytes(self.good.encode().ljust(65536))
        self.run_cli(0, self.path)
        with patch.object(tool, 'open', return_value=open(self.path, 'rb')) as opener:
            # A file swapped after validation must be rejected by identity.
            with opener.return_value:
                other = self.root / 'other.json'
                other.write_text(self.good)
                self.run_cli(2, other)
        self.path.write_bytes(self.good.encode().ljust(65537))
        self.run_cli(2, self.path)

    def test_malformed_batch_never_prints_partial_totals(self):
        obj = json.loads(self.good)
        row = obj['totals'][0]
        bad = [None, [], obj | {'comment': 'PRIVATE'}, obj | {'version': 'PRIVATE'},
               obj | {'version': True}]
        for rows in ([], {}, [None], [row]*2, [row]*91,
                     [row, dict(row, result='cancel', count=1000)]):
            bad.append(dict(obj, totals=rows))
        for field, values in [('count', [0, -1, True, 1.5, '1', 1001, None]),
                              ('operation', ['PRIVATE', {}]), ('result', [False, 'PRIVATE']),
                              ('duration', ['PRIVATE', []]), ('comment', ['PRIVATE'])]:
            bad.extend(dict(obj, totals=[row | {field: v}]) for v in values)
        raw = [json.dumps(doc).encode() for doc in bad]
        raw += [b'\xff', b'{}', b'['*4000+b']'*4000, b'{"totals":[],'+self.good.encode()[1:],
                self.good.replace('"count":', '"count": 1, "count":').encode()]
        other = self.root / 'PRIVATE-other.json'
        for data in raw:
            other.write_bytes(data)
            self.assertEqual(self.run_cli(2, self.path, other), 'Entrada rechazada. Sin totales.\n')

    def test_explicit_local_files(self):
        self.run_cli(2)
        folder = self.root / 'folder.json'
        folder.mkdir()
        for item in (folder, self.root / 'missing.json', 'https://PRIVATE/a.json',
                     r'\\PRIVATE\share\a.json', 'PRIVATE.zip'):
            self.run_cli(2, item)
        fake = SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=1,
                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        self.assertFalse(tool._regular(fake))
        if hasattr(os, 'mkfifo'):
            pipe = self.root / 'pipe.json'
            os.mkfifo(pipe)
            self.run_cli(2, pipe)
        os.link(self.path, self.root / 'hard.json')
        self.run_cli(2, self.path)

    @unittest.skipIf(os.name == 'nt', 'Windows symlinks may require privileges')
    def test_symlinks(self):
        link = self.root / 'link.json'
        link.symlink_to(self.path)
        parent = self.root / 'alias'
        parent.symlink_to(self.root, target_is_directory=True)
        self.run_cli(2, link)
        self.run_cli(2, parent / self.path.name)
