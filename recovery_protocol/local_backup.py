"""Experimental sequential local backup only. No UI, transfer or monitor callbacks."""
from contextlib import closing, ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import monotonic
import uuid
import zipfile

from . import archive, classifier as c, coordination, lineage, metadata, pending, registry as r
from .classifier import require

PREFIX = 'local-backup/v1/'
EMPTY = 'local-backup-empty/v1/'


class ReviewRequired(ValueError):
    """An incomplete reservation is preserved for separate inspection."""


def _raw(conn,key):
    row = conn.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
    return row[0] if row else None


def _encode(intent):
    return c.encode([intent,c.digest(intent)])


def _chains(path):
    # Separate namespaces: textual containment survives replacement, physical
    # containment survives a rename. No stored value is used as a pathname.
    names = [c.digest(c.canonical(p)) for p in (*reversed(path.parents),path) if p.name]
    physical = [c.digest(node) for node in c.footprint(path)[1:]]
    require(names and len(names)==len(physical))
    return [names,physical]


def _configured(g):
    paths = [Path(g['cloud']),*(p for p,_ in c.roots(g)),Path(g['save'])]
    if g.get('mirror'):
        paths.append(Path(g['mirror']))
    if g.get('external') is not None:
        from intercambio import external_folder
        paths.append(external_folder(g['external']))
    return [_chains(c.foreign_location(p)) for p in set(paths)]


def _separate(left,right):
    for a in left:
        for b in right:
            for x,y in zip(a,b,strict=True):
                require(x[-1] not in y and y[-1] not in x)


def _reservations(conn,games,owner):
    name = owner[1]
    profile = c.digest(owner[:2])
    current = _configured(games[name])
    for key,raw in conn.execute("SELECT key,value FROM meta WHERE key GLOB 'local-backup/v1/*'"):
        parts = key[len(PREFIX):].split('/')
        try:
            obj,_ = json.loads(raw)
            claims = obj['claims']
            require(raw==_encode(obj) and obj['profile']==parts[0] and re.fullmatch('[0-9a-f]{64}',parts[0]))
            require(3<=len(parts)<=34 and len(claims)==len(parts)-1)
            require(parts[1:]==[obj['cache'],*obj['roots']])
            for leaf,(names,physical) in zip(parts[1:],claims,strict=True):
                require(names[-1]==leaf and len(names)==len(physical)>0)
                require(all(re.fullmatch('[0-9a-f]{64}',v) for v in names+physical))
        except (ValueError,TypeError,IndexError,KeyError) as exc:
            raise ReviewRequired('unverified reservation') from exc
        if parts[0]!=profile:
            _separate(current,claims)
        else:
            g = games[name]
            paths = [Path(g['cloud']),*(p for p,_ in c.roots(g))]
            require(parts[1:]==[c.digest(c.canonical(p)) for p in paths])
            for title,game in games.items():
                if title!=name:
                    _separate(_configured(game),claims)


def _paths(folder,intent):
    op = intent['operation']
    require(re.fullmatch('[0-9a-f]{32}',op))
    created = datetime.fromisoformat(intent['created'])
    require(created.tzinfo==timezone.utc and created.isoformat()==intent['created'])
    stamp = created.strftime('%Y%m%d-%H%M%S')
    return folder/f'.savephoenix-backup-{op}.partial',folder/f'PG-{stamp}-{op[:10]}.zip'


