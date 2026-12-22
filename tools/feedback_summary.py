"""Offline maintainer tool for explicitly supplied SavePhoenix session exports."""
import json
import os
from collections import Counter
from pathlib import Path, PureWindowsPath
import stat
import sys

LIMIT = 64 * 1024
VERSIONS = ('Beta privada - Preparacion 01', 'Beta privada - Preparacion 02')
OPERATIONS = ('add', 'configure', 'backup', 'sync', 'restore', 'import')
RESULTS = ('ok', 'error', 'cancel')
BANDS = ('<1s', '1-5s', '5-30s', '30-120s', '120s+')


def _regular(info):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def read_local(name):
    path = Path(name)
    if (path.suffix.lower() != '.json' or '..' in path.parts
            or str(name).startswith(('//', '\\\\')) or '://' in str(name)):
        raise ValueError
    path = path.absolute()
    if os.name == 'nt':
        import ctypes
        if (len(path.drive) != 2 or ':' in str(path)[2:] or PureWindowsPath(path).is_reserved()
                or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3)):
            raise ValueError
    for parent in reversed(path.parents):
        info = parent.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError
    before = path.lstat()
    if not _regular(before) or before.st_size > LIMIT:
        raise ValueError

    def opener(target, flags):
        return os.open(target, flags | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))

    with open(path, 'rb', opener=opener) as stream:
        now = os.fstat(stream.fileno())
        if not _regular(now) or not os.path.samestat(before, now):
            raise ValueError
        return stream.read(LIMIT + 1)


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def parse(raw):
    # No valid field or value contains a bracket. Bound nesting before decoding.
    if len(raw) > LIMIT or raw.count(b'[') != 1 or raw.count(b'{') > 91:
        raise ValueError
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
    if (type(obj) is not dict or obj.keys() != {'version', 'totals'}
            or obj['version'] not in VERSIONS or type(obj['totals']) is not list
            or not 1 <= len(obj['totals']) <= 90):
        raise ValueError
    counts = {}
    for row in obj['totals']:
        if type(row) is not dict or row.keys() != {'operation', 'result', 'duration', 'count'}:
            raise ValueError
        op, result, band, n = (row[k] for k in ('operation', 'result', 'duration', 'count'))
        key = obj['version'], op, result, band
        if (op not in OPERATIONS or result not in RESULTS or band not in BANDS
                or type(n) is not int or n < 1 or key in counts):
            raise ValueError
        counts[key] = n
    if sum(counts.values()) > 1000:
        raise ValueError
    return counts


def render(counts, en):
    lines = ['Attempts only. Check for overlapping exports before interpreting totals.'
             if en else 'Solo intentos. Revisá posibles solapamientos antes de interpretar los totales.']
    titles = (('Add', 'Configure', 'Back up', 'Sync', 'Restore', 'Import') if en else
              ('Agregar', 'Configurar', 'Respaldar', 'Sincronizar', 'Restaurar', 'Importar'))
    labels = ('Success', 'Error', 'Cancelled') if en else ('Éxito', 'Error', 'Cancelación')
    for version, op in sorted({key[:2] for key in counts}):
        rows = [[counts[version, op, r, b] for b in BANDS] for r in RESULTS]
        total = sum(map(sum, rows))
        unit = 'attempts' if en else 'intentos'
        lines.append(f'\n{version} | {titles[OPERATIONS.index(op)]} | {unit} = {total}')
        lines.append(('Result | Count | Rate | ' if en else 'Resultado | Cantidad | Tasa | ')
                     + ' | '.join(BANDS))
        for label, row in zip(labels, rows):
            lines.append(f'{label} | {sum(row)} | {sum(row)/total:.1%} | ' + ' | '.join(map(str, row)))
    return '\n'.join(lines)


def main(args):
    en = args[:1] == ['--en']
    names = args[1:] if en else args
    totals = Counter()
    seen = set()
    try:
        if not names:
            raise ValueError
        for name in names:
            counts = parse(read_local(name))
            signature = frozenset(counts.items())
            if signature in seen:
                print('Identical summaries. Review separately before combining. No totals produced.'
                      if en else 'Resúmenes idénticos. Revisalos por separado antes de combinar. Sin totales.')
                return 3
            seen.add(signature)
            totals.update(counts)
    except (OSError, ValueError, OverflowError, RecursionError):
        print('Input rejected. No totals produced.' if en else 'Entrada rechazada. Sin totales.')
        return 2
    print(render(totals, en))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
