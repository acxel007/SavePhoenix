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


def _closed_guard(db,request,raw,image,pins,invalid):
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

    return closed


def review_reservation(db,request,gate,guard):
    from . import operations, empty_backup as empty
    name=request.name
    b.require(guard() is True and operations.inspect(db,name)==gate)
    try:
        choice=empty.review(db,name,observed=request.observed)
    except b.ReviewRequired:
        choice=empty.review_partial(db,name,observed=request.observed)
    b.require(choice.operation==gate.operation and guard() is True and operations.inspect(db,name)==gate)
    return choice


def resolve_reservation(db,request,gate,guard,choice,*,consent=False):
    from . import operations, empty_backup as empty
    name=request.name
    b.require(consent is True and choice.name==name and choice.observed is request.observed and choice.operation==gate.operation)
    action=empty.retain if type(choice) is empty.PartialReview else empty.cancel
    def confirm(fresh):
        return fresh==choice and operations.inspect(db,name)==gate
    b.require(action(db,choice,guard=guard,confirm=confirm)==choice.operation)
    b.require(guard() is True and empty.recorded(db,choice))
    final=operations.inspect(db,name)
    b.require(final.fingerprint and final.reasons==({'pending-backup'} if request.observed else set()))
    return final


def _run(db,request,raw,image,pins,invalid,complete,fresh_only,reviewed):
    expected=request.expected()
    closed=_closed_guard(db,request,raw,image,pins,invalid)
    b.require(closed())
    if complete:
        result = b.complete_observation(db,request.name,expected=expected,guard=closed,receipt=True)
    else:
        result = b.backup(db,request.name,expected=expected,guard=closed,
                          observed=request.observed,receipt=True,fresh_only=fresh_only,reviewed=reviewed)
    # Ordinary R2 CAS has no in-transaction callback. A late failure may
    # already be durable: inspect before retrying, never infer rollback.
    b.require(closed())
    return result


class InvalidatedBackup(ValueError):
    """Worker succeeded but the coordinator invalidated its context."""


class Dispatcher:
    """UI must invalidate before changing waiting/conflicts/generation/context.
    Serialize submit and finish on the session thread. In the same UI turn
    (no yielding or dialogs), adopt the receipt or mark a conflict on worker
    or adoption failure. Inspect durable state before retrying: a lost ACK
    may follow commit. Never use a global save to resolve uncertainty.
    """
    def __init__(self):
        self._lock = Lock()
        self._busy = {}

    def invalidate(self,request):
        with self._lock:
            flight = self._busy.get((request.ticket.identity,request.name))
            if flight and flight[0] is request:flight[1].set()

    def finish(self,request,future):
        """Consume once on the UI thread. Only stale callbacks return None.
        A matching unfinished future stays reserved. Worker errors and
        cancellation take priority over subsequent invalidation.
        """
        key = request.ticket.identity,request.name
        with self._lock:
            flight = self._busy.get(key)
            if not flight or flight[0] is not request or flight[2] is not future:return None
            b.require(future.done())
            try:
                receipt = future.result()
                if flight[1].is_set():raise InvalidatedBackup('backup context changed')
                return receipt
            finally:
                del self._busy[key]

    def submit(self,executor,session,name,*,complete=False,fresh_only=False,reviewed=None):
        """Call on the session thread. Every future stays reserved until finish."""
        # Adopt any prior backup first. Completion always takes a fresh ticket.
        b.require(type(complete) is bool and type(fresh_only) is bool and not (complete and fresh_only))
        b.require(reviewed is None or not (complete or fresh_only))
        db = session.db
        key = session.identity,name
        invalid = Event()
        with self._lock:
            if key in self._busy:raise BlockingIOError('backup busy')
            self._busy[key] = (None,invalid,None)

        try:
            raw = session.before[name].get('exe')
            b.require(type(raw) is str)
            image = _image(raw)
            pins = b.c.encode(session.pins[name])
            request = session.backup_request(name)
            b.require(type(request) is BackupRequest)
            b.require(not complete or request.observed is True)
            row = request.expected()[0][name]
            b.require(row.get('exe')==raw and not row.get('trial') and row.get('mode')!='off')
            b.require(_image(raw)==image and b.c.encode(_pin(row))==pins)
            future = executor.submit(_run,db,request,raw,image,pins,invalid,complete,fresh_only,reviewed)
        except BaseException:
            with self._lock:del self._busy[key]
            raise
        with self._lock:self._busy[key] = (request,invalid,future)
        return request,future
