from idiomas import tr
from pathlib import Path
import hashlib
import json
import os
import re
import stat
import tempfile
import diagnostico
from contextlib import closing
from urllib.parse import urlsplit

VERSION = re.compile(r'PG-[0-9]{8}-[0-9]{6}-[a-f0-9]{10}\.zip')
HASH = re.compile(r'[a-f0-9]{32}')
DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.file'
CHUNK = 1024 * 1024
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'


def user_credentials_path():
    return Path(os.getenv('LOCALAPPDATA') or Path.home()) / 'SavePhoenix' / 'credentials.json'


def credentials_path():
    import sys
    home_config = user_credentials_path()
    beside_exe = Path(sys.executable).with_name('credentials.json') if getattr(sys, 'frozen', False) else None
    launcher = os.environ.get('SAVEPHOENIX_PORTABLE_HOME')
    beside_launcher = Path(launcher) / 'credentials.json' if launcher else None
    current = Path(__file__).with_name('credentials.json')
    bundled = Path(__file__).with_name('credentials.desktop.json')
    return next((p for p in (home_config, beside_exe, beside_launcher, current, bundled) if p and p.is_file()), home_config)


CLIENT_LIMIT = 64 * 1024
_ENDPOINTS = {
    'auth_uri': ('https://accounts.google.com/o/oauth2/auth', 'https://accounts.google.com/o/oauth2/v2/auth'),
    'token_uri': ('https://oauth2.googleapis.com/token', 'https://accounts.google.com/o/oauth2/token',
                  'https://www.googleapis.com/oauth2/v3/token', 'https://www.googleapis.com/oauth2/v4/token'),
    'auth_provider_x509_cert_url': ('https://www.googleapis.com/oauth2/v1/certs',),
}


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


def _installed_config(blob):
    try:
        if len(blob) > CLIENT_LIMIT:
            raise ValueError()
        data = json.loads(blob.decode('utf-8-sig'), object_pairs_hook=_unique_fields)
        if not isinstance(data, dict) or data.keys() != {'installed'}:
            raise ValueError()
        installed = data['installed']
        if not isinstance(installed, dict) or installed.keys() - _ENDPOINTS.keys() - {
                'client_id', 'client_secret', 'project_id', 'redirect_uris'}:
            raise ValueError()
        client = installed['client_id']
        secret = installed['client_secret']
        if not re.fullmatch(r'[A-Za-z0-9_-]+\.apps\.googleusercontent\.com', client):
            raise ValueError()
        if not re.fullmatch(r'[A-Za-z0-9_.~-]+', secret):
            raise ValueError()
        if 'project_id' in installed and not re.fullmatch(r'[A-Za-z0-9_.:-]+', installed['project_id']):
            raise ValueError()
        for key, allowed in _ENDPOINTS.items():
            if key in installed and installed[key] not in allowed:
                raise ValueError()
        redirects = installed.get('redirect_uris', ['http://localhost'])
        if not isinstance(redirects, list) or not redirects or any(
                not re.fullmatch(r'http://(?:localhost|127\.0\.0\.1)/?|urn:ietf:wg:oauth:2\.0:oob', uri)
                for uri in redirects):
            raise ValueError()
    except (KeyError, TypeError, ValueError, RecursionError):
        raise ValueError(tr('Elegí el JSON de un cliente OAuth de escritorio de Google Cloud.')) from None
    # Legacy export endpoints are metadata only. Never use them for requests.
    return {'installed': {
        'client_id': client, 'client_secret': secret,
        'auth_uri': _ENDPOINTS['auth_uri'][0], 'token_uri': _ENDPOINTS['token_uri'][0],
        'redirect_uris': ['http://localhost'],
    }}


def _read_client(path, expected=None):
    with path.open('rb') as stream:
        if expected is not None and not os.path.samestat(expected, os.fstat(stream.fileno())):
            raise OSError()
        blob = stream.read(CLIENT_LIMIT + 1)
    return blob, _installed_config(blob)


def client_service(path):
    return 'PartidasPG-' + hashlib.sha256(_read_client(path)[0]).hexdigest()


