"""Shared release identity. This module also runs on the packaging host."""
EDITION = 'Internacional 01'
VERSION = 'Beta privada - ' + EDITION


def portable_name(google_desktop=False):
    variant = '-Google-Test' if google_desktop else ''
    return f"SavePhoenix-BetaPrivada-{EDITION.replace(' ', '')}{variant}-Windows-x64.zip"