def _reserved(intent):
    require(set(intent)=={'phase','operation','created','profile','binding','parent','payload',
                          'history','cache','roots','claims'} and intent['phase']=='reserved')
    require(isinstance(intent['roots'],list) and 1<=len(intent['roots'])<=32)
    require(intent['parent'] is None or re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',intent['parent']))
    hashes = [intent[k] for k in ('profile','binding','payload','history')]
    for leaf,(names,physical) in zip([intent['cache'],*intent['roots']],intent['claims'],strict=True):
        require(names[-1]==leaf and len(names)==len(physical)>0)
        hashes.extend(names+physical)
    require(all(re.fullmatch('[0-9a-f]{64}',v) for v in hashes))


def _residue(stamp):
    pin,attrs = stamp
    require(attrs and stat.S_ISREG(attrs[0]) and attrs[-1]==1)
    return (c.digest(pin[-1]),*attrs)


def _terminal(intent,residue=None):
    body = dict(format='empty-backup-v1',reservation=intent)
    if residue is not None:
        identity,mode,size,mtime,ctime,links = residue
        require(re.fullmatch('[0-9a-f]{64}',identity) and
                all(type(x) is int for x in residue[1:]) and
                stat.S_ISREG(mode) and size>=0 and links==1)
        body.update(format='retained-partial-v1',residue=residue)
    return EMPTY+intent['operation'],_encode(body)


def _terminal_stamps(conn,owner,g,candidate=None,*,excluded=None):
    folder = Path(g['cloud'])
    current = _configured(g)
    profile = c.digest(owner[:2])
    stamps = {}
    for key,raw in conn.execute("SELECT key,value FROM meta WHERE key GLOB 'local-backup-empty/v1/*'"):
        try:
            body,_ = json.loads(raw)
            intent = body['reservation']
            _reserved(intent)
            residue = body.get('residue')
            require((key,raw)==_terminal(intent,residue))
            if residue is not None:
                require(all(residue[0] not in physical for _,physical in current))
                if excluded is not None:
                    require(residue[0] not in excluded)
                    excluded.add(residue[0])
            paths = _paths(folder,intent)
        except (ValueError,TypeError,KeyError,IndexError) as exc:
            raise ReviewRequired('unverified empty backup receipt') from exc
        if candidate:
            require(candidate['operation']!=intent['operation'])
        if profile!=intent['profile']:
            _separate(current,[intent['claims'][0]])
            continue
        require(_chains(folder)==intent['claims'][0])
        if candidate:
            require(_paths(folder,candidate)[1]!=paths[1])
        for p in paths:
            stamps[p] = r._stamp(p)
            if p==paths[0] and residue is not None:
                require(_residue(stamps[p])==tuple(residue))
            else:
                require(stamps[p][1] is None)
    return stamps


def _gate_stamps(db,owner,g):
    items = c.roots(g)
    paths = c.aliases(g,items)
    for p in {Path(g['save']),*(p for p,_ in items)}:
        notice,previous = c.paths([(p,'folder')])
        paths.update([notice,*previous,c.app.restore_marker(p)])
        paths.update(c.journal([(p,k)]) for k in ('file','folder'))
    paths.update(r.retired_stages(items,r._retired(db,c.keys(owner,items)[1])))
    stamps = {p:r._stamp(p) for p in paths}
    require(all(info is None for _,info in stamps.values()))
    return stamps


def _binding(db,owner,g):
    # A direct save file may be atomically replaced after publication.
    pins = [c.physical_path(p if k=='folder' else p.parent) for p,k in c.roots(g)]
    pins += [c.physical_path(Path(g['cloud'])),c.physical_path(Path(db.path).absolute())]
    require(all(pin[-1] for pin in pins))
    return c.digest([owner,g,pins])


def _same_profile(name,expected,games,owner):
    return (expected[1]==owner and c.encode(expected[1])==c.encode(owner)
            and c.encode(expected[0][name])==c.encode(games[name]))


def _context(db,name,conn,*,observed=False):
    games,owner = db._restore_context(conn,name)
    g = games[name]
    index = pending.inspect(db,expected=games,expected_owner=owner[2][0] if owner[2] else None)
    require(not index.automation_blocked(name))
    _reservations(conn,games,owner)
    _terminal_stamps(conn,owner,g)
    c.isolated(games,name)
    c.app.check_overlap(name,g,{k:v for k,v in games.items() if k!=name})
    _,folder = c.app.paths(g)
    require(g.get('game_key'))
    require(type(observed) is bool and g.get('pending_backup',False) is observed)
    if g.get('account') and owner[2] and owner[2][0]:
        require(g['account']==owner[2][0])
    return games,owner,_binding(db,owner,g)


def _interlock(db):
    # Always after the profile lock. Derive the same name across devices.
    identity = c.physical_path(Path(db.path).absolute())[-1]
    require(identity)
    return coordination.exclusive(db,c.digest(['retained-partials',identity])[:32])


def _sources(g,excluded):
    pins = {}
    for key,path in c.app.source_files(c.roots(g)):
        chain,attrs = r._stamp(path)
        require(attrs and stat.S_ISREG(attrs[0]) and attrs[-1]==1)
        require(key not in pins and c.digest(chain[-1]) not in excluded)
        pins[key] = (path,(chain,attrs))
    return pins


def _restored(conn,owner,g,source):
    # Only a completed V2 restore proves a deliberate non-head selection.
    # Observation may have added the pending bit since that exact commit.
    items = c.roots(g)
    profile,slots = c.keys(owner,items)
    require(metadata.receipt_schema(conn))
    # Completing an unchanged observation can also materialize False.
    candidates = (dict(g,pending_backup=False),{k:v for k,v in g.items() if k!='pending_backup'})
    contexts = {c.context(owner,items,candidate) for candidate in candidates}
    for receipt in conn.execute("SELECT * FROM retirement_v2 WHERE profile=? AND slots=? AND phase='retired'",
                                (profile,slots)):
        evidence,row = metadata._receipt(*receipt)
        if evidence['format']!='retirement-v2':continue
        record = json.loads(row[4])
        if (record['version']==g['id'] and record['source']==source and
                record['after'] in contexts):
            return True
    return False


def _history(g,exclude=None,*,excluded=(),conn,owner):
    folder = Path(g['cloud'])
    archives = lineage._inventory(folder)
    archives.pop(exclude,None)
    nodes,proofs = {},{}
    for p,stamp in archives.items():
        require(stamp[1] and stamp[1][-1]==1 and p.is_file())
        require(c.digest(stamp[0][-1]) not in excluded and r._stamp(p)==stamp)
        nodes[p.name] = c.app.verified_library_version(g,p,lambda:None)
        data = nodes[p.name]
        if 'parents' in data:
            parents = data['parents']
            require(len(set(parents))==len(parents))
            require(data.get('parent') is None or data['parent'] in parents)
        proofs[p.name] = c.state(p,'file')
        require(r._stamp(p)==stamp)
    heads,_ = c.app.archive_graph(archives,lambda p:nodes[p.name])
    current = g.get('id')
    if not nodes:
        require(not current and not g.get('base'))
        require('local_branch' not in g)
        return None,c.digest({}),False
    require(current in nodes and c.encode(nodes[current]['files'])==c.encode(g.get('base')))
    branch = len(heads)!=1 or current!=heads[0]
    if c.app.manual_data(g):
        require(len(heads)==1 and 'local_branch' not in g)
        return heads[0],c.digest(proofs),False
    if branch or 'local_branch' in g:
        require('account' not in g and not any(g.get(k) for k in ('mirror','external','drive_root','drive_folder')))
        if g.get('manual_restore') is True:
            require(_restored(conn,owner,g,proofs[current]))
        else:
            # Bind the selected child and every preserved ZIP, including sibling tips.
            others = {k:v for k,v in proofs.items() if k!=current}
            require(branch and current in heads and
                    g.get('local_branch')==c.digest([current,proofs[current],c.digest(others)]))
    return current,c.digest(proofs),branch


def _write(g,tmp,intent,files,check,pins):
    index = dict(files=files,parent=intent['parent'],created=intent['created'],
                 device=g.get('device') or 'PC',layout=c.app.layout(g),game_key=g['game_key'])
    c.app._validate_index(index)
    data = c.encode(index).encode()
    c.app._index_size(len(data))
    with tmp.open('xb') as stream:
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('index.json',data)
            require(pins.keys()==files.keys())
            for key,(source,stamp) in pins.items():
                check()
                require(r._stamp(source)==stamp)
                z.write(source,'data/'+key)
                require(r._stamp(source)==stamp)
        stream.flush()
        os.fsync(stream.fileno())
        require(os.path.samestat(tmp.lstat(),os.fstat(stream.fileno())))
    archive._sync(tmp.parent)


def _verify(g,path,intent):
    stamp = r._stamp(path)
    require(stamp[1] and stamp[1][-1]==1 and path.is_file())
    index = c.app.verified_library_version(g,path,lambda:None)
    require(index['parent']==intent['parent'] and 'parents' not in index
            and index['created']==intent['created'] and c.digest(index['files'])==intent['payload'])
    proof = c.state(path,'file')
    require(proof and stamp==r._stamp(path))
    return proof,index['files']


def _cas(db,name,key,old,new,context,observer,revision,stamps,updated=None,*,terminal=None,completion=None,guard=None):
    games,owner,binding = context
    path = Path(db.path).absolute()
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True,timeout=.05)) as conn,conn:
        conn.execute('PRAGMA synchronous=FULL')
        conn.execute('BEGIN IMMEDIATE')
        start = monotonic()
        metadata._profile_store(conn,db.device)
        require(observer.execute('PRAGMA data_version').fetchone()==revision)

        def write_guard():
            if completion is None:
                require(guard() is True and monotonic()-start<.15)

        def check(mapping,value):
            write_guard()
            current = db._restore_context(conn,name)
            require(_raw(conn,key)==value and current==(mapping,owner))
            require(_same_profile(name,current,mapping,owner))
            require(_binding(db,owner,context[0][name])==binding)
            if completion is not None:
                require(guard() is True)
                sources,archives,excluded = completion
                g = games[name]
                require(_sources(g,excluded)==sources)
                require(lineage._inventory(Path(g['cloud']))==archives)
                require(guard() is True)
            for p,stamp in stamps.items():
                require(monotonic()-start<.15 and r._stamp(p)==stamp)
            if completion is not None:require(guard() is True)
            write_guard()
            require(monotonic()-start<.15)

        check(games,old)
        if completion is not None:
            require(old is new is updated is terminal is None)
            require(games[name].get('pending_backup') is True)
            cleared = dict(games[name],pending_backup=False)
            cleared_json = c.encode(cleared)
            require(guard() is True)
            conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',
                         (cleared_json,db.device,name))
            require(guard() is True)
            games = {**games,name:cleared}
        elif terminal is not None:
            require(old is not None and new is None and updated is None)
            write_guard()
            conn.execute('INSERT INTO meta VALUES (?,?)',terminal)
            write_guard()
            conn.execute('DELETE FROM meta WHERE key=? AND value=?',(key,old))
            write_guard()
            require(_raw(conn,terminal[0])==terminal[1])
        elif updated is not None:
            require(new is None)
            conn.execute('UPDATE games SET profile=? WHERE device_id=? AND name=?',
                         (c.encode(updated),db.device,name))
            write_guard()
            conn.execute('DELETE FROM meta WHERE key=? AND value=?',(key,old))
            games = {**games,name:updated}
        elif old is None:
            conn.execute('INSERT INTO meta VALUES (?,?)',(key,new))
        else:
            conn.execute('UPDATE meta SET value=? WHERE key=? AND value=?',(new,key,old))
        require(conn.total_changes==(2 if updated is not None or terminal is not None else 1))
        check(games,new)
    if completion is not None:return cleared_json


