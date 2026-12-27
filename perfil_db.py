"""Private local SavePhoenix settings. OAuth belongs in the system vault."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path


def default_path():
    base = os.environ.get('LOCALAPPDATA')
    home = Path(base) / 'SavePhoenix' if base else Path.home() / '.savephoenix'
    return home / 'settings.sqlite3'


_PRIVATE_KEYS = {
    'accesstoken', 'authorization', 'clientsecret', 'credentials', 'idtoken',
    'oauthcredentials', 'password', 'refreshtoken', 'token', 'secret',
}


def _private_fields_removed(value):
    if isinstance(value, dict):
        return {k: _private_fields_removed(v) for k, v in value.items()
                if ''.join(c for c in str(k).casefold() if c.isalnum()) not in _PRIVATE_KEYS}
    if isinstance(value, (list, tuple)):
        return [_private_fields_removed(v) for v in value]
    return value


class ProfileDB:
    """SQLite settings scoped to the OS account and this installation.

    A game's account binding is retained even when the user works offline.
    Root preferences live under the authenticated Drive permission ID, not email.
    """

    def __init__(self, path=None, legacy_path=None, device=None, *, metadata_only=False):
        self.path = Path(path) if path is not None else default_path()
        self.legacy_path = Path(legacy_path) if legacy_path is not None else Path.home() / '.partidas-pg.json'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            ''')
            conn.execute('BEGIN IMMEDIATE')
            if device is None:
                conn.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', ('device_id', uuid.uuid4().hex))
                device = conn.execute('SELECT value FROM meta WHERE key=?', ('device_id',)).fetchone()[0]
            self.device = self._text(device, 'device')
        if not metadata_only:
            self.open_profiles()

    def open_profiles(self):
        """Initialize game data only after acknowledgment at interactive startup."""
        with self._connect() as conn:
            conn.executescript('''
                CREATE TABLE IF NOT EXISTS settings (
                    device_id TEXT PRIMARY KEY,
                    last_account TEXT
                );
                CREATE TABLE IF NOT EXISTS games (
                    device_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    account_id TEXT,
                    position INTEGER NOT NULL,
                    profile TEXT NOT NULL,
                    PRIMARY KEY (device_id, name)
                );
                CREATE INDEX IF NOT EXISTS games_by_account ON games (device_id, account_id);
                CREATE TABLE IF NOT EXISTS backup_receipts (
                    device_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    cache TEXT NOT NULL,
                    receipt TEXT NOT NULL,
                    PRIMARY KEY (device_id, name),
                    UNIQUE (device_id, cache)
                );
                CREATE TABLE IF NOT EXISTS drive_roots (
                    account_id TEXT PRIMARY KEY,
                    folder_id TEXT NOT NULL,
                    name TEXT NOT NULL
                );
            ''')
            conn.execute('BEGIN IMMEDIATE')
            migrated = 'legacy_imported/' + self.device
            if not conn.execute('SELECT 1 FROM meta WHERE key=?', (migrated,)).fetchone():
                if self.legacy_path.is_file():
                    incoming = json.loads(self.legacy_path.read_text(encoding='utf-8-sig'))
                    self._write_games(conn, incoming)
                conn.execute('INSERT INTO meta VALUES (?,?)', (migrated, '1'))

    @contextmanager
    def _connect(self, timeout=5):
        conn = sqlite3.connect(self.path, timeout=timeout)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'Invalid {field}')
        return value

    def _write_games(self, conn, games):
        if not isinstance(games, dict):
            raise ValueError('Invalid SavePhoenix profile collection')
        rows = []
        for position, (name, profile) in enumerate(games.items()):
            self._text(name, 'game name')
            if not isinstance(profile, dict):
                raise ValueError('Invalid SavePhoenix game profile')
            safe = _private_fields_removed(profile)
            account = safe.get('account')
            if account is not None:
                self._text(account, 'account ID')
            rows.append((self.device, name, account, position,
                         json.dumps(safe, ensure_ascii=False, allow_nan=False, separators=(',', ':'))))
        conn.execute('DELETE FROM games WHERE device_id=?', (self.device,))
        conn.executemany('INSERT INTO games VALUES (?,?,?,?,?)', rows)

    def load_games(self):
        with self._connect() as conn:
            rows = conn.execute('SELECT name,profile FROM games WHERE device_id=? ORDER BY position',
                                (self.device,)).fetchall()
        return {name: json.loads(profile) for name, profile in rows}

    def _backup_context(self, conn, name):
        row = conn.execute('SELECT profile,account_id FROM games WHERE device_id=? AND name=?',
                           (self.device, name)).fetchone()
        if not row:
            raise PermissionError()
        profile = json.loads(row[0])
        if profile.get('account') != row[1]:
            raise PermissionError()
        current = conn.execute('SELECT last_account FROM settings WHERE device_id=?',
                               (self.device,)).fetchone()
        return profile, current[0] if current else None

    def backup_context(self, name):
        with self._connect(timeout=0) as conn:
            conn.execute('BEGIN')
            return self._backup_context(conn, name)

    def mark_observed(self, name, expected, owner, defaults):
        """Mark only the observed profile, without waiting for a competing writer."""
        with self._connect(timeout=0) as conn:
            conn.execute('BEGIN IMMEDIATE')
            current, account = self._backup_context(conn, name)
            if account != owner or (current != expected and {**defaults, **current} != expected):
                raise PermissionError()
            current['pending_backup'] = True
            conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',
                         (json.dumps(current, ensure_ascii=False, allow_nan=False), self.device, name))

    def _receipt(self, conn, name, cache):
        rows = conn.execute('SELECT name,cache,receipt FROM backup_receipts '
                            'WHERE device_id=? AND (name=? OR cache=?)',
                            (self.device, name, cache)).fetchall()
        if not rows:
            return None
        if len(rows) != 1 or rows[0][:2] != (name, cache):
            raise PermissionError()
        return rows[0][2]

    def backup_receipt(self, name, cache):
        with self._connect(timeout=0) as conn:
            return self._receipt(conn, name, cache)

    def reserve_backup(self, name, previous, owner, cache, receipt):
        # Commit the intent before exposing the ZIP to the local inventory.
        with self._connect(timeout=0) as conn:
            conn.execute('BEGIN IMMEDIATE')
            if self._backup_context(conn, name) != (previous, owner):
                raise PermissionError()
            conn.execute('INSERT INTO backup_receipts VALUES (?,?,?,?)',
                         (self.device, name, cache, receipt))

    def save_games(self, games, *, backup_expected=None):
        with self._connect(timeout=0 if backup_expected is not None else 5) as conn:
            conn.execute('BEGIN IMMEDIATE')
            if backup_expected is not None:
                name, previous, owner, cache, receipt = backup_expected
                if (self._backup_context(conn, name) != (previous, owner)
                        or self._receipt(conn, name, cache) != receipt):
                    raise PermissionError()
                if receipt is not None:
                    # A failed commit rolls back both the profile and this deletion.
                    conn.execute('DELETE FROM backup_receipts WHERE device_id=? AND name=?',
                                 (self.device, name))
                data=json.dumps(_private_fields_removed(games[name]),ensure_ascii=False,allow_nan=False)
                conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',(data,self.device,name))
                return
            self._write_games(conn, games)

    def commit_library_restore(self, account, folder, expected, name, version, base, manual):
        """Compare the raw durable snapshot under the same write lock as the update."""
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            identity = conn.execute(
                'SELECT s.last_account,r.folder_id,r.name FROM settings s '
                'JOIN drive_roots r ON r.account_id=s.last_account '
                'WHERE s.device_id=? AND NOT EXISTS (SELECT 1 FROM drive_roots other '
                'WHERE other.folder_id=r.folder_id AND other.account_id<>s.last_account)',
                (self.device,)).fetchone()
            if identity != (account, folder['id'], folder['name']):
                raise PermissionError()
            rows = conn.execute('SELECT name,account_id,profile FROM games WHERE device_id=? ORDER BY position',
                                (self.device,)).fetchall()
            if [row[0] for row in rows] != list(expected):
                raise PermissionError()
            for key, owner, raw in rows:
                if owner != expected[key].get('account') or json.loads(raw) != expected[key]:
                    raise PermissionError()
            updated = dict(expected[name])
            if updated.get('account') != account or updated.get('drive_root') != folder['id']:
                raise PermissionError()
            updated.update(id=version, base=base)
            if manual:
                updated['manual_restore'] = True
            else:
                updated.pop('manual_restore', None)
            result = conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=? AND account_id=?',
                                  (json.dumps(updated, ensure_ascii=False, allow_nan=False), self.device, name, account))
            if result.rowcount != 1:
                raise PermissionError()
        return updated

    def complete_drive_link(self, name, expected, missing):
        """Only extend the unchanged profile; never recreate a removed game."""
        if not missing or not missing.keys() <= {'drive_folder','game_id'} or missing.keys() & expected.keys():
            raise ValueError('Invalid link update')
        with self._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute(
                'SELECT g.profile FROM games g JOIN settings s ON s.device_id=g.device_id '
                'JOIN drive_roots r ON r.account_id=s.last_account '
                'WHERE g.device_id=? AND g.name=? AND g.account_id=s.last_account AND r.folder_id=?',
                (self.device,name,expected['drive_root'])).fetchone()
            if not row or json.loads(row[0]) != expected:
                raise PermissionError()
            updated = dict(expected, **missing)
            conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',
                         (json.dumps(updated, ensure_ascii=False, allow_nan=False),self.device,name))
            return updated

    def root_for(self, account_id):
        self._text(account_id, 'account ID')
        with self._connect() as conn:
            row = conn.execute('SELECT folder_id,name FROM drive_roots WHERE account_id=?',
                               (account_id,)).fetchone()
        return {'id': row[0], 'name': row[1]} if row is not None else None

    def save_root(self, account_id, folder_id, name):
        args = (self._text(account_id, 'account ID'), self._text(folder_id, 'folder ID'),
                self._text(name, 'folder name'))
        with self._connect() as conn:
            conn.execute('INSERT INTO drive_roots VALUES (?,?,?) ON CONFLICT(account_id) DO UPDATE SET '
                         'folder_id=excluded.folder_id,name=excluded.name', args)

    def intro_state(self):
        with self._connect() as conn:
            row = conn.execute('SELECT value FROM meta WHERE key=?',
                               ('intro/' + self.device,)).fetchone()
        return row[0] if row else ''

    def save_intro(self, state):
        with self._connect() as conn:
            conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',
                         ('intro/' + self.device, state))

    def profile_name(self, account_id, value=None):
        key = 'profile_name/' + json.dumps([self.device, account_id])
        with self._connect() as conn:
            if value is not None:
                conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (key, value))
            row = conn.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
            return row[0] if row else None

    def name_prompt(self, account_id, *, answered=False, name=None):
        identity = json.dumps([self.device, account_id])
        key = 'profile_prompt/' + identity
        with self._connect() as conn:
            if answered:
                conn.execute('BEGIN IMMEDIATE')
            if not account_id or conn.execute(
                    'SELECT last_account FROM settings WHERE device_id=?',
                    (self.device,)).fetchone() != (account_id,):
                return False
            if conn.execute('SELECT 1 FROM meta WHERE key IN (?,?)',
                            (key, 'profile_name/' + identity)).fetchone():
                return False
            if answered:
                if name is not None:
                    conn.execute('INSERT INTO meta VALUES (?,?)', ('profile_name/' + identity, name))
                conn.execute('INSERT INTO meta VALUES (?,?)', (key, '1'))
            return True

    def _avatar_key(self, account_id):
        return 'avatar/' + json.dumps([self.device, account_id])

    def avatar(self, account_id):
        with self._connect() as conn:
            row = conn.execute('SELECT value FROM meta WHERE key=?',
                               (self._avatar_key(account_id),)).fetchone()
        return row[0] if row else 'phoenix'

    def save_avatar(self, account_id, avatar):
        if avatar not in ('phoenix', 'ghost', 'robot', 'pad'):
            raise ValueError('Invalid avatar')
        with self._connect() as conn:
            conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',
                         (self._avatar_key(account_id), avatar))

    def steam_setting(self, account, root, item=None, *, enabled=None):
        identity = [self.device, account, root]
        if item:
            identity.extend([item['game_id'], item['drive_folder'], item['steam_id']])
        key = 'steam/' + json.dumps(identity)
        with self._connect() as conn:
            if enabled is not None:
                conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (key, str(int(enabled))))
            return conn.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone() == ('1',)

    def library_seen(self, account_id, *, mark=False):
        key = 'library/' + json.dumps([self.device, account_id])
        with self._connect() as conn:
            if mark:
                conn.execute('INSERT OR IGNORE INTO meta VALUES (?,?)', (key, '1'))
            return bool(conn.execute('SELECT 1 FROM meta WHERE key=?', (key,)).fetchone())

    def remember_account(self, account_id):
        if account_id is not None:
            self._text(account_id, 'account ID')
        with self._connect() as conn:
            conn.execute('INSERT INTO settings VALUES (?,?) ON CONFLICT(device_id) DO UPDATE SET '
                         'last_account=excluded.last_account', (self.device, account_id))

    def allows_drive(self, account_id=None, root_id=None):
        """No row permits first-time legacy migration. An explicit NULL means signed out."""
        with self._connect() as conn:
            row = conn.execute('SELECT last_account FROM settings WHERE device_id=?',
                               (self.device,)).fetchone()
            if row is not None and (row[0] is None or account_id not in (None, row[0])):
                return False
            if root_id and conn.execute('SELECT 1 FROM drive_roots WHERE folder_id=? AND account_id<>?',
                                        (root_id, account_id)).fetchone():
                return False
        return True

    def last_account(self, *, timeout=5):
        with self._connect(timeout=timeout) as conn:
            row = conn.execute('SELECT last_account FROM settings WHERE device_id=?', (self.device,)).fetchone()
        return row[0] if row is not None else None

    def close(self):
        """Connections are scoped to each method; no handle remains open."""
