"""Offline rescue of explicitly reviewed local trees. Never interprets a journal."""
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
from typing import NamedTuple
import uuid
import zipfile

from ubicaciones import (check_private_name, physical_path, roots,
                         validate_feedback_path, validate_manual_path)


class UnverifiedRescue(OSError):
    """The name was published, but its contents or context cannot be certified."""
    def __init__(self,path):
        self.path=path
        super().__init__('unverified-rescue')


class Entry(NamedTuple):
    relative: Path
    pin: tuple
    size: int
    sha256: str | None


class Source(NamedTuple):
    slot: int
    role: str
    path: Path
    kind: str
    logical_name: str | None
    entries: tuple
    pin: tuple


class Review(NamedTuple):
    profile: str
    context: str
    destination: Path
    pin: tuple
    sources: tuple
    v2: bool = False


def _check(path, *, allow_missing=False):
    try:
        validate_manual_path(path, removable=True)
        pin=physical_path(path)
    except FileNotFoundError:
        if not allow_missing:raise
        # Pin through the first absent component. Never probe descendants
        # of that component. Drive roots must themselves be accessible.
        for ancestor in reversed(path.parents):
            prefix=physical_path(ancestor)
            if prefix[-1] is None:
                if ancestor==Path(path.anchor):raise
                validate_manual_path(ancestor,removable=True)
                pin=prefix+(None,)*(len(path.parts)-len(ancestor.parts))
                break
        else:raise
    for part in path.parts[1:]:
        check_private_name(part)
        if (part.casefold() in {'google drive','googledrive','my drive','mi unidad',
                                'dropbox','.savephoenix-imports','icloud drive'}
                or ':' in part or '\\' in part or part.endswith((' ','.'))):
            raise ValueError('unsafe-path')
    return pin


def _role(root, path):
    if path == root:
        return 'active'
    if root.parent != path.parent or not path.name.startswith(root.name+'.'):
        return None
    tail = path.name[len(root.name):]
    if re.fullmatch(r'\.previa-(?:[a-f0-9]{8}|[a-f0-9]{16})',tail):
        return 'previous'
    if re.fullmatch(r'\.interrumpida-[a-f0-9]{10}',tail):
        return 'displaced'


def _overlap(a,b):
    a,b=a.resolve(),b.resolve()
    return a.is_relative_to(b) or b.is_relative_to(a)


def _file(path, pin, guard, out=None, logical_name=None):
    digest=hashlib.sha256()
    if physical_path(path)!=pin:
        raise ValueError('source-changed')
    with path.open('rb') as f:
        before=os.fstat(f.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or
                (before.st_dev,before.st_ino)!=pin[-1]):
            raise ValueError('unsafe-file')
        from Partidas import check_save_payload
        name=logical_name or path.name
        # Check the original suffix first. A prefixed native ZIP can also
        # have an opaque extension and no PK signature at offset zero.
        if not check_save_payload(name,f) and zipfile.is_zipfile(f):
            f.seek(0)
            check_save_payload(name+'.zip',f)
        f.seek(0)
        while True:
            guard()
            chunk=f.read(1024*1024)
            if not chunk:break
            digest.update(chunk)
            if out is not None and out.write(chunk)!=len(chunk):
                raise OSError('short-write')
        if f.tell()!=before.st_size or os.fstat(f.fileno()).st_mtime_ns!=before.st_mtime_ns:
            raise ValueError('source-changed')
    if physical_path(path)!=pin:raise ValueError('source-changed')
    return before.st_size,digest.hexdigest()


def _tree(root,guard,names=None,*,excluded=None):
    def walk(path):
        guard()
        pin=physical_path(path)
        info=path.lstat()
        relative=path.relative_to(root)
        if stat.S_ISDIR(info.st_mode):
            yield Entry(relative,pin,0,None)
            seen=set()
            for child in sorted(path.iterdir()):
                try:
                    check_private_name(child.name)
                except (ValueError, PermissionError):
                    if excluded is None:raise
                    excluded.append((child.relative_to(root),'private'))
                    continue
                key=child.name.casefold()
                if (key in seen or ':' in key or '\\' in key or key.endswith((' ','.'))
                        or key.startswith('.savephoenix-')):
                    raise ValueError('unsafe-entry')
                seen.add(key)
                yield from walk(child)
        elif stat.S_ISREG(info.st_mode) and info.st_nlink==1:
            logical=(names or {}).get(relative)
            if excluded is None:
                yield Entry(relative,pin,*_file(path,pin,guard,logical_name=logical))
                if physical_path(path)!=pin:raise ValueError('source-changed')
                return
            from Partidas import check_save_name
            try:
                check_save_name(logical or path.name)
            except (ValueError,PermissionError):
                excluded.append((relative,'policy'))
                return
            cancelled=False
            def checked():
                nonlocal cancelled
                try:guard()
                except Exception:
                    cancelled=True
                    raise
            try:
                entry=Entry(relative,pin,*_file(path,pin,checked,logical_name=logical))
            except (ValueError,OSError,zipfile.BadZipFile):
                if cancelled or physical_path(path)!=pin:raise
                excluded.append((relative,'unverified'))
                return
            yield entry
        else:
            raise ValueError('unsafe-entry')
        if physical_path(path)!=pin:raise ValueError('source-changed')
    return tuple(walk(root))


