"""The language setting is independent of profiles, backups and Drive keys."""
import json
import locale
import os
import tempfile
from pathlib import Path

names = {'es': 'Español', 'en': 'English', 'pt': 'Português (Brasil)', 'fr': 'Français', 'de': 'Deutsch', 'zh-CN': '简体中文', 'ja': '日本語'}
catalog = json.loads(Path(__file__).with_name('mensajes.json').read_text(encoding='utf-8'))
settings = Path.home() / '.savephoenix-lang'

def detect():
    try:
        value = settings.read_text(encoding='ascii').strip()
        if value in names:
            return value
    except (OSError, UnicodeError):
        pass
    try:
        if os.name == 'nt':
            import ctypes
            value = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), '')
        else:
            value = locale.getlocale()[0] or ''
        tag = value.replace('_', '-').lower()
        if tag in ('zh-cn', 'zh-sg', 'zh-hans') or tag.startswith('zh-hans-'):
            return 'zh-CN'
        code = value[:2].lower()
        return code if code in names else 'es'
    except (ValueError, AttributeError, OSError):
        return 'es'

current = detect()

def select(code):
    global current
    if code not in names:
        raise ValueError(code)
    with tempfile.NamedTemporaryFile(dir=settings.parent, delete=False) as out:
        tmp = Path(out.name)
        out.write(code.encode('ascii'))
    try:
        tmp.replace(settings)
        current = code
    finally:
        tmp.unlink(missing_ok=True)

def tr(key):
    if current == 'es':
        return key
    return catalog.get(key, {}).get(current, key)
