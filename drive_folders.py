"""SavePhoenix's folder-aware Drive sync using the existing drive.file grant."""

import hashlib
import re
import unicodedata
from contextlib import closing

import nube
import steam_local
from idiomas import tr

FILES = 'https://www.googleapis.com/drive/v3/files'
FOLDER = 'application/vnd.google-apps.folder'
FIELDS = 'id,name,mimeType,trashed,parents,appProperties,capabilities(canAddChildren)'
ID = re.compile(r'[A-Za-z0-9_-]{1,200}')
GAME = re.compile(r'[0-9a-f]{64}')


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    return value


def _session(connection):
    if not connection or not connection[1].get('permissionId'):
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    return connection[0]


def _name(name):
    name = name.strip()
    if not name or len(name) > 180 or any(unicodedata.category(c) == 'Cc' for c in name):
        raise ValueError(tr('Revisá las ubicaciones y su orden.'))
    return name


def _writable(folder):
    return (folder.get('mimeType') == FOLDER and not folder.get('trashed')
            and folder.get('capabilities', {}).get('canAddChildren') is True)


def _entry(folder):
    if not _writable(folder):
        raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
    return dict(id=_id(folder.get('id')), name=folder['name'])


def _folders(session, query, guard):
    query = f"trashed = false and mimeType = '{FOLDER}' and ({query})"
    return _pages(session, query, FIELDS, guard)


def _pages(session, query, fields, guard, page_size=1000):
    params = {'q': query, 'fields': f'nextPageToken,files({fields})', 'pageSize': page_size}
    page_tokens = set()
    while True:
        guard()
        with closing(session.get(FILES, params=params.copy(), timeout=30)) as response:
            response.raise_for_status()
            page = response.json()
        yield from page.get('files', [])
        token = page.get('nextPageToken')
        if not token:
            return
        if token in page_tokens:
            raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
        page_tokens.add(token)
        params['pageToken'] = token


def list_folders(connection, guard=lambda: None):
    """Only returns app-visible writable folders; no access broadening."""
    session = _session(connection)
    # Query is deliberately limited to app-visible My Drive search results.
    folders = {}
    for row in _folders(session, 'trashed = false', guard):
        if _writable(row) and row.get('appProperties', {}).get('sp_game') is None:
            item = _entry(row)
            folders[item['id']] = item
    return sorted(folders.values(), key=lambda item: (item['name'].casefold(), item['id']))


def _get_root(session, root_id, guard):
    root_id = _id(root_id)
    guard()
    with closing(session.get(f'{FILES}/{root_id}', params={'fields': FIELDS}, timeout=30)) as response:
        response.raise_for_status()
        row = response.json()
    if row.get('appProperties', {}).get('sp_game') is not None:
        raise ValueError(tr('Elegí una carpeta de Google Drive.'))
    item = _entry(row)
    if root_id != 'root' and item['id'] != root_id:
        raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
    return item


def _create(session, name, props, parent, guard):
    data = {'name': _name(name), 'mimeType': FOLDER, 'appProperties': props}
    if parent is not None:
        data['parents'] = [_id(parent)]
    guard()
    with closing(session.post(FILES, json=data, params={'fields': FIELDS}, timeout=30)) as response:
        response.raise_for_status()
        row = response.json()
    if any(row.get('appProperties', {}).get(k) != v for k, v in props.items()):
        raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
    if parent is not None and parent not in row.get('parents', []):
        raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
    return _entry(row)


def create_root(connection, name, parent_id=None, guard=lambda: None):
    """Creates a chooser destination, optionally nested under an accessible folder."""
    session = _session(connection)
    parent = _get_root(session, parent_id, guard)['id'] if parent_id else None
    return _create(session, name, {'sp_root': '1'}, parent, guard)


def _scope(account, root, game):
    return hashlib.sha256(f'{account}:{root}:{game}'.encode()).hexdigest()


def discover(connection, account, root_id, guard=lambda: None, *, game_id=None, steam_only=False):
    """Read only folder and archive metadata. Never create a missing destination."""
    session = _session(connection)
    if connection[1]['permissionId'] != account:
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    root = _get_root(session, root_id, guard)['id']
    if root != root_id:
        raise ValueError(tr('Elegí una carpeta de Google Drive.'))
    candidates = {}
    query = f"'{root}' in parents"
    if game_id is not None:
        key = _scope(account, root, game_id)
        query += f" and appProperties has {{ key='sp_game' and value='{key}' }}"
    for row in _folders(session, query, guard):
        if not isinstance(row, dict):
            continue
        props = row.get('appProperties') or {}
        scope = props.get('sp_game') if isinstance(props, dict) else None
        if (not isinstance(scope, str) or not GAME.fullmatch(scope)
                or game_id is not None and scope != key):
            continue
        # Ambiguous scopes cannot be safely resolved, even by folder name.
        candidates[scope] = None if scope in candidates else row
    games = []
    for scope, row in candidates.items():
        if (not row or row.get('parents') != [root] or row.get('trashed') is not False
                or not isinstance(row.get('capabilities'), dict) or not _writable(row)):
            continue
        try:
            folder = _id(row.get('id'))
            name = _name(row['name'])
        except (KeyError, AttributeError, ValueError):
            continue
        if not name.isprintable() or '/' in name or '\\' in name or re.match(r'^[A-Za-z]:', name):
            continue
        steam_id = row['appProperties'].get('sp_steam')
        if steam_only and not steam_local.valid(steam_id):
            continue
        query = (f"trashed = false and '{folder}' in parents and "
                 "mimeType = 'application/zip' and name contains 'PG-'")
        fields = 'id,name,mimeType,trashed,parents,appProperties,md5Checksum'
        for archive in _pages(session, query, fields, guard, page_size=10):
            if not isinstance(archive, dict):
                continue
            props = archive.get('appProperties') or {}
            game = props.get('pg') if isinstance(props, dict) else None
            if (archive.get('parents') == [folder] and archive.get('trashed') is False
                    and archive.get('mimeType') == 'application/zip'
                    and isinstance(game, str) and GAME.fullmatch(game)
                    and _scope(account, root, game) == scope
                    and all(isinstance(archive.get(k), str) for k in ('id', 'name', 'md5Checksum'))
                    and ID.fullmatch(archive['id'])
                    and nube.VERSION.fullmatch(archive['name'])
                    and nube.HASH.fullmatch(archive['md5Checksum'])):
                games.append(dict(name=name, game_id=game, drive_folder=folder,
                                  drive_root=root, account=account))
                if steam_local.valid(steam_id):
                    games[-1]['steam_id'] = steam_id
                break
    return sorted(games, key=lambda game: (game['name'].casefold(), game['game_id']))