def foreign_location(path):
    """For exclusion only. Verify each prefix before reducing a parent step."""
    if not path.is_absolute():raise ValueError('unsafe-path')
    if '..' not in path.parts:return path
    prefix=Path(path.anchor)
    for part in path.parts[1:]:
        if part=='..':
            if physical_path(prefix)[-1] is None or not prefix.is_dir():
                raise ValueError('unsafe-path')
            prefix=prefix.parent
        else:
            prefix/=part
    return prefix


def footprint(path):
    """Identity of each prefix, including absent leaves under aliased parents."""
    if not path.is_absolute() or '..' in path.parts:raise ValueError('unsafe-path')
    chain=[]
    for prefix in (*reversed(path.parents),path):
        try:
            st=prefix.lstat()
        except FileNotFoundError:
            if not chain:raise ValueError('unsafe-path') from None
            chain.append((chain[-1],os.path.normcase(prefix.name)))
        else:
            if not st.st_ino or stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&1024:
                raise ValueError('unsafe-path')
            chain.append((st.st_dev,st.st_ino))
    return chain


def _reserved(path):
    return any(part.casefold().startswith('.savephoenix-v2-') for part in path.parts)


def _v2_previous(profiles,name,destination,locations):
    # Standalone opt-in only. No journal parsing or registry access.
    from recovery_protocol import classifier as c
    from ubicaciones import validate_roots
    c.isolated(profiles,name)
    validate_roots(profiles[name])
    dest=c.footprint(destination)
    _,previous=c.paths(locations)
    for key,profile in profiles.items():
        data,reserved=c.namespace(profile,foreign=key!=name)
        if any(dest[-1] in chain or chain[-1] in dest for chain in data+reserved):
            raise ValueError('protected-destination')
    return previous


def preview(profiles,name,destination,extras=(),*,guard=lambda:None,v2=False):
    """Profiles is a complete current mapping. Extras are exact user picks."""
    guard()
    destination=Path(destination)
    if _reserved(destination):raise ValueError('protected-destination')
    pin=_check(destination)
    if not destination.is_dir():raise ValueError('choose-existing-folder')
    locations=roots(profiles[name])
    previous=_v2_previous(profiles,name,destination,locations) if v2 else ()
    # save can disagree with locations. Always exclude both, even for an
    # unselected V2 previous sibling. Do not open any tree until all pass.
    foreign=[footprint(foreign_location(Path(g['save']))) for key,g in profiles.items() if key!=name]
    def exclude(path):
        chain=footprint(path)
        if any(chain[-1] in other or other[-1] in chain for other in foreign):
            raise ValueError('protected-path')
    exclude(destination)
    for sibling in previous:exclude(sibling)
    validate_feedback_path(destination,profiles.values(),removable=True)
    protected=[p for profile in profiles.values() for p,_ in roots(profile)]
    for base in protected:
        if any(_role(base,p) for p in (destination,*destination.parents)):
            raise ValueError('protected-destination')
    blocked=[]
    for key,profile in profiles.items():
        if key!=name:blocked.extend(p for p,_ in roots(profile))
        blocked.extend(Path(profile[k]) for k in ('cloud','mirror') if profile.get(k))
        if profile.get('external') is not None:
            from intercambio import external_folder
            blocked.append(external_folder(profile['external']))
    for p in blocked:
        if _overlap(destination,p):raise ValueError('protected-destination')
    selected=[p for p,_ in locations]+[Path(p) for p in extras]
    if len(set(selected))!=len(selected):raise ValueError('duplicate')
    checked=[]
    for path in selected:
        if _reserved(path):
            # Only the exact sibling of this slot can be an explicit extra.
            match=[(i,'previous',locations[i][1]) for i,p in enumerate(previous) if p==path]
        else:
            match=[(i,_role(p,path),kind) for i,(p,kind) in enumerate(locations) if _role(p,path)]
        if len(match)!=1:raise ValueError('unrelated')
        slot,role,kind=match[0]
        source_pin=_check(path,allow_missing=role=='active')
        logical=locations[slot][0].name if kind=='file' else None
        if kind=='file':
            from Partidas import check_save_name
            check_save_name(logical)
        if any(_role(p,a) for p in blocked for a in (path,*path.parents)):
            raise ValueError('protected-source')
        if (any(_overlap(path,p) for p in blocked+[destination]) or
                any(_overlap(path,p) for p in selected if p!=path)):
            raise ValueError('overlap')
        exclude(path)
        checked.append((slot,role,path,kind,logical,source_pin))
    sources=[]
    for slot,role,path,kind,logical,source_pin in checked:
        if source_pin[-1] is None:
            if role!='active':raise ValueError('missing-selection')
            entries=()
        else:
            if not (path.is_dir() if kind=='folder' else kind=='file' and path.is_file()):
                raise ValueError('wrong-type')
            entries=_tree(path,guard,{Path("."):logical})
        sources.append(Source(slot,role,path,kind,logical,entries,source_pin))
    if not any(e.sha256 for s in sources for e in s.entries):raise ValueError('no-files')
    return Review(name,_context(profiles),destination,pin,tuple(sources),v2)


