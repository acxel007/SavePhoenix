"""Private-by-default diagnostic report. Explicit local export, no network."""

from collections import Counter
from pathlib import Path
import os
import platform
import stat
import re
import threading
from urllib.parse import quote, urlencode
from zipfile import ZIP_DEFLATED, ZipFile


CODES = frozenset({
    'conflicto', 'sin_conexion', 'subida_pendiente', 'respaldo_pendiente',
    'error_base_datos', 'error_lectura', 'error_restauracion', 'error_sincronizacion',
    'cambios_locales', 'ejecutable_no_detectado', 'credenciales_no_disponibles',
    'error_inesperado', 'error_monitor', 'error_respaldo_automatico',
})
MAX_PHOTOS = 3
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_COMMENT = 4_000
_counts = Counter()
_lock = threading.Lock()


def record(code):
    """Accept only categorical status codes; never retain exception messages."""
    if not isinstance(code, str) or code not in CODES:
        return False
    with _lock:
        _counts[code] += 1
    return True


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9 ._()+-]{1,64}', value):
        raise ValueError('Invalid application version')
    return value


def _os_label():
    # Do not call platform.node(), or use distro labels that can contain a host name.
    system = platform.system()
    if system not in ('Windows', 'Linux', 'Darwin', 'FreeBSD'):
        system = 'Other'
    release = platform.release()
    version = platform.version() if system == 'Windows' else ''
    numbers = re.match(r'[0-9.]{1,32}', release)
    build = re.fullmatch(r'[0-9.]{1,32}', version)
    return ' '.join(x for x in (system, numbers[0] if numbers else '', build[0] if build else '') if x)


def report_text(version, comment=''):
    """Only nonprivate diagnostics plus the comment expressly supplied by the user."""
    if not isinstance(comment, str) or len(comment) > MAX_COMMENT:
        raise ValueError('Comment is too long')
    version = _version(version)
    with _lock:
        events = sorted(_counts.items())
    from idiomas import tr
    lines = [tr('SavePhoenix | Diagnóstico local / Local diagnostics'),
             tr('Versión / Version: {version}').format(version=version),
             tr('Sistema / OS: {system}').format(system=_os_label()), '',
             tr('Códigos de esta sesión / Status counts in this session:')]
    lines.extend(f'- {code}: {count}' for code, count in events)
    if not events:
        lines.append(tr('- Ninguno / None'))
    if comment.strip():
        lines.extend(('', tr('Comentario del usuario / User-provided comment:'), comment.strip()))
    return '\n'.join(lines) + '\n'