def ensure_game_folder(connection, root_id, game_id, name, guard=lambda: None, *, expected=None):
    """Uses a unique scoped property; refuses ambiguous concurrent copies."""
    session = _session(connection)
    if not isinstance(game_id, str) or not GAME.fullmatch(game_id):
        raise ValueError(tr('Historial inválido.'))
    root = _get_root(session, root_id, guard)
    key = _scope(connection[1]['permissionId'], root['id'], game_id)
    query = f"'{root['id']}' in parents and appProperties has {{ key='sp_game' and value='{key}' }}"
    found = {}
    for row in _folders(session, query, guard):
        if root['id'] not in row.get('parents', []) or row.get('appProperties', {}).get('sp_game') != key:
            raise ValueError(tr('Drive no permite guardar en esta carpeta.'))
        item = _entry(row)
        found[item['id']] = item
    if len(found) > 1:
        raise ValueError(tr('Hay varias carpetas de Drive para el mismo juego. Revisá el destino.'))
    if expected is not None and expected not in found:
        raise ValueError(tr('La copia pertenece a otro juego. Revisá el destino.'))
    if found:
        return next(iter(found.values()))
    return _create(session, name, {'sp_game': key}, root['id'], guard)


def sync(connection, profile, guard=lambda: None):
    """Sync only the explicitly selected game destination, never legacy flat Drive."""
    _session(connection)
    if connection[1]['permissionId'] != profile.get('account'):
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    root = profile.get('drive_root')
    if not root:
        raise ValueError(tr('Elegí una carpeta de Google Drive.'))
    game = profile.get('game_id') or profile['key']
    if profile.get('drive_folder') and profile['key'] != game:
        raise ValueError(tr('Historial inválido.'))
    folder = ensure_game_folder(connection, root, game, profile.get('game_name') or 'SavePhoenix',
                                guard, expected=profile.get('drive_folder'))
    nube.sync(connection, profile, guard, parent=folder['id'])
    return folder


def library_versions(connection, item, guard):
    """Read the exact remote inventory, never creating folders or syncing files."""
    if discover(connection, item['account'], item['drive_root'], guard,
                game_id=item['game_id']) != [item]:
        raise ValueError(tr('No se pudo verificar la biblioteca. Revisá la conexión y la carpeta de Drive.'))
    folder = _id(item['drive_folder'])
    query = f"trashed = false and '{folder}' in parents and name contains 'PG-'"
    versions = {}
    for row in _pages(connection[0], query, 'id,name,mimeType,trashed,parents,appProperties,md5Checksum', guard):
        name = row.get('name', '')
        if (not nube.VERSION.fullmatch(name) or name in versions or row.get('trashed') is not False
                or row.get('parents') != [folder] or row.get('mimeType') != 'application/zip'
                or (row.get('appProperties') or {}).get('pg') != item['game_id']
                or not nube.HASH.fullmatch(row.get('md5Checksum', ''))):
            raise ValueError(tr('Historial inválido.'))
        versions[name] = row['md5Checksum'].lower()
    return versions


def set_steam_id(connection, item, appid, guard):
    """Only an explicit confirmation may modify the private association."""
    current = discover(connection, item['account'], item['drive_root'], guard)
    if (item not in current or appid is not None and
            (not steam_local.valid(appid) or any(g.get('steam_id') == appid for g in current))):
        raise ValueError(tr('Revisá la cuenta, la carpeta y el juego.'))
    guard()
    url = FILES + '/' + _id(item['drive_folder'])
    with closing(connection[0].patch(url, params={'fields': FIELDS}, timeout=30,
                                     json={'appProperties': {'sp_steam': appid}})) as response:
        response.raise_for_status()
        props = response.json()['appProperties']
    if (props.get('sp_steam') != appid or
            props.get('sp_game') != _scope(item['account'], item['drive_root'], item['game_id'])):
        raise ValueError(tr('Falló la verificación.'))
