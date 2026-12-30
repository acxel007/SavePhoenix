"""Experimental local dispatch. One dispatcher per coordinator, no UI callbacks.

Future manual hook: Partidas._window.save after enabled and before legacy
backup. Return to the UI with (request.ticket, dispatcher.finish(request,future)) for explicit
adoption instead of running legacy save_settings or clearing pending here.
"""
from pathlib import Path
import stat
from threading import Event, Lock

import vigilancia
from . import local_backup as b
from .session import BackupRequest, _pin


def _image(raw):
    path = Path(raw)
    b.require(path.is_absolute() and '..' not in path.parts and path.suffix.lower()=='.exe')
    pin, info = b.r._stamp(path)
    b.require(info and stat.S_ISREG(info[0]) and info[-1]==1)
    return pin, info


def _run(db,request,raw,image,pins,invalid):
    expected = request.expected()
    row = expected[0][request.name]

    def physical():
        return (not invalid.is_set()
                and (db.device,b.c.physical_path(Path(db.path).absolute()))==request.ticket.identity
                and _image(raw)==image and b.c.encode(_pin(row))==pins)

    def closed():
        if not physical() or vigilancia.snapshot([raw]).get(raw) is not False:return False
        with b.archive._reader(db) as conn:
            _,_,_,account,_,roots,_ = b.metadata._snapshot(conn,db.device)
        return b.c.encode((account,roots))==b.c.encode(request.ticket.owner) and physical()

    b.require(closed())
    result = b.backup(db,request.name,expected=expected,guard=closed,
                      observed=request.observed,receipt=True)
    # Ordinary R2 CAS has no in-transaction callback. A late failure may
    # already be durable: inspect before retrying, never infer rollback.
    b.require(closed())
    return result


class Dispatcher:
    """UI must invalidate before changing waiting/conflicts/generation/context.
    Never fence external writers by assumption. Adopt only via Session after
    finish on the UI thread, without yielding between those two calls.
    """
    def __init__(self):
        self._lock = Lock()
        self._busy = {}

    def invalidate(self,request):
        with self._lock:
            flight = self._busy.get((request.ticket.identity,request.name))
            if flight and flight[0] is request:flight[1].set()

    def finish(self,request,future):
        """Consume this exact result once. Stale callbacks cannot free a retry."""
        key = request.ticket.identity,request.name
        with self._lock:
            flight = self._busy.get(key)
            if not flight or flight[0] is not request or flight[2] is not future:return None
            b.require(future.done())
            del self._busy[key]
            b.require(not flight[1].is_set())
        return future.result()

    def submit(self,executor,session,name):
        """Call on the session thread. Success stays reserved until finish."""
        db = session.db
        key = session.identity,name
        invalid = Event()
        with self._lock:
            if key in self._busy:raise BlockingIOError('backup busy')
            self._busy[key] = (None,invalid,None)

        def release(future):
            if future is not None and not future.cancelled() and future.exception() is None:return
            with self._lock:
                current = self._busy.get(key)
                if current and current[1] is invalid:del self._busy[key]

        try:
            raw = session.before[name].get('exe')
            b.require(type(raw) is str)
            image = _image(raw)
            pins = b.c.encode(session.pins[name])
            request = session.backup_request(name)
            b.require(type(request) is BackupRequest)
            row = request.expected()[0][name]
            b.require(row.get('exe')==raw and not row.get('trial') and row.get('mode')!='off')
            b.require(_image(raw)==image and b.c.encode(_pin(row))==pins)
            future = executor.submit(_run,db,request,raw,image,pins,invalid)
        except BaseException:
            release(None)
            raise
        with self._lock:self._busy[key] = (request,invalid,future)
        future.add_done_callback(release)
        return request,future
