import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nube


class Response:
    def __init__(self, *, json=None, data=b'', cutoff=False, status=200, headers=None):
        self.payload = json
        self.data = data
        self.cutoff = cutoff
        self.status_code = status
        self.headers = headers or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload

    def iter_content(self, chunk_size):
        for start in range(0, len(self.data), chunk_size):
            yield self.data[start:start + chunk_size]
            if self.cutoff:
                raise OSError('disconnected')

    def close(self):
        pass


class Drive:
    def __init__(self):
        self.snapshots = {}
        self.fail_download = False
        self.fail_upload_reply = False
        self.downloads = self.uploads = 0
        self.pending = bytearray()
        self.pending_name = None
        self.chunks = 0

    def post(self, url, params, data, headers, timeout, allow_redirects=True):
        import json
        self.uploads += 1
        if params['uploadType'] == 'resumable':
            self.pending.clear()
            self.pending_name = json.loads(data)['name']
            return Response(headers={'Location': nube.UPLOAD + '?upload_id=test'})
        declared = int(headers['Content-Length'])
        raw = data.read()
        assert len(raw) == declared
        mark = ('--' + headers['Content-Type'].split('boundary=', 1)[1]).encode()
        import json
        _, meta, media, _ = raw.split(mark)
        name = json.loads(meta.split(b'\r\n\r\n', 1)[1])['name']
        blob = media.split(b'\r\n\r\n', 1)[1][:-2]
        self.snapshots[name] = blob
        if self.fail_upload_reply:
            raise OSError('acknowledgement lost')
        return Response(json={'md5Checksum': hashlib.md5(blob).hexdigest()})

    def put(self, url, data, headers, timeout, allow_redirects=True):
        import re
        start, end, total = map(int, re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', headers['Content-Range']).groups())
        assert start == len(self.pending)
        assert len(data) == end - start + 1
        assert not allow_redirects
        self.chunks += 1
        self.pending.extend(data)
        if len(self.pending) != total:
            return Response(status=308, headers={'Range': f'bytes=0-{end}'})
        blob = bytes(self.pending)
        self.snapshots[self.pending_name] = blob
        if self.fail_upload_reply:
            raise OSError('acknowledgement lost')
        return Response(status=201, json={'md5Checksum': hashlib.md5(blob).hexdigest()})

    def get(self, url, params, timeout, stream=False):
        if params.get('alt') == 'media':
            self.downloads += 1
            assert stream
            blob = self.snapshots[url.rsplit('/', 1)[1]]
            return Response(data=blob, cutoff=self.fail_download)
        names = sorted(self.snapshots)
        names = names[1:] if params.get('pageToken') else names[:1]
        rows = [{'id': name, 'name': name, 'md5Checksum': hashlib.md5(self.snapshots[name]).hexdigest()}
                for name in names]
        payload = {'files': rows}
        if len(self.snapshots) > 1 and not params.get('pageToken'):
            payload['nextPageToken'] = 'next'
        return Response(json=payload)


class DriveTests(unittest.TestCase):
    version = 'PG-20261218-050000-012345abcd.zip'
    second = 'PG-20261218-050001-012345abcd.zip'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = {'account': 'one', 'key': 'a' * 64, 'cloud': str(self.root)}
        self.drive = Drive()
        self.conn = self.drive, {'permissionId': 'one'}

    def test_upload_stream_and_retry_without_duplicate(self):
        data = os.urandom(6 * nube.CHUNK)
        src = self.root / self.version
        src.write_bytes(data)
        self.drive.fail_upload_reply = True
        with self.assertRaises(OSError):
            nube.sync(self.conn, self.profile)
        self.assertEqual(src.read_bytes(), data)
        self.drive.fail_upload_reply = False
        nube.sync(self.conn, self.profile)
        self.assertEqual(self.drive.uploads, 1)
        self.assertEqual(self.drive.chunks, 2)
        self.assertEqual(self.drive.snapshots[self.version], data)

    def test_guard_after_transfer_before_publication(self):
        self.drive.snapshots[self.version]=b'copy'
        def guard():
            if self.drive.downloads:raise ValueError('pending')
        with self.assertRaisesRegex(ValueError,'pending'):
            nube.sync(self.conn,self.profile,guard)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_interrupted_download_does_not_create_snapshot(self):
        data = b'a' * (nube.CHUNK + 11)
        self.drive.snapshots[self.version] = data
        self.drive.fail_download = True
        with self.assertRaises(OSError):
            nube.sync(self.conn, self.profile)
        self.assertEqual(list(self.root.iterdir()), [])
        self.drive.fail_download = False
        self.drive.snapshots[self.second] = b'otra copia'
        nube.sync(self.conn, self.profile)
        self.assertEqual((self.root / self.version).read_bytes(), data)
        self.assertEqual((self.root / self.second).read_bytes(), b'otra copia')

    def test_different_local_copy_and_wrong_account_do_not_write(self):
        src = self.root / self.version
        src.write_bytes(b'version local')
        self.drive.snapshots[self.version] = b'version remota'
        with self.assertRaises(ValueError):
            nube.sync(self.conn, self.profile)
        with self.assertRaises(ValueError):
            nube.sync((self.drive, {'permissionId': 'other'}), self.profile)
        self.assertEqual(src.read_bytes(), b'version local')
        self.assertEqual(self.drive.uploads + self.drive.downloads, 0)

    def test_credentials_from_user_folder_are_preferred(self):
        user = self.root / 'SavePhoenix'
        user.mkdir()
        credentials = user / 'credentials.json'
        credentials.write_text('{}')
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.root)}):
            self.assertEqual(nube.credentials_path(), credentials)


if __name__ == '__main__':
    unittest.main()