def complete_observation(db,name,*,expected,guard,receipt=False):
    """Clear only a durable observation covered by the current verified head.
    Return the head, or the exact committed snapshot with receipt=True.
    The caller guards game closure. SQLite cannot fence external file writers.
    """
    require(type(receipt) is bool)
    prefix = PREFIX+c.digest([db.device,name])
    with coordination.exclusive(db,c.digest(prefix)[:32]) as lock, _interlock(db) as shared, archive._reader(db) as conn:
        require(guard() is True)
        revision = conn.execute('PRAGMA data_version').fetchone()
        context = _context(db,name,conn,observed=True)
        games,owner,binding = context
        g = games[name]
        require(expected[1]==owner and c.encode(expected[0][name])==c.encode(g))
        require(g.get('id') and g.get('base'))
        folder = Path(g['cloud'])
        items = c.roots(g)
        key = '/'.join([prefix,c.digest(c.canonical(folder)),*(c.digest(c.canonical(p)) for p,_ in items)])
        require(_raw(conn,key) is None)
        excluded = set()
        stamps = _terminal_stamps(conn,owner,g,excluded=excluded)
        stamps.update(_gate_stamps(db,owner,g))
        archives = lineage._inventory(folder)
        head,_,_ = _history(g,excluded=excluded,conn=conn,owner=owner)
        require(head==g['id'] and lineage._inventory(folder)==archives)
        require(all(p.is_file() for p,k in items if k=='file'))
        sources = _sources(g,excluded)
        require(len(sources)==len(g['base']) and c.app.local_files(g)==g['base'])
        require(_sources(g,excluded)==sources)
        require(guard() is True)
        lock()
        shared()
        require(_context(db,name,conn,observed=True)==context)
        row = _cas(db,name,key,None,None,context,conn,revision,stamps,
                   completion=(sources,archives,excluded),guard=guard)
        if receipt:
            require(row==c.encode(dict(g,pending_backup=False)))
            return BackupReceipt(head,'completed',row,(*owner[:3],tuple(owner[3])),binding)
        return head


