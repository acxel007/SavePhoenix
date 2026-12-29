"""Cooperative per-operation exclusion. Coordination files are never unlinked."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat
import sys

from . import archive, classifier as c, metadata
from .classifier import require


def directory(db):
    return Path(db.path).absolute().parent/'.savephoenix-v2-locks'


def _directory(db):
    import json
    root = directory(db)
    anchor = c.physical_path(root.parent)
    st = root.parent.lstat()
    require(st.st_uid==os.geteuid() and not st.st_mode & 0o022)
    with archive._reader(db) as conn:
        profiles = metadata._snapshot(conn,db.device)[4]
    chain = c.footprint(root)
    for _,_,raw in profiles:
        g = json.loads(raw,object_pairs_hook=c.app._unique_fields)
        data,reserved = c.namespace(g,foreign=True)
        data.append(c.footprint(c.foreign_location(Path(g['save']))))
        require(all(chain[-1] not in t and t[-1] not in chain for t in data+reserved))
    require(c.physical_path(root.parent)==anchor)
    root.mkdir(mode=0o700,exist_ok=True)
    pin = c.physical_path(root)
    st = root.lstat()
    require(pin[:-1]==anchor and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid()
            and not st.st_mode & 0o077)
    return root,pin


@contextmanager
def exclusive(db,op):
    require(re.fullmatch('[0-9a-f]{32}',op))
    if os.name=='nt':
        with archive._notice_lock('stage-'+op,None):
            yield lambda:None
        return
    if sys.platform!='linux':
        raise OSError('exclusive staging unavailable')
    import fcntl
    root,pin = _directory(db)
    path = root/(op+'.lock')
    parent = os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    try:
        require(os.path.samestat(root.lstat(),os.fstat(parent)) and c.physical_path(root)==pin)
        flags = os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK
        try:
            fd = os.open(path.name,flags|os.O_CREAT|os.O_EXCL,0o600,dir_fd=parent)
        except FileExistsError:
            st = path.lstat()
            require(stat.S_ISREG(st.st_mode) and st.st_nlink==1)
            fd = os.open(path.name,flags,dir_fd=parent)
        try:
            def check():
                st = os.fstat(fd)
                require(directory(db)==root and c.physical_path(root)==pin and
                        os.path.samestat(path.lstat(),st) and stat.S_ISREG(st.st_mode)
                        and st.st_uid==os.geteuid() and st.st_nlink==1 and st.st_size==0
                        and not st.st_mode & 0o077)
            check()
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            check()
            yield check
            check()
        finally:
            os.close(fd)
    finally:
        os.close(parent)
