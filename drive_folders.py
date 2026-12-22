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
    return root_choices(connection, guard)[0]


def verify_root(connection, root_id, guard, *, default=False):
    return _get_root(_session(connection), root_id, guard,
                     owner=connection[1]['permissionId'], default=default)


def _get_root(session, root_id, guard, *, owner, default):
    root_id = _id(root_id)
    guard()
    with closing(session.get(f'{FILES}/{root_id}', params={'fields': FIELDS}, timeout=30)) as response:
        response.raise_for_status()
        row = response.json()
    props = row.get('appProperties') or {}
    if (props.get('sp_game') is not None or
            (default or 'sp_default' in props) and props.get('sp_default') != _default_marker(owner)):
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


def create_root(connection, name, parent_id=None, guard=lambda: None, *, default=False):
    """Creates a chooser destination, optionally nested under an accessible folder."""
    session = _session(connection)
    parent = verify_root(connection, parent_id, guard)['id'] if parent_id else None
    props = {'sp_root': '1'}
    if default:
        props['sp_default'] = _default_marker(connection[1]['permissionId'])
    return _create(session, name, props, parent, guard)


def root_choices(connection, guard=lambda: None):
    """Never offer a foreign same-name folder as the application's default."""
    account = connection[1]['permissionId']
    marker = _default_marker(account)
    choices = {}
    automatic = []
    legacy = False
    for row in _folders(_session(connection), 'trashed = false', guard):
        props = row.get('appProperties') or {}
        if 'sp_game' in props:
            continue
        if 'sp_default' in props:
            if props['sp_default'] != marker:
                continue
            automatic.append(_entry(row))
        elif props.get('sp_root') == '1':
            legacy = True
        elif row['name'].strip().casefold() == 'savephoenix':
            continue
        if _writable(row):
            choices[row['id']] = _entry(row)
    return sorted(choices.values(), key=lambda item: (item['name'].casefold(), item['id'])), automatic, legacy


def _default_marker(account):
    return hashlib.sha256(('SavePhoenix/root/' + account).encode()).hexdigest()


class ChooseRoot(ValueError):
    pass


def default_root(connection, account, guard=lambda: None, *, create=True):
    _session(connection)
    if connection[1]['permissionId'] != account:
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    _, automatic, legacy = root_choices(connection, guard)
    if len(automatic) > 1 or legacy:
        raise ChooseRoot(tr('Hay destinos anteriores o ambiguos. Elegí la carpeta por su identificador.'))
    if automatic:
        return verify_root(connection, automatic[0]['id'], guard, default=True)
    if not create:
        return None
    created = create_root(connection, 'SavePhoenix', guard=guard, default=True)
    # A concurrent device may have created another root while we waited.
    _, automatic, _ = root_choices(connection, guard)
    if len(automatic) != 1 or automatic[0]['id'] != created['id']:
        raise ChooseRoot(tr('Hay destinos anteriores o ambiguos. Elegí la carpeta por su identificador.'))
    return created


def prepare_game(connection, profile, guard, *, allowed=None):
    """Prepare metadata only. No archive exchange or legacy fallback."""
    owner = profile.get('account')
    key = profile.get('game_key')
    if (not connection or connection[1]['permissionId'] != owner or not owner
            or profile.get('category') in ('application', 'documents')
            or not isinstance(key, str) or not GAME.fullmatch(key)
            or key != profile.get('game_id') or key != profile.get('key')):
        raise ValueError(tr('Revisá la cuenta, la carpeta y el juego.'))
    if profile.get('drive_root'):
        root = dict(id=profile['drive_root'], name=profile.get('drive_root_name', 'SavePhoenix'))
    elif profile.get('pending_default'):
        root = default_root(connection, owner, guard)
    else:
        raise ValueError(tr('Elegí primero la carpeta de Google Drive.'))
    if allowed and not allowed(owner, root['id']):
        raise PermissionError()
    folder = ensure_game_folder(connection, root['id'], key, profile['game_name'],
                                guard, expected=profile.get('drive_folder'))
    guard()
    return root, folder


