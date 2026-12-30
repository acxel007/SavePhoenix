"""Experimental local dispatch. One dispatcher per coordinator, no UI callbacks.

Future manual hook: Partidas._window.save after enabled and before legacy
backup. Return to the UI with (request.ticket, future.result()) for explicit
adoption instead of running legacy save_settings or clearing pending here.
"""
from pathlib import Path
import stat
from threading import Lock

import vigilancia
from . import local_backup as b
from .session import BackupRequest


def _image(raw):
    path = Path(raw)
    b.require(path.is_absolute() and '..' not in path.parts and path.suffix.lower()=='.exe')
    pin, info = b.r._stamp(path)
    b.require(info and stat.S_ISREG(info[0]) and info[-1]==1)
    return pin, info


def _run(db,request,raw,image):
    def closed():
        # Unknown, a missing key or a failed probe must never count as closed.
        return ((db.device,b.c.physical_path(Path(db.path).absolute()))==request.ticket.identity
                and _image(raw)==image and vigilancia.snapshot([raw]).get(raw) is False
                and _image(raw)==image)

    return b.backup(db,request.name,expected=request.expected(),guard=closed,
                    observed=request.observed,receipt=True)


class Dispatcher:
    def __init__(self):
        self._lock = Lock()
        self._busy = set()

    def submit(self,executor,session,name):
        """Call on the session thread. Busy lasts through queueing and execution."""
        db = session.db
        key = session.identity,name
        with self._lock:
            if key in self._busy:raise BlockingIOError('backup busy')
            self._busy.add(key)

        def release(_):
            with self._lock:self._busy.remove(key)

        try:
            raw = session.before[name].get('exe')
            b.require(type(raw) is str)
            image = _image(raw)
            request = session.backup_request(name)
            b.require(type(request) is BackupRequest)
            row = request.expected()[0][name]
            b.require(row.get('exe')==raw and not row.get('trial') and row.get('mode')!='off')
            future = executor.submit(_run,db,request,raw,image)
        except BaseException:
            release(None)
            raise
        future.add_done_callback(release)
        return request,future