def _previous_client(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not diagnostico._plain(info, stat.S_ISREG) or info.st_nlink != 1:
        raise OSError()
    return info.st_dev, info.st_ino, _read_client(path, info)[0]


def import_client(source):
    blob, _ = _read_client(Path(source))
    target = user_credentials_path()
    directory = diagnostico.diagnostic_directory(target.parent).lstat()
    try:
        previous = _previous_client(target)
    except ValueError:
        raise ValueError(tr('El cliente OAuth anterior no es válido. No se sustituyó. Revisalo antes de reintentar.')) from None
    if previous and previous[2] == blob:
        return target
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False, prefix='.oauth-') as file:
            identity = os.fstat(file.fileno())
            temp = Path(file.name)
            file.write(blob)
            file.flush()
            os.fsync(file.fileno())
        if (not os.path.samestat(directory, diagnostico.diagnostic_directory(target.parent).lstat())
                or _previous_client(target) != previous
                or _previous_client(temp) != (identity.st_dev, identity.st_ino, blob)):
            raise OSError()
        temp.replace(target)
        temp = None
    finally:
        if temp is not None:
            try:
                if os.path.samestat(identity, temp.lstat()):
                    temp.unlink()
            except OSError:
                pass
    return target


def _oauth_components():
    if os.name == 'nt':
        from keyring.backends.Windows import WinVaultKeyring
        keyring = WinVaultKeyring()
    else:
        import keyring
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    return keyring, InstalledAppFlow, AuthorizedSession, Request, Credentials


def login_failure(exc):
    """Return only a safe category to the UI, never OAuth response text."""
    try:
        from oauthlib.oauth2 import AccessDeniedError
        from google.auth.exceptions import RefreshError, TransportError
        from requests.exceptions import ConnectionError, Timeout, HTTPError
    except ImportError:
        return 'unknown'
    if isinstance(exc, AccessDeniedError):
        return 'cancelled'
    if isinstance(exc, (TransportError, ConnectionError, Timeout)):
        return 'network'
    if isinstance(exc, RefreshError) and any(
            isinstance(arg, dict) and arg.get('error') == 'invalid_grant' for arg in exc.args):
        return 'authorization'
    if isinstance(exc, HTTPError) and getattr(exc.response, 'status_code', None) == 401:
        return 'authorization'
    return 'unknown'


def forget_account(account, session=None):
    """Remove only the active Desktop client's local account entry, never revoke remotely."""
    service = getattr(session, '_savephoenix_service', None)
    if not service:
        service = client_service(credentials_path())
    vault = _oauth_components()[0]
    key = 'drive:' + account
    if vault.get_password(service, key) is not None:
        vault.delete_password(service, key)
        if vault.get_password(service, key) is not None:
            raise RuntimeError()


def _return_page(rejected, nonce):
    import idiomas
    from html import escape
    title = tr('Volvé a SavePhoenix para confirmar la conexión.')
    if rejected:
        title = tr('No se pudo completar la autorización. Volvé a SavePhoenix.')
    hint = tr('Podés cerrar esta pestaña.')
    return f"""<!doctype html>
<html lang="{idiomas.current}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SavePhoenix · Google Drive</title>
<script nonce="{nonce}">history.replaceState(null,"","/")</script>
<style nonce="{nonce}">
body{{margin:0;min-height:100vh;display:grid;place-items:center;background:
radial-gradient(ellipse at top,#113449,transparent 65%),#070c19;color:#f4f8ff;
font:1rem system-ui,sans-serif;text-align:center}}
main{{margin:1rem;padding:clamp(1rem,5vw,3rem);max-width:29rem;background:#10192c;
border:2px solid #284362;box-shadow:0 6px #050911,inset 0 3px #4ee8ee}}
header{{font:bold 1.15rem monospace;letter-spacing:.08em;color:#66f4ff}}
span{{color:#ff9954}}
svg{{display:block;margin:1.6rem auto;width:11rem;max-width:100%}}
small{{color:#66f4ff;font:bold .85rem monospace;letter-spacing:.16em}}
h1{{font-size:clamp(1.25rem,4vw,1.8rem);line-height:1.25;text-wrap:balance}}
p{{color:#bdccdf;margin-bottom:0}}
</style></head><body><main>
<header>Save<span>Phoenix</span></header>
<svg viewBox="0 0 44 30" shape-rendering="crispEdges" aria-hidden="true">
<g id="wing">
<path fill="#f34b32" d="M2 1h2v3h4v3h4v2h4v2h5v8h-6v2H9v-2h3v-2H7v-2H5v-2h4v-2H5V9H2Z"/>
<path fill="#ff932b" d="M4 5h2v2h4v2h3v2h4v2h4v4h-6v-2h-4v-2h3v-2h-4V9H6V7H4Z"/>
<path fill="#55e7ef" d="M2 19h2v2H2zM13 3h2v2h-2zM6 24h1v1H6z"/>
</g><use href="#wing" transform="translate(44 0) scale(-1 1)"/>
<path fill="#ff7025" d="M17 3h4v2h5v2h2v2h-4v5h3v5h-2v4h-2v5h-2v-3h-2v-4h-3v-4h3V9h2V7h-2V5h-2Z"/>
<path fill="#ffda68" d="M23 7h4v1h3v2h-6v3h-2v4h3v2h-2v4h-2v-4h-2v-4h2v-4h2Z"/>
<path fill="#10192c" d="M23 7h2v2h-2z"/></svg>
<small>GOOGLE DRIVE</small><h1>{escape(title)}</h1><p>{escape(hint)}</p>
</main></body></html>""".encode('utf-8')