def _scope(account, root, game):
    return hashlib.sha256(f'{account}:{root}:{game}'.encode()).hexdigest()


def discover(connection, account, root_id, guard=lambda: None, *, game_id=None, steam_only=False, issues=None):
    """Read only folder and archive metadata. Never create a missing destination."""
    session = _session(connection)
    if connection[1]['permissionId'] != account:
        raise ValueError(tr('Conectá la cuenta de Google original.'))
    root = verify_root(connection, root_id, guard)['id']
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
            if issues is not None:issues.append(scope)
            continue
        try:
            folder = _id(row.get('id'))
            name = _name(row['name'])
        except (KeyError, AttributeError, ValueError):
            if issues is not None:issues.append(scope)
            continue
        if not name.isprintable() or '/' in name or '\\' in name or re.match(r'^[A-Za-z]:', name):
            if issues is not None:issues.append(scope)
            continue
        steam_id = row['appProperties'].get('sp_steam')
        if steam_only and not steam_local.valid(steam_id):
            continue
        query = f"trashed = false and '{folder}' in parents and "
        if issues is None:
            query += "mimeType = 'application/zip' and "
        query += "name contains 'PG-'"
        fields = 'id,name,mimeType,trashed,parents,appProperties,md5Checksum'
        pending=0
        for archive in _pages(session, query, fields, guard, page_size=10):
            pending+=1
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
                pending=0
                break
        if issues is not None:issues.extend([scope]*pending)
    return sorted(games, key=lambda game: (game['name'].casefold(), game['game_id']))


def ensure_game_folder(connection, root_id, game_id, name, guard=lambda: None, *, expected=None):
    """Uses a unique scoped property; refuses ambiguous concurrent copies."""
    session = _session(connection)
    if not isinstance(game_id, str) or not GAME.fullmatch(game_id):
        raise ValueError(tr('Historial inválido.'))
    root = verify_root(connection, root_id, guard)
    key = _scope(connection[1]['permissionId'], root['id'], game_id)
    query = f"'{root['id']}' in parents and appProperties has {{ key='sp_game' and value='{key}' }}"
    found = {}
    for row in _folders(session, query, guard):
        if row.get('parents') != [root['id']] or row.get('appProperties', {}).get('sp_game') != key:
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


def library_versions(connection, item, guard, *, skipped=None):
    """Read the exact remote inventory, never creating folders or syncing files."""
    if discover(connection, item['account'], item['drive_root'], guard,
                game_id=item['game_id']) != [item]:
        raise ValueError(tr('No se pudo verificar la biblioteca. Revisá la conexión y la carpeta de Drive.'))
    folder = _id(item['drive_folder'])
    query = f"trashed = false and '{folder}' in parents and name contains 'PG-'"
    versions = {}
    seen = set()
    for row in _pages(connection[0], query, 'id,name,mimeType,trashed,parents,appProperties,md5Checksum', guard):
        name = row.get('name') if isinstance(row,dict) else None
        props = row.get('appProperties') if isinstance(row,dict) else None
        duplicate = isinstance(name,str) and name in seen
        if isinstance(name,str):
            seen.add(name)
        if (not isinstance(name,str) or not nube.VERSION.fullmatch(name) or duplicate
                or row.get('trashed') is not False or row.get('parents') != [folder]
                or row.get('mimeType') != 'application/zip' or not isinstance(props,dict)
                or props.get('pg') != item['game_id']
                or not isinstance(row.get('md5Checksum'),str) or not nube.HASH.fullmatch(row['md5Checksum'])
                or skipped is not None and (not isinstance(row.get('id'),str) or not ID.fullmatch(row['id']))):
            if skipped is None:
                raise ValueError(tr('Historial inválido.'))
            if duplicate and name in versions:
                skipped.append(str(versions.pop(name)))
            skipped.append(hashlib.sha256(repr(row).encode('utf-8','replace')).hexdigest())
            continue
        checksum = row['md5Checksum'].lower()
        versions[name] = (row['id'], checksum) if skipped is not None else checksum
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
