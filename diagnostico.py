"""Private-by-default diagnostic report. Explicit local export, no network."""

from collections import Counter
from pathlib import Path
import platform
import re
import threading
from urllib.parse import quote, urlencode
from zipfile import ZIP_DEFLATED, ZipFile


CODES = frozenset({
    'conflicto', 'sin_conexion', 'subida_pendiente', 'respaldo_pendiente',
    'error_base_datos', 'error_lectura', 'error_restauracion', 'error_sincronizacion',
    'cambios_locales', 'ejecutable_no_detectado', 'credenciales_no_disponibles',
    'error_inesperado',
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
    lines = ['SavePhoenix | Diagnóstico local / Local diagnostics',
             f'Versión / Version: {version}', f'Sistema / OS: {_os_label()}', '',
             'Códigos de esta sesión / Status counts in this session:']
    lines.extend(f'- {code}: {count}' for code, count in events)
    if not events:
        lines.append('- Ninguno / None')
    if comment.strip():
        lines.extend(('', 'Comentario del usuario / User-provided comment:', comment.strip()))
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


def export_report(destination, version, comment='', photos=()):
    """Create a ZIP locally; preserve original images as-is using anonymous filenames."""
    target = Path(destination)
    if target.suffix.casefold() != '.zip':
        raise ValueError('Select a .zip destination')
    report = report_text(version, comment)
    photos = tuple(photos)
    if len(photos) > MAX_PHOTOS:
        raise ValueError('At most 3 photos are supported')
    attachments = [_photo(p) for p in photos]
    # Exclusive open: a diagnosis must not replace any existing file.
    with target.open('xb') as stream:
        try:
            with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                archive.writestr('diagnostico.txt', report.encode('utf-8'))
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
    body = ('Adjunto un diagnóstico de SavePhoenix. / I am attaching a SavePhoenix diagnostic report.\n\n'
            '[Revisar y adjuntar el ZIP manualmente / Review and attach the ZIP manually]')
    return 'mailto:' + quote(address, safe='@') + '?' + urlencode({
        'subject': f'SavePhoenix {version} | Diagnóstico / Diagnostics', 'body': body,
    }, quote_via=quote)