def _browser_login(flow, timeout=180):
    """Only replace the plain-text listener. OAuthlib still verifies the full response."""
    import secrets
    import socket
    import time
    import webbrowser
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.parse import parse_qs
    from oauthlib.oauth2 import MismatchingStateError

    class LocalServer(HTTPServer):
        allow_reuse_address = False

        def server_bind(self):
            if os.name == 'nt':
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

        def handle_error(self, request, client_address):
            # Never print request details on a broken browser connection.
            pass

    class Callback(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass  # The default access log includes the authorization code.

        def do_GET(self):
            if self.headers.get('Host') != host or not self.path.startswith('/?'):
                self.send_error(404)
                return
            params = parse_qs(self.path[2:], keep_blank_values=True)
            valid = params.get('state') == [state]
            codes = params.get('code', [])
            rejected = not valid or 'error' in params or len(codes) != 1 or not codes[0]
            nonce = secrets.token_urlsafe()
            page = _return_page(rejected, nonce)
            self.send_response(400 if rejected else 200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(page)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy',
                f"default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; "
                f"style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'")
            self.end_headers()
            self.wfile.write(page)
            self.server.result = (valid, rejected, params.get('error'), self.path)

    with LocalServer(('127.0.0.1', 0), Callback) as server:
        host = f'127.0.0.1:{server.server_port}'
        flow.redirect_uri = f'http://{host}/'
        url, state = flow.authorization_url(prompt='select_account consent')
        webbrowser.get().open(url, new=1, autoraise=True)
        server.result = None
        deadline = time.monotonic() + timeout
        while server.result is None:
            server.timeout = deadline - time.monotonic()
            if server.timeout <= 0:
                raise TimeoutError()
            server.handle_request()
        valid, rejected, errors, path = server.result
    if not valid:
        raise MismatchingStateError()
    if rejected:
        if errors != ['access_denied']:
            raise ValueError('Invalid OAuth response')
        from oauthlib.oauth2 import AccessDeniedError
        raise AccessDeniedError()
    # As in InstalledAppFlow, use HTTPS for oauthlib parsing only.
    flow.fetch_token(authorization_response='https://' + host + path)
    return flow.credentials


def connect(interactive, expected_account=None, *, allow_legacy=True, persist=True):
    """Use the browser only on request. Verify the Drive account before saving access."""
    client = credentials_path()
    if not client.is_file():
        if not interactive:
            return None
        raise ValueError(tr('Sin cliente configurado, esta edición no permite usar Drive directo. Voluntarios de la beta, usen copias locales o USB. Solo el mantenedor autorizado configura OAuth. No compartas el JSON.'))
    keyring, Flow, Session, Request, Credentials = _oauth_components()
    blob,config=_read_client(client)
    service = 'PartidasPG-' + hashlib.sha256(blob).hexdigest()
    if interactive:
        flow = Flow.from_client_config(config, [DRIVE_SCOPE],
                                            autogenerate_code_verifier=True)
        c = _browser_login(flow)
    else:
        # The old single-account token is only accepted after checking account identity.
        raw = (keyring.get_password(service, 'drive:' + expected_account)
               if expected_account else None)
        if not raw and allow_legacy:
            raw = keyring.get_password(service, 'drive')
        if not raw:
            return None
        data = config['installed']
        c = Credentials(None, refresh_token=raw, token_uri='https://oauth2.googleapis.com/token',
                        client_id=data['client_id'], client_secret=data['client_secret'],
                        scopes=[DRIVE_SCOPE])
        c.refresh(Request())
    if not c.refresh_token:
        raise ValueError(tr('Google no devolvió una sesión persistente.'))
    session = Session(c)
    try:
        with closing(session.get('https://www.googleapis.com/drive/v3/about',
                                 params={'fields': 'user(emailAddress,permissionId)'}, timeout=20)) as r:
            r.raise_for_status()
            account = r.json()['user']
        owner = account['permissionId']
        if expected_account and owner != expected_account:
            raise ValueError(tr('Conectá la cuenta de Google original.'))
        session._savephoenix_service = service
        if persist: keyring.set_password(service, 'drive:' + owner, c.refresh_token)
        return session, account
    except Exception:
        session.close()
        raise


def _checksum(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'md5').hexdigest()


def _ordinary_file(path):
    from ubicaciones import check
    check(path)
    if not path.is_file():
        raise ValueError(tr('Evitá enlaces y carpetas redirigidas.'))


def _download(session, url, target, expected, guard):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.sp-', suffix='.download',
                                         delete=False) as out:
            temp = Path(out.name)
            check = hashlib.md5()
            with closing(session.get(url, params={'alt': 'media'}, timeout=(20, 120), stream=True)) as r:
                r.raise_for_status()
                for chunk in r.iter_content(chunk_size=CHUNK):
                    if chunk:
                        out.write(chunk)
                        check.update(chunk)
            if check.hexdigest() != expected:
                raise ValueError(tr('Descarga incompleta'))
            out.flush()
            os.fsync(out.fileno())
        guard()
        # Another instance or folder sync may have populated this exact snapshot.
        if target.exists() or target.is_symlink():
            _ordinary_file(target)
            if _checksum(target) != expected:
                raise ValueError(tr('Copia diferente con el mismo nombre.'))
        else:
            temp.replace(target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _upload_large(session, path, meta, total, guard):
    # Google Drive recommends resumable uploads above 5 MB.
    with path.open('rb') as body:
        expected = hashlib.file_digest(body, 'md5').hexdigest()
        body.seek(0)
        guard()
        with closing(session.post(UPLOAD, params={'uploadType': 'resumable', 'fields': 'id,md5Checksum'},
                                  data=meta, headers={'Content-Type': 'application/json; charset=UTF-8',
                                                      'X-Upload-Content-Type': 'application/zip',
                                                      'X-Upload-Content-Length': str(total)},
                                  timeout=(20, 30), allow_redirects=False)) as r:
            r.raise_for_status()
            url = r.headers.get('Location', '')
            dest = urlsplit(url)
            if (dest.scheme != 'https' or dest.netloc not in ('www.googleapis.com', 'content.googleapis.com')
                    or not dest.path.startswith('/upload/drive/v3/')):
                raise ValueError(tr('Subida sin verificar'))

        start = 0
        while start < total:
            body.seek(start)
            chunk = body.read(min(4 * CHUNK, total - start))
            if not chunk:
                raise ValueError(tr('Subida sin verificar'))
            end = start + len(chunk) - 1
            guard()
            with closing(session.put(url, data=chunk,
                                     headers={'Content-Type': 'application/zip',
                                              'Content-Length': str(len(chunk)),
                                              'Content-Range': f'bytes {start}-{end}/{total}'},
                                     timeout=(20, 120), allow_redirects=False)) as r:
                if r.status_code == 308:
                    progress = re.fullmatch(r'bytes=0-([0-9]+)', r.headers.get('Range', ''))
                    if not progress or not start <= int(progress[1]) <= end or int(progress[1]) >= total - 1:
                        raise ValueError(tr('Subida sin verificar'))
                    start = int(progress[1]) + 1
                    continue
                r.raise_for_status()
                if r.status_code not in (200, 201) or end != total - 1 or r.json().get('md5Checksum') != expected:
                    raise ValueError(tr('Subida sin verificar'))
                return
        raise ValueError(tr('Subida sin verificar'))


def _upload(session, path, key, guard, *, parent=None):
    _ordinary_file(path)
    metadata = {'name': path.name, 'appProperties': {'pg': key}}
    if parent is not None:
        metadata['parents'] = [parent]
    meta = json.dumps(metadata).encode('utf-8')
    size = path.stat().st_size
    if size > 5_000_000:
        return _upload_large(session, path, meta, size, guard)
    boundary = os.urandom(20).hex()
    mark = ('--' + boundary).encode()
    # Spools to disk for large copies: no whole ZIP or response in app memory.
    check = hashlib.md5()
    with tempfile.SpooledTemporaryFile(max_size=4 * CHUNK, mode='w+b') as body:
        body.write(mark + b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' + meta
                   + b'\r\n' + mark + b'\r\nContent-Type: application/zip\r\n\r\n')
        with path.open('rb') as src:
            for chunk in iter(lambda: src.read(CHUNK), b''):
                check.update(chunk)
                body.write(chunk)
        body.write(b'\r\n' + mark + b'--\r\n')
        size = body.tell()
        body.seek(0)
        guard()
        with closing(session.post(UPLOAD,
                                  params={'uploadType': 'multipart', 'fields': 'id,md5Checksum'},
                                  data=body, headers={'Content-Type': 'multipart/related; boundary=' + boundary,
                                                      'Content-Length': str(size)},
                                  timeout=(20, 180))) as r:
            r.raise_for_status()
            if r.json().get('md5Checksum') != check.hexdigest():
                raise ValueError(tr('Subida sin verificar'))


def sync(connection, g, guard=lambda: None, *, parent=None):
    guard()
    from ubicaciones import check
    check(Path(g['cloud']))
    if not connection or connection[1]['permissionId'] != g['account']:
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    session = connection[0]
    key = g['key']
    if not re.fullmatch(r'[a-f0-9]{64}', key):
        raise ValueError(tr('Historial inválido.'))
    folder = Path(g['cloud'])
    url = 'https://www.googleapis.com/drive/v3/files'
    params = {'q': "trashed=false and appProperties has { key='pg' and value='" + key + "' }",
              'fields': 'nextPageToken,files(id,name,md5Checksum)'}
    if parent is not None:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', parent):
            raise ValueError(tr('Historial inválido.'))
        params['q'] += " and '" + parent + "' in parents"
    seen = {}
    # An archive created during this sync belongs to the next pass.
    outgoing = sorted(folder.glob('PG-*.zip'))
    while True:
        guard()
        with closing(session.get(url, params=params.copy(), timeout=30)) as r:
            r.raise_for_status()
            page = r.json()
        for f in page.get('files', []):
            name = f['name']
            if not VERSION.fullmatch(name):
                continue
            expected = f.get('md5Checksum', '').lower()
            if not HASH.fullmatch(expected):
                raise ValueError(tr('Descarga incompleta'))
            if name in seen:
                if seen[name] != expected:
                    raise ValueError(tr('Copia diferente con el mismo nombre.'))
                continue
            guard()
            p = folder / name
            if p.exists() or p.is_symlink():
                _ordinary_file(p)
                if _checksum(p) != expected:
                    raise ValueError(tr('Copia diferente con el mismo nombre.'))
            else:
                _download(session, url + '/' + f['id'], p, expected, guard)
            seen[name] = expected
        if not page.get('nextPageToken'):
            break
        params['pageToken'] = page['nextPageToken']
    for p in outgoing:
        if VERSION.fullmatch(p.name) and p.name not in seen:
            guard()
            _upload(session, p, key, guard, parent=parent)
