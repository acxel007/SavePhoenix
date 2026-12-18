"""Read-only Windows process detection for SavePhoenix's game watcher."""

import ntpath
import os
import time


def _path_key(path):
    # Win32 can report a long path with an extended-length prefix.
    path = ntpath.normpath(os.fspath(path))
    if path[:8].lower() == '\\\\?\\unc\\':
        path = '\\\\' + path[8:]
    elif path.startswith('\\\\?\\'):
        path = path[4:]
    return ntpath.normcase(path)


def _resolved_key(path):
    # Canonicalize junctions and 8.3 aliases before comparing physical paths.
    return _path_key(os.path.realpath(path)) if os.name == 'nt' else _path_key(path)


def _match(paths, processes):
    """Compare requested paths to (basename, full path or None) observations."""
    keys = {p: _resolved_key(p) for p in paths}
    names = {p: {ntpath.basename(key), ntpath.basename(_path_key(p))} for p, key in keys.items()}
    observed = {}
    unknown = set()
    for name, image in processes:
        if image is None:
            unknown.add(ntpath.basename(_path_key(name)))
        else:
            observed[_resolved_key(image)] = True
    return {p: True if key in observed else None if names[p] & unknown else False
            for p, key in keys.items()}


def _windows_processes(wanted):
    import ctypes as ct
    from ctypes import wintypes as w

    class PROCESSENTRY32W(ct.Structure):
        _fields_ = [('dwSize', w.DWORD), ('cntUsage', w.DWORD),
                    ('th32ProcessID', w.DWORD), ('th32DefaultHeapID', ct.c_size_t),
                    ('th32ModuleID', w.DWORD), ('cntThreads', w.DWORD),
                    ('th32ParentProcessID', w.DWORD), ('pcPriClassBase', w.LONG),
                    ('dwFlags', w.DWORD), ('szExeFile', w.WCHAR * 260)]

    k32 = ct.WinDLL('kernel32', use_last_error=True)
    snapshot = k32.CreateToolhelp32Snapshot
    snapshot.argtypes = (w.DWORD, w.DWORD)
    snapshot.restype = w.HANDLE
    first = k32.Process32FirstW
    next_ = k32.Process32NextW
    for call in (first, next_):
        call.argtypes = (w.HANDLE, ct.POINTER(PROCESSENTRY32W))
        call.restype = w.BOOL
    open_process = k32.OpenProcess
    open_process.argtypes = (w.DWORD, w.BOOL, w.DWORD)
    open_process.restype = w.HANDLE
    query_path = k32.QueryFullProcessImageNameW
    query_path.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ct.POINTER(w.DWORD))
    query_path.restype = w.BOOL
    close = k32.CloseHandle
    close.argtypes = (w.HANDLE,)
    close.restype = w.BOOL

    h = snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if h in (None, ct.c_void_p(-1).value):
        raise ct.WinError(ct.get_last_error())
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ct.sizeof(e)
        ok = first(h, ct.byref(e))
        rows = []
        buf = ct.create_unicode_buffer(32768)
        while ok:
            name = e.szExeFile
            if ntpath.basename(_path_key(name)) in wanted:
                ph = open_process(0x1000, False, e.th32ProcessID)  # PROCESS_QUERY_LIMITED_INFORMATION
                path = None
                if ph:
                    try:
                        size = w.DWORD(len(buf))
                        if query_path(ph, 0, buf, ct.byref(size)):
                            path = buf.value
                    finally:
                        close(ph)
                rows.append((name, path))
            e.dwSize = ct.sizeof(e)
            ok = next_(h, ct.byref(e))
        if ct.get_last_error() != 18:  # ERROR_NO_MORE_FILES is the expected end
            raise ct.WinError(ct.get_last_error())
        return rows
    finally:
        close(h)


def snapshot(paths):
    """Original path keys -> True, False, or None (could not confirm)."""
    paths = tuple(dict.fromkeys(paths))
    if not paths:
        return {}
    if os.name != 'nt':
        return dict.fromkeys(paths)
    try:
        wanted = {ntpath.basename(key) for p in paths for key in (_path_key(p), _resolved_key(p))}
        return _match(paths, _windows_processes(wanted))
    except OSError:
        # A failed enumeration is not evidence that any game closed.
        return dict.fromkeys(paths)


class Watcher:
    """Emit one close per observed run, only after a confirmed quiet interval."""

    def __init__(self, quiet_seconds=7):
        self.quiet_seconds = max(0.0, float(quiet_seconds))
        self._runs = {}

    @property
    def waiting(self):
        return bool(self._runs)

    def update(self, states, now=None):
        if now is None:
            now = time.monotonic()
        for key in self._runs.keys() - states.keys():
            del self._runs[key]
        closed = []
        for key, state in states.items():
            if state is True:
                self._runs[key] = None
            elif key in self._runs:
                if state is None:
                    self._runs[key] = None
                elif state is False:
                    start = self._runs[key]
                    if start is None:
                        start = self._runs[key] = now
                    if now - start >= self.quiet_seconds:
                        closed.append(key)
                        del self._runs[key]
        return closed

