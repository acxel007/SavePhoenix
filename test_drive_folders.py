import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

import drive_folders as folders
import nube


class Reply:
    def __init__(self, value=None, blob=b''):
        self.value = value
        self.blob = blob

    def close(self):
        pass

    def raise_for_status(self):
        pass

    def json(self):
        return self.value

    def iter_content(self, chunk_size):
        for i in range(0, len(self.blob), chunk_size):
            yield self.blob[i:i + chunk_size]


class Drive:
    """In-memory stand-in for Drive's parent, property, page and byte contracts."""

    def __init__(self):
        self.entries = {}
        self.payloads = {}
        self.calls = []

    def folder(self, id_, name, parent=None, props=None, writable=True):
        row = dict(id=id_, name=name, mimeType=folders.FOLDER, trashed=False,
                   parents=[parent] if parent else [], appProperties=props or {},
                   capabilities={'canAddChildren': writable})
        self.entries[id_] = row
        return row

    def get(self, url, params, timeout, stream=False):
        self.calls.append(('get', url, params))
        if url != folders.FILES:
            tag = url.rsplit('/', 1)[-1]
            return Reply(blob=self.payloads[tag]) if params.get('alt') == 'media' else Reply(self.entries[tag])
        q = params['q']
        rows = [r for r in self.entries.values() if not r.get('trashed')]
        if folders.FOLDER in q:
            rows = [r for r in rows if r.get('mimeType') == folders.FOLDER]
        parent = re.search(r"'([^']+)' in parents", q)
        if parent:
            rows = [r for r in rows if parent[1] in r.get('parents', [])]
        prop = re.search(r"key ?= ?'([^']+)' and value ?= ?'([^']+)'", q)
        if prop:
            rows = [r for r in rows if r.get('appProperties', {}).get(prop[1]) == prop[2]]
        # Small pages deliberately exercise pagination and filtering.
        offset = int(params.get('pageToken', 0))
        value = {'files': rows[offset:offset + 2]}
        if offset + 2 < len(rows):
            value['nextPageToken'] = str(offset + 2)
        return Reply(value)

    def post(self, url, params, timeout, json=None, data=None, headers=None):
        self.calls.append(('post', url, params))
        tag = 'created_' + str(len(self.entries))
        if url == folders.FILES:
            return Reply(self.folder(tag, json['name'], next(iter(json.get('parents', [])), None),
                                     props=json['appProperties']))
        if url != nube.UPLOAD or params['uploadType'] != 'multipart':
            raise AssertionError(url)
        boundary = ('--' + headers['Content-Type'].split('boundary=', 1)[1]).encode()
        _, meta, media, _ = data.read().split(boundary)
        meta = self._json(meta.split(b'\r\n\r\n', 1)[1])
        blob = media.split(b'\r\n\r\n', 1)[1][:-2]
        return Reply(self.archive(tag, meta['name'], blob, meta['appProperties']['pg'],
                                  next(iter(meta.get('parents', [])), None)))

    @staticmethod
    def _json(data):
        return json.loads(data)

    def archive(self, id_, name, blob, key, parent=None):
        row = dict(id=id_, name=name, mimeType='application/zip', trashed=False,
                   md5Checksum=hashlib.md5(blob).hexdigest(), appProperties={'pg': key},
                   parents=[parent] if parent else [])
        self.entries[id_] = row
        self.payloads[id_] = blob
        return row


class FolderTests(unittest.TestCase):
    KEY = 'a' * 64
    SLOT = 'PG-20261218-061500-012345abcd.zip'
    LEGACY = 'PG-20261218-061800-012345abcd.zip'

    def setUp(self):
        self.drive = Drive()
        self.drive.folder('chosen', 'Mis partidas')
        self.drive.folder('other', 'Otra carpeta')
        self.conn = self.drive, {'permissionId': 'testAccount'}

    def test_only_app_visible_writable_roots_and_created_folders(self):
        self.drive.folder('read_only', 'Solo lectura', writable=False)
        child = folders.ensure_game_folder(self.conn, 'chosen', self.KEY, 'Juego')
        root = folders.create_root(self.conn, 'Accesible', parent_id='other')
        ids = {row['id'] for row in folders.list_folders(self.conn)}
        self.assertEqual(ids, {'chosen', 'other', root['id']})
        self.assertNotIn(child['id'], ids)
        self.assertEqual(self.drive.entries[root['id']]['parents'], ['other'])

    def test_two_devices_and_renaming_find_same_folder_under_same_root(self):
        first = folders.ensure_game_folder(self.conn, 'chosen', self.KEY, 'Juego')
        second = folders.ensure_game_folder(self.conn, 'chosen', self.KEY, 'Nombre en otro idioma')
        elsewhere = folders.ensure_game_folder(self.conn, 'other', self.KEY, 'Juego')
        self.assertEqual(first, second)
        self.assertNotEqual(first['id'], elsewhere['id'])
        self.assertEqual(self.drive.entries[first['id']]['parents'], ['chosen'])

    def test_duplicate_game_folders_stop_without_modifying_drive(self):
        game = folders.ensure_game_folder(self.conn, 'chosen', self.KEY, 'Juego')
        props = self.drive.entries[game['id']]['appProperties'].copy()
        self.drive.folder('duplicate', 'Duplicado', 'chosen', props)
        with self.assertRaises(ValueError):
            folders.ensure_game_folder(self.conn, 'chosen', self.KEY, 'Juego')
        self.assertEqual(len(self.drive.entries), 4)

    def test_selected_root_roundtrip_does_not_import_legacy_or_other_parents(self):
        self.drive.archive('flat', self.LEGACY, b'legacy only', self.KEY)
        self.drive.archive('other_file', self.LEGACY, b'other root', self.KEY, 'other')
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            profile = dict(drive_root='chosen', account='testAccount', key=self.KEY,
                           game_name='Juego', cloud=first)
            (Path(first) / self.SLOT).write_bytes(b'local backup')
            remote = folders.sync(self.conn, profile)
            folders.sync(self.conn, profile | {'cloud': second})
            folders.sync(self.conn, profile)
            self.assertEqual((Path(second) / self.SLOT).read_bytes(), b'local backup')
            self.assertFalse((Path(first) / self.LEGACY).exists())
            self.assertFalse((Path(second) / self.LEGACY).exists())
            archive = [r for r in self.drive.entries.values() if r['name'] == self.SLOT]
            self.assertEqual(len(archive), 1)
            self.assertEqual(archive[0]['parents'], [remote['id']])

    def test_wrong_account_requires_no_network(self):
        with self.assertRaises(ValueError):
            folders.sync(self.conn, {'account': 'different'})
        self.assertEqual(self.drive.calls, [])


if __name__ == '__main__':
    unittest.main()