def _context(profiles):
    return hashlib.sha256(json.dumps(profiles,sort_keys=True,default=str).encode()).hexdigest()


def _publish(stage,target):
    if os.name=='nt':
        stage.rename(target)  # Windows rename fails if target exists
    elif sys.platform=='linux':
        rename=ctypes.CDLL(None,use_errno=True).renameat2
        if rename(-100,os.fsencode(stage),-100,os.fsencode(target),1):
            code=ctypes.get_errno()
            raise OSError(code,os.strerror(code))
    else:raise OSError(errno.ENOTSUP,'exclusive rename unavailable')


def rescue(review,current_profiles,*,confirmed,guard=lambda:None,finalizing=lambda:None):
    """Recheck the immutable preview, copy, independently verify, publish once."""
    if confirmed is not True:raise PermissionError('confirmation-required')
    dest=review.destination
    extras=[s.path for s in review.sources if s.role!='active']
    def validate(check):
        if preview(current_profiles(),review.profile,dest,extras,guard=check,v2=review.v2)!=review:
            raise ValueError('review-changed')
    return _copy_review(review,current_profiles,validate,guard,finalizing)


def _copy_review(review,current_profiles,validate,guard,finalizing,*,evidence=None):
    dest=review.destination
    validate(guard)
    if sum(e.size for s in review.sources for e in s.entries)>shutil.disk_usage(dest).free:
        raise OSError(errno.ENOSPC,'insufficient space')
    stage=Path(tempfile.mkdtemp(dir=dest,prefix='.rescue-partial-'))
    pin=physical_path(stage)
    def safe():
        if physical_path(stage)!=pin or physical_path(dest)!=review.pin:
            raise ValueError('destination-changed')
    directories={stage:pin}
    expected={}
    manifest=[]
    names={}
    # Private partial directories are intentionally never recursively removed.
    for i,source in enumerate(review.sources):
        group=f'set-{i:04}'
        if source.logical_name:names[Path(group)]=source.logical_name
        files=[]
        for entry in source.entries:
            guard()
            safe()
            rel=Path(group)/entry.relative
            target=stage/rel
            if physical_path(target.parent)!=directories[target.parent]:raise ValueError('destination-changed')
            if physical_path(target)[-1] is not None:raise FileExistsError()
            if entry.sha256 is None:
                target.mkdir()
                directories[target]=physical_path(target)
            else:
                with target.open('xb') as out:
                    result=_file(source.path/entry.relative,entry.pin,guard,out,source.logical_name)
                    if result!=(entry.size,entry.sha256):raise ValueError('source-changed')
                    out.flush()
                    os.fsync(out.fileno())
                files.append(dict(key=hashlib.sha256(entry.relative.as_posix().encode()).hexdigest(),
                                  bytes=entry.size,sha256=entry.sha256))
            expected[rel]=(entry.size,entry.sha256)
        manifest.append(dict(path=group,slot=source.slot,role=source.role,kind=source.kind,
                             missing=not source.entries,files=files))
    document=dict(format='SavePhoenix-local-rescue',version=1,sets=manifest)
    if evidence is not None:
        document.update(version=2,evidence=evidence)
        for group,detail in zip(manifest,evidence['inventory']):
            group['missing']=detail['status']=='missing'
    data=json.dumps(document).encode()
    safe()
    with (stage/'manifest.json').open('xb') as f:
        if f.write(data)!=len(data):raise OSError('short-write')
        f.flush()
        os.fsync(f.fileno())
    expected[Path('manifest.json')]=(len(data),hashlib.sha256(data).hexdigest())
    safe()
    guard()

    def context():
        profiles=current_profiles()
        if _context(profiles)!=review.context or _check(dest)!=review.pin:
            raise ValueError('review-changed')
        validate_feedback_path(dest,profiles.values(),removable=True)

    def verify(folder,check):
        if physical_path(folder)!=pin:raise ValueError('destination-changed')
        actual=_tree(folder,check,names)
        if {e.relative:(e.size,e.sha256) for e in actual[1:]}!=expected:
            raise ValueError('verification-failed')
        return actual

    first=verify(stage,guard)
    guard()
    finalizing()
    # The final verification phase no longer calls the progress guard.
    validate(lambda:None)
    context()
    if verify(stage,lambda:None)!=first:raise ValueError('stage-changed')
    context()
    safe()
    target=dest/('SavePhoenix-Rescue-'+uuid.uuid4().hex)
    _publish(stage,target)
    try:
        context()
        if review.v2:validate(lambda:None)
        if verify(target,lambda:None)!=first:raise ValueError('output-changed')
        context()
        if physical_path(target)!=pin:raise ValueError('destination-changed')
    except Exception as exc:
        raise UnverifiedRescue(target) from exc
    return target
