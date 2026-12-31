"""Experimental explicit PREPARED continuation. No staging, cleanup or retry."""
from dataclasses import replace
import json
from pathlib import Path
from time import monotonic

from . import archive, classifier as c, closure, prepared, registry
from .classifier import require


class UnverifiedRestore(OSError):
    """A rename or CAS was attempted. Inspect durable evidence before any action."""


def _steps(plan, temp, marker):
    if plan.notice == 'temporary':
        plan = replace(plan, notice='final')
        yield temp, marker, plan
    for i, (active, previous, stage, state) in enumerate(plan.slots):
        if state == 'installed':
            continue
        if state == 'origin':
            row = (active, previous, stage, 'displaced')
            plan = replace(plan, slots=plan.slots[:i] + (row,) + plan.slots[i+1:])
            yield active, previous, plan
        row = (active, previous, stage, 'installed')
        plan = replace(plan, slots=plan.slots[:i] + (row,) + plan.slots[i+1:])
        yield stage, active, plan


def resume(db, name, reviewed, *, guard, confirm=None):
    """Return the committed operation ID only after durable readback."""
    require(type(reviewed) is prepared.Plan and 0 <= monotonic()-reviewed.issued <= 120)
    expected = prepared.plan(db, name)
    require(expected == reviewed)
    path = Path(db.path).absolute()
    pin = c.physical_path(path)
    games, owner, rows, _ = c.read(db, name)
    require(c.digest([pin, owner, games, rows[0]]) == expected.context)
    items = c.roots(games[name])
    op = expected.operation
    marker, previous = c.paths(items)
    temp = registry.staging(items, op)[0]
    notice = temp if expected.notice == 'temporary' else marker
    notice_pin = c.physical_path(notice)
    raw = rows[0][4]
    attempted = False

    def validate():
        require(prepared.plan(db, name) == expected)

    def guarded():
        validate()
        require(guard() is True)
        validate()

    try:
        with archive._notice_lock(op, notice):
            guarded()
            require(confirm is not None and confirm(reviewed) is True)
            validate()
            require(0 <= monotonic()-reviewed.issued <= 120)
            for src, dst, following in _steps(expected, temp, marker):
                guarded()
                source = c.physical_path(src)
                require(src.parent == dst.parent and source[-1][0] == source[-2][0])
                require(c.physical_path(dst)[-1] is None)
                attempted = True
                archive._move(src, dst)
                archive._sync(dst.parent)
                require(c.physical_path(dst) == source)
                expected = following
                guarded()

            # Include renames completed before a crash but not necessarily synced.
            for parent in {p.parent for p, _ in items}:
                archive._sync(parent)
            guarded()
            attempted = True
            registry.commit(db, name, op, expected.version, raw, notice_pin, guard=guarded, cas_guard=guard)
            after = c.read(db, name)
            require(c.physical_path(path) == pin and after[1] == owner)
            require(after[2][0][2:5] == (op, 'committed', raw))
            # Only this immediate acknowledgement requires the installed bytes.
            # Later inspection of COMMITTED must allow subsequent gameplay.
            record = json.loads(raw)
            prior = [(p,k) for p,(_,k) in zip(previous, items, strict=True)]
            source = Path(games[name]['cloud']) / expected.version
            evidence = [*items, *prior, (source, 'file')]
            states = [*record['installed'], *record['prior'], record['source']]
            pins = [c.physical_path(p) for p,_ in evidence]
            stats = {}
            require([c.state(p,k,stats=stats) for p,k in evidence] == states)
            require(c.assess(after, name) == c.COMMITTED)
            require(guard() is True)
            require([c.state(p,k) for p,k in evidence] == states)
            require(c.read(db, name) == after and c.physical_path(path) == pin)
            c.check_notice(marker, notice_pin, op, record)
            require([c.physical_path(p) for p,_ in evidence] == pins)
            require(all(closure._stat(p.lstat()) == closure._stat(st) for p,st in stats.items()))
            return op
    except Exception as exc:
        if attempted:
            raise UnverifiedRestore('pending-review') from exc
        raise