@dataclass(frozen=True,slots=True,repr=False)
class BackupReceipt:
    """Operation snapshot only. Never evidence of current state.
    owner freezes restore_context's (device, name, account, relevant roots).
    Session uses (account, all root triples) and needs a separate adapter.
    """
    version: str
    outcome: str
    row_json: str
    owner: tuple
    original_binding: str


def backup(db,name,*,expected,guard,observed=False,receipt=False,fresh_only=False,reviewed=None):
    """expected is ProfileDB.restore_context(name). Return (version, outcome).
    A retry with a prepared intent consumes only that intent, never later progress.
    receipt=True returns a BackupReceipt instead of the pair.
    observed=True requires a durable pending flag and never clears it.
    fresh_only=True forbids taking over an intent left by another invocation.
    """
    require(type(observed) is bool and type(receipt) is bool and type(fresh_only) is bool)
    prefix = PREFIX+c.digest([db.device,name])
    with coordination.exclusive(db,c.digest(prefix)[:32]) as lock, archive._reader(db) as conn, ExitStack() as reads:
        shared = reads.enter_context(_interlock(db))

        def check():
            require(guard() is True)
            lock()
            shared()

        check()
        # The monitor's earlier inspection cannot exclude a peer while queued.
        if fresh_only and conn.execute("SELECT 1 FROM meta WHERE key GLOB ? LIMIT 1",
                                       (prefix+'/*',)).fetchone():
            raise ReviewRequired('existing local backup requires explicit review')
        context = _context(db,name,conn,observed=observed)
        games,owner,binding = context
        def result(row,outcome):
            if not receipt:return row['id'],outcome
            frozen_owner = (*owner[:3],tuple(owner[3]))
            return BackupReceipt(row['id'],outcome,c.encode(row),frozen_owner,binding)

        g = games[name]
        require(_same_profile(name,expected,games,owner))
        pins = None
        source_ids = set()
        baseline = set()
        _terminal_stamps(conn,owner,g,excluded=baseline)

        def exclusions():
            shared()
            latest = set()
            _terminal_stamps(conn,owner,g,excluded=latest)
            require(latest==baseline and source_ids.isdisjoint(latest))
            return latest

        def check_sources():
            require(_sources(g,exclusions())==pins)

        folder = Path(g['cloud'])
        roots = [c.digest(c.canonical(p)) for p,_ in c.roots(g)]
        cache = c.digest(c.canonical(folder))
        key = '/'.join([prefix,cache,*roots])
        old = _raw(conn,key)
        resumed = old is not None
        if reviewed is not None:
            # Bind consent under the same locks as publication. Never fall back to a fresh copy.
            from . import operations
            require(resumed and type(reviewed) is operations.View and reviewed.prepared_version)
            require(operations._inspect(db,name,conn)==reviewed)
        if resumed:
            require(not fresh_only)
            intent,_ = json.loads(old)
            if reviewed is not None:require(intent['operation']==reviewed.operation)
            if old!=_encode(intent) or intent['phase']!='prepared':
                raise ReviewRequired('incomplete or invalid local backup')
            fields = {'claims','profile','phase','binding','roots','cache','operation','created',
                      'parent','history','payload','proof'}
            if 'source_ids' in intent:
                ids = intent['source_ids']
                require(isinstance(ids,list) and ids and ids==sorted(set(ids)))
                require(all(re.fullmatch('[0-9a-f]{64}',v) for v in ids))
                source_ids.update(ids)
                fields.add('source_ids')
            else:
                # Legacy PREPARED has no proof of disjointness from a residue.
                require(not exclusions())
            require(set(intent)==fields)
            require(intent['binding']==binding and intent['cache']==cache and intent['roots']==roots)
        else:
            parent,history,branch = _history(g,excluded=exclusions(),conn=conn,owner=owner)
            pins = _sources(g,exclusions())
            source_ids.update(c.digest(chain[-1]) for _,(chain,_) in pins.values())
            for p,k in c.roots(g):
                check_sources()
                require(c.state(p,k) is not None)
            check_sources()
            files = c.app.local_files(g)
            check_sources()
            require(files and len(source_ids)==len(files))
            if files==g.get('base'):
                check()
                require(_context(db,name,conn,observed=observed)==context and _raw(conn,key) is None)
                require(_history(g,excluded=exclusions(),conn=conn,owner=owner)==(parent,history,branch))
                check_sources()
                require(c.app.local_files(g)==files)
                check_sources()
                if receipt:require(parent==g['id'])
                check()
                return result(g,'unchanged')
            claims = [_chains(p) for p in [folder,*(p for p,_ in c.roots(g))]]
            intent = dict(profile=c.digest(owner[:2]),claims=claims,phase='reserved',binding=binding,roots=roots,cache=cache,
                          operation=uuid.uuid4().hex,created=datetime.now(timezone.utc).isoformat(),
                          parent=parent,history=history,payload=c.digest(files))
        tmp,target = _paths(folder,intent)

        def inspect_pair(location):
            check()
            revision = conn.execute('PRAGMA data_version').fetchone()
            require(_context(db,name,conn,observed=observed)==context and _raw(conn,key)==old)
            stamps = lineage._inventory(folder)
            stamps.update(_gate_stamps(db,owner,g))
            stamps.update(_terminal_stamps(conn,owner,g,intent))
            for i,(p,k) in enumerate(c.roots(g),1):
                stamps[p] = r._stamp(p)
                attrs = stamps[p][1]
                names,physical = _chains(p)
                expected_names,expected_physical = intent['claims'][i]
                require(names==expected_names)
                if k=='file':
                    require(attrs is None or (stat.S_ISREG(attrs[0]) and attrs[-1]==1))
                    if intent['phase']=='prepared':
                        # The verified PG is now the source. Only the direct
                        # leaf can change between attempts, never its parents.
                        require(physical[:-1]==expected_physical[:-1])
                        continue
                else:
                    require(attrs and stat.S_ISDIR(attrs[0]))
                require(attrs and physical==expected_physical)
            for p in (folder,tmp,target):
                stamps[p] = r._stamp(p)
            require(all(bool(stamps[p][1])==(p==location) for p in (tmp,target)))
            parent,history,branch = _history(g,target,excluded=exclusions(),conn=conn,owner=owner)
            require((parent,history)==(intent['parent'],intent['history']))
            if location:
                require(c.digest(stamps[location][0][-1]) not in exclusions())
                proof,payload = _verify(g,location,intent)
                if intent['phase']=='prepared':
                    require(proof==intent['proof'])
                    if source_ids:
                        require(len(source_ids)==len(payload))
            check()
            require(_context(db,name,conn,observed=observed)==context and _raw(conn,key)==old)
            require(conn.execute('PRAGMA data_version').fetchone()==revision)
            require(all(r._stamp(p)==s for p,s in stamps.items()))
            exclusions()
            if pins is not None and location!=target:
                check_sources()
            return revision,stamps,(proof,payload,branch) if location else None

        def transition(location,new):
            nonlocal old
            rev,stamps,pair = inspect_pair(location)
            if location:
                new = dict(new,proof=pair[0])
            value = _encode(new)
            _cas(db,name,key,old,value,context,conn,rev,stamps,guard=guard)
            old = value
            return new

        if not resumed:
            transition(None,intent)
            check()
            require(_context(db,name,conn,observed=observed)==context and _raw(conn,key)==old)
            check_sources()
            _write(g,tmp,intent,files,check,pins)
            check_sources()
            require(c.app.local_files(g)==files)
            intent = transition(tmp,dict(intent,phase='prepared',source_ids=sorted(source_ids)))
        if r._stamp(tmp)[1]:
            revision,stamps,_ = inspect_pair(tmp)
            require(conn.execute('PRAGMA data_version').fetchone()==revision)
            require(all(r._stamp(p)==s for p,s in stamps.items()))
            exclusions()
            require(_same_profile(name,context,*db._restore_context(conn,name)))
            check()
            archive._move(tmp,target)
        archive._sync(folder)
        rev,stamps,(proof,base,branch) = inspect_pair(target)
        updated = dict(g,id=target.name,base=base)
        updated.pop('manual_restore',None)
        if branch:updated['local_branch'] = c.digest([target.name,proof,intent['history']])
        else:updated.pop('local_branch',None)
        if 'account' in g or g.get('mirror'):
            updated['pending_upload'] = True
        exclusions()
        # No more payload reads. A later receipt commit changes data_version,
        # checked under BEGIN IMMEDIATE before the final profile update.
        reads.close()
        _cas(db,name,key,old,None,context,conn,rev,stamps,updated,guard=guard)
        return result(updated,'reconciled' if resumed else 'created')
