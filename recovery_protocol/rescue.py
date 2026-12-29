"""Independent salvage of current, previous and unfinished V2 materials only."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re

import rescate_local as local
from . import archive, classifier as c, pending, registry as r, retirement
from .classifier import require


@dataclass(frozen=True)
class Inventory:
    review: local.Review
    phase: str
    binding: str
    details: tuple  # aligned with sources: availability, correspondence, excluded entries


def _inspect(db,name,destination):
    """Validate all namespaces before reading any material. Never follow notice data."""
    games,owner,rows,legacy = c.read(db,name)
    require(len(rows)==1 and not legacy)
    profile,slots,op,phase,raw,seal = row = rows[0]
    require(phase in ('staging','prepared'))
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    require(not index.review and {phase} <= index.reasons[name] <= {phase,'previous','notice'})
    game = games[name]
    items = c.roots(game)
    require(c.keys(owner,items)==(profile,slots))
    record = json.loads(raw)
    keys = {'before','after','prior','version','source'}
    if phase=='prepared':
        keys.add('installed')
    require(c.encode(record)==raw and set(record)==keys)
    require(re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',record['version']))
    for key in ('before','after','source'):
        require(re.fullmatch('[0-9a-f]{64}',record[key]))
    for key in keys & {'prior','installed'}:
        values = record[key]
        require(type(values) is list and len(values)==len(items))
        require(all((key=='prior' and v is None) or re.fullmatch('[0-9a-f]{64}',v) for v in values))
    require(not local._reserved(destination))
    dest_pin = local._check(destination)
    require(destination.is_dir())
    previous = local._v2_previous(games,name,destination,items)
    local.validate_feedback_path(destination,games.values(),removable=True)
    require(c.context(owner,items,game)==record['before'])
    marker = c.paths(items)[0]
    temp,stages = r.staging(items,op)
    pairs,absent,_ = retirement._layout(games,game,items,op,record)
    require(r.retired_stages_clear((absent-{temp,*stages}) | {dst for _,dst,_ in pairs}))
    dbpath = Path(db.path).absolute()
    candidates = [destination,dbpath,temp,marker,*previous,*stages,*(p for p,_ in items)]
    chains = [c.footprint(p) for p in candidates]
    for i,chain in enumerate(chains):
        require(all(chain[-1] not in t and t[-1] not in chain for t in chains[:i]))
    for key,other in games.items():
        data,reserved = c.namespace(other,foreign=key!=name)
        data.append(c.footprint(c.foreign_location(Path(other['save']))))
        for root,_ in c.roots(other):
            require(not any(local._role(root,p) for p in (destination,*destination.parents)))
        # Own active roots are the final elements of candidates.
        protected = chains if key!=name else chains[:-len(items)]
        for chain in data + (reserved if key!=name else []):
            require(all(t[-1] not in chain and chain[-1] not in t for t in protected))
    stamps = [r._stamp(p) for p in candidates if p!=destination and p!=dbpath]
    if phase=='prepared':
        notices = [(p,pin) for p,(pin,_) in zip((temp,marker),stamps) if pin[-1]]
        require(len(notices)==1)
        path,pin = notices[0]
        require(c.digest([*row[:-1],pin])==seal)
        c.check_notice(path,pin,op,record)
    else:
        require(c.digest(row[:-1])==seal and stamps[1][0][-1] is None)
    sources = []
    for i,(root,kind) in enumerate(items):
        for role,path in [('active',root),('previous',previous[i]),('stage',stages[i])]:
            pin = local._check(path)
            logical = root.name if kind=='file' else None
            sources.append(local.Source(i,role,path,kind,logical,(),pin))
    binding = c.digest([c.physical_path(dbpath),owner,games,row,stamps])
    return games,phase,record,binding,dest_pin,sources


def _correspondence(source,record):
    # Reconstruct the classifier's postorder digest from already filtered entries.
    children = {}
    for entry in source.entries[1:]:
        children.setdefault(entry.relative.parent,[]).append(entry)
    def visit(entry):
        for child in children.get(entry.relative,()):
            yield from visit(child)
        yield (entry.relative.as_posix(),entry.pin[-1],entry.sha256)
    value = c.digest(list(visit(source.entries[0])))
    i = source.slot
    if source.role!='stage' and value==record['prior'][i]:
        return 'prior-match'
    if source.role!='previous' and 'installed' in record and value==record['installed'][i]:
        return 'prepared-match'
    return 'unproven' if source.role=='stage' and 'installed' not in record else 'different'


@contextmanager
def _watch(db,guard):
    # Reject even a change made inside a progress callback before reading more.
    path = Path(db.path).absolute()
    pin,device = c.physical_path(path),db.device
    with archive._reader(db) as conn:
        revision = conn.execute('PRAGMA data_version').fetchone()
        def checked():
            guard()
            require(db.device==device and Path(db.path).absolute()==path and
                    c.physical_path(path)==pin and conn.execute('PRAGMA data_version').fetchone()==revision)
        yield checked


def preview(db,name,destination,*,guard=lambda:None):
    with _watch(db,guard) as checked:
        return _inventory(db,name,destination,checked)


def _inventory(db,name,destination,guard):
    destination = Path(destination)
    guard()
    snapshot = _inspect(db,name,destination)
    games,phase,record,binding,pin,candidates = snapshot
    sources,details = [],[]
    for src in candidates:
        guard()
        excluded = []
        match = 'unproven'
        if src.pin[-1] is None:
            status = 'missing'
        elif not (src.path.is_dir() if src.kind=='folder' else src.path.is_file()):
            status = 'wrong-type'
        else:
            entries = local._tree(src.path,guard,{Path('.'):src.logical_name},excluded=excluded)
            src = src._replace(entries=entries)
            status = 'partial' if excluded else 'present'
            if not excluded:
                match = _correspondence(src,record)
        sources.append(src)
        details.append((status,match,tuple(excluded)))
    require(_inspect(db,name,destination)==snapshot)
    review = local.Review(name,local._context(games),destination,pin,tuple(sources),True)
    return Inventory(review,phase,binding,tuple(details))


def copy(db,inventory,*,confirm=None,guard=lambda:None,finalizing=lambda:None):
    """Consent covers every listed material, including unproven partial stages."""
    require(type(inventory) is Inventory)
    review = inventory.review
    name,dest = review.profile,review.destination
    def validate(check):
        require(preview(db,name,dest,guard=check)==inventory)
    def profiles():
        games,_,_,binding,pin,_ = _inspect(db,name,dest)
        require(binding==inventory.binding and pin==review.pin)
        return games
    validate(guard)
    require(any(e.sha256 for src in review.sources for e in src.entries))
    if confirm is None or confirm(inventory) is not True:
        raise PermissionError('confirmation-required')
    summary = [dict(status=status,comparison=match,excluded=len(excluded))
               for status,match,excluded in inventory.details]
    evidence = dict(binding=inventory.binding,phase=inventory.phase,inventory=summary,
                    purpose='independent-rescue-only')
    with _watch(db,guard) as checked:
        return local._copy_review(review,profiles,validate,checked,finalizing,evidence=evidence)
