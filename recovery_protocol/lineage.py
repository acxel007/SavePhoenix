"""Read-only diagnosis after an empty cancellation. No result authorizes backup."""
from dataclasses import dataclass
import json
from pathlib import Path
import re

from . import archive, classifier as c, closure, metadata, pending, registry as r
from .classifier import require


@dataclass(frozen=True)
class Report:
    status: str
    local: str = 'unknown'
    rule: str | None = None
    profile_id: str | None = None
    parent: str | None = None
    heads: tuple = ()
    versions: int = 0
    changed_since_close: bool | None = None
    fingerprint: str | None = None

    @property
    def next_step(self):
        if self.status in ('history-missing','history-unverified','base-mismatch',
                           'reference-required','source-changed'):
            return 'review-reference-or-independent-root'
        if self.status in ('would-branch','parent-mismatch','conflict'):
            return 'review-branches'
        if self.status=='aligned':
            return 'review-parent'
        if self.status in ('no-local-data','partial-local-data'):
            return 'review-locations'
        return 'review-context'


def _binding(db,name,op,conn):
    games,owner,rows,old = c.read(db,name)
    require(not rows and not old and db.device==owner[0])
    g = games[name]
    items = c.roots(g)
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    require(not index.blocked(name) and name in index.parent_review)
    c.isolated(games,name)
    c.validate_roots(g)
    c.app.check_overlap(name,g,{k:v for k,v in games.items() if k!=name})
    receipt = conn.execute('SELECT * FROM retirement_v2 WHERE operation=?',(op,)).fetchone()
    require(receipt and receipt[1:3]==c.keys(owner,items) and receipt[3]=='retired')
    evidence,row = metadata._receipt(*receipt)
    require(evidence['format']=='empty-staging-v2')
    require(evidence['order']==[c.digest(c.canonical(p)) for p,_ in items])
    require(evidence['notice']==c.paths(items)[0].name.rsplit('-',1)[1])
    record = json.loads(row[4])
    require(c.context(owner,items,g)==record['before'])
    for (p,k),identity in zip(items,evidence['identities'],strict=True):
        pin = c.physical_path(p)
        require(identity==[k,c.digest(pin[-2]),c.digest(pin[-1]) if pin[-1] else None])
    return games,owner,receipt,record


def _inventory(folder):
    # iterdir propagates enumeration errors. Reject ambiguous PG names.
    result = {}
    for p in folder.iterdir():
        if p.name.lower().startswith('pg-') and p.suffix.lower()=='.zip':
            require(re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',p.name))
            result[p] = r._stamp(p)
    return result


def _history(g,owner,items,record,archives,stats):
    nodes,proofs = {},{}
    source,current = record['version'],g.get('id')
    reference = {}
    for path,stamp in archives.items():
        require(r._stamp(path)==stamp)
        proof = c.state(path,'file',stats=stats)
        require(proof is not None)
        data = c.app.verified_library_version(g,path,lambda:None)
        require(c.state(path,'file')==proof)
        if path.name in (source,current):
            reference[path.name] = data['files']
        nodes[path.name] = {key:data[key] for key in ('parent','parents') if key in data}
        proofs[path.name] = proof
    if source not in nodes:
        return 'history-missing',(),proofs
    if proofs[source]!=record['source']:
        return 'source-changed',(),proofs
    target = dict(g,id=source,base=reference[source],manual_restore=True)
    require(c.context(owner,items,target)==record['after'])
    for data in nodes.values():
        parents = data.get('parents',[data.get('parent')] if data.get('parent') else [])
        require(len(set(parents))==len(parents))
        if any(parent not in nodes for parent in parents):
            return 'history-missing',(),proofs
    heads,_ = c.app.archive_graph(archives,lambda p:nodes[p.name])
    if not current or not g.get('base'):
        status = 'reference-required'
    elif current not in nodes:
        status = 'history-missing'
    elif g['base']!=reference[current]:
        status = 'base-mismatch'
    elif len(heads)!=1:
        status = 'conflict'
    elif heads[0]!=current:
        status = 'parent-mismatch' if c.app.manual_data(g) else 'would-branch'
    else:
        status = 'aligned'
    return status,tuple(heads),proofs


def _inspect(db,name,op,conn,*,proof=None):
    path = Path(db.path).absolute()
    pin = c.physical_path(path)
    revision = conn.execute('PRAGMA data_version').fetchone()
    binding = _binding(db,name,op,conn)
    games,owner,receipt,record = binding
    g = games[name]
    items = c.roots(g)
    folder = Path(g['cloud'])
    stats = {}
    try:
        cache = r._stamp(folder)
        archives = _inventory(folder)
        status,heads,proofs = _history(g,owner,items,record,archives,stats)
    except FileNotFoundError:
        return Report('history-missing')
    except Exception:
        return Report('history-unverified')
    if status in ('history-missing','source-changed'):
        return Report(status)
    require(_binding(db,name,op,conn)==binding)
    missing = [c.physical_path(p)[-1] is None for p,_ in items]
    manual = c.app.manual_data(g)
    if manual and not all(missing):
        c.app.check_manual_tree(g)
    actual = [c.state(p,k,stats=stats) for p,k in items]
    changed = actual!=record['prior']
    if any(missing):
        local = 'absent' if all(missing) else 'partial'
    else:
        files = c.app.local_files(g)
        local = ('empty' if not files else 'unknown-base' if status in ('base-mismatch','reference-required')
                 else 'unchanged' if files==g['base'] else 'pending')
    require(_binding(db,name,op,conn)==binding)
    require(r._stamp(folder)==cache and _inventory(folder)==archives)
    require(all(closure._stat(p.lstat())==closure._stat(st) for p,st in stats.items()))
    require(c.physical_path(path)==pin and conn.execute('PRAGMA data_version').fetchone()==revision)
    current = g.get('id')
    parent = (heads[0] if len(heads)==1 else None) if manual else current
    if current not in proofs:
        current = None
    if status=='aligned' and local in ('empty','absent','partial'):
        status = 'no-local-data' if local!='partial' else 'partial-local-data'
    if proof is not None:
        proof.update(binding=binding,revision=revision,pin=pin,stats=stats,cache=cache,
                     actual=actual,archives=proofs)
    fingerprint = c.digest([pin,owner,receipt,proofs,actual,c.context(owner,items,g)])
    return Report(status,local,'unique-head' if manual else 'profile-id',current,parent,
                  heads,len(archives),changed,fingerprint)


def review(db,name,operation):
    """Diagnose one explicit terminal receipt. Uncertainty never clears a veto."""
    try:
        with archive._reader(db) as conn:
            return _inspect(db,name,operation,conn)
    except Exception:
        return Report('context-unverified')