def _photo(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.suffix.casefold() not in {'.png', '.jpeg', '.jpg'}:
        raise ValueError('Only regular PNG and JPEG files are supported')
    if path.stat().st_size > MAX_PHOTO_BYTES:
        raise ValueError('Photo exceeds 5 MiB')
    with path.open('rb') as selected:
        data = selected.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise ValueError('Photo exceeds 5 MiB')
    if (path.suffix.casefold() == '.png' and len(data) >= 45
            and data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR')
            and data.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82')):
        return 'png', data
    if (path.suffix.casefold() in {'.jpg', '.jpeg'} and len(data) >= 12
            and data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')):
        return 'jpg', data
    raise ValueError('Photo content does not match PNG or JPEG')


def export_report(destination, version, comment='', photos=(), *, interruption=False, profiles=None):
    """Create a ZIP locally; preserve original images as-is using anonymous filenames."""
    if interruption and (photos or comment):
        raise ValueError('Minimal report only')
    report = interruption_text(version) if interruption else report_text(version, comment)
    return export_reviewed(destination, report, photos, profiles=profiles)


def export_reviewed(destination, report, photos=(), *, summary=None, profiles=None):
    """Write only the frozen text and attachments approved in the preview."""
    target = Path(destination)
    if target.suffix.casefold() != '.zip':
        raise ValueError('Select a .zip destination')
    photos = tuple(photos)
    if len(photos) > MAX_PHOTOS:
        raise ValueError('At most 3 photos are supported')
    attachments = [_photo(p) for p in photos]
    from ubicaciones import validate_feedback_path
    validate_feedback_path(target, profiles)
    # Exclusive open: a diagnosis must not replace any existing file.
    with target.open('xb') as stream:
        try:
            with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                archive.writestr('diagnostico.txt', report.encode('utf-8'))
                if summary:
                    archive.writestr('metricas.json', summary.encode('utf-8'))
                for i, (extension, body) in enumerate(attachments, 1):
                    archive.writestr(f'foto-{i:02d}.{extension}', body)
        except BaseException:
            # Close before attempting removal; Windows won't unlink a live handle.
            stream.close()
            target.unlink(missing_ok=True)
            raise
    return target


def draft_email(address, version):
    """Return a draft URL; no send, recipient auto-discovery or attachment upload."""
    if not isinstance(address, str) or len(address) > 254 or not re.fullmatch(
            r'[a-zA-Z0-9.!#$%&\x27*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+', address):
        raise ValueError('Enter one valid email address')
    version = _version(version)
    from idiomas import tr
    body = tr('Adjunto un diagnóstico de SavePhoenix. / I am attaching a SavePhoenix diagnostic report.\n\n[Revisar y adjuntar el ZIP manualmente / Review and attach the ZIP manually]')
    return 'mailto:' + quote(address, safe='@') + '?' + urlencode({
        'subject': tr('SavePhoenix {version} | Diagnóstico / Diagnostics').format(version=version), 'body': body,
    }, quote_via=quote)


def interruption_text(version):
    return f'SavePhoenix CURRENT_VERSION {_version(version)}\nPOSSIBLE_UNCLEAN_EXIT\n'


def _plain(info, kind):
    return (kind(info.st_mode) and not
            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def diagnostic_directory(directory):
    """Check from the filesystem root down. Only the final directory may be new."""
    if (not directory.is_absolute() or '..' in directory.parts
            or directory.anchor.startswith('//') or directory.drive.startswith('\\')):
        raise OSError('Invalid diagnostic directory')
    if os.name == 'nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(directory.anchor) != 3:
            raise OSError('Expected a fixed local drive')
    for component in (*reversed(directory.parents), directory):
        try:
            info = component.lstat()
        except FileNotFoundError:
            if component != directory:
                raise
            component.mkdir()
            info = component.lstat()
        if not _plain(info, stat.S_ISDIR):
            raise OSError('Invalid diagnostic directory')
    return directory


class RunMarker:
    """Held under the app instance lock. One state byte after a fixed signature."""
    prefix = b'SavePhoenix-run-v1:'
    # 0 clean, 1 running, 2 running with prior notice, 3 deferred after clean exit.
    def __init__(self, directory):
        self.pending = False
        self.stream = None
        try:
            path = diagnostic_directory(directory) / 'run-v1.state'
            try:
                stream = path.open('x+b', buffering=0)
            except FileExistsError:
                info = path.lstat()
                if not _plain(info, stat.S_ISREG) or info.st_nlink != 1:
                    return
                stream = path.open('r+b', buffering=0)
                self.stream = stream
                if not os.path.samestat(info, os.fstat(stream.fileno())):
                    self.close(False)
                    return
                data = stream.read(len(self.prefix)+2)
                if data not in [self.prefix+bytes([n]) for n in b'0123']:
                    self.close(False)
                    return
                pending = data[-1:] != b'0'
            else:
                self.stream = stream
                if stream.write(self.prefix) != len(self.prefix):
                    self.close(False)
                    return
                pending = False
            if self._set(b'2' if pending else b'1'):
                self.pending = pending
                return
        except (OSError, ValueError, ImportError, AttributeError):
            pass
        self.close(False)

    def _set(self, value):
        try:
            self.stream.seek(len(self.prefix))
            return self.stream.write(value) == 1
        except OSError:
            return False

    def discard(self):
        if self.pending and self.stream and self._set(b'1'):
            self.pending = False
        return not self.pending

    def close(self, normal):
        if self.stream:
            if normal:
                self._set(b'3' if self.pending else b'0')
            try:
                self.stream.close()
            except OSError:
                pass
            self.stream = None
