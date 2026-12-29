"""Bounded, SQL-only evidence checks shared by the index and registry."""
import json
import re

from . import classifier as c
from .classifier import require


# Expected (column, declared type, NOT NULL, primary key position).
_PROFILE_TABLES = {
    'meta': [('key','TEXT',0,1), ('value','TEXT',1,0)],
    'settings': [('device_id','TEXT',0,1), ('last_account','TEXT',0,0)],
    'games': [('device_id','TEXT',1,1), ('name','TEXT',1,2), ('account_id','TEXT',0,0),
              ('position','INTEGER',1,0), ('profile','TEXT',1,0)],
    'drive_roots': [('account_id','TEXT',0,1), ('folder_id','TEXT',1,0), ('name','TEXT',1,0)],
}


def _profile_store(conn, device):
    for table, expected in _PROFILE_TABLES.items():
        require(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                             (table,)).fetchone())
        columns = conn.execute(f'PRAGMA main.table_xinfo({table})')
        require([(row[1],row[2],row[3],row[5]) for row in columns] == expected)

    # Only the requested device must have opened its profiles. A different
    # default can still be at welcome with just its generated UUID in meta.
    require(isinstance(device, str) and device.strip())
    require(conn.execute('SELECT value FROM meta WHERE key=?',
                         ('legacy_imported/'+device,)).fetchone() == ('1',))
    default = conn.execute("SELECT value FROM meta WHERE key='device_id'").fetchone()
    if default and default[0] != device:
        require(isinstance(default[0], str) and re.fullmatch('[0-9a-f]{32}', default[0]))


# Optional extension. The registry only consults it, never retires operations.
RECEIPTS = """CREATE TABLE retirement_v2(
    operation TEXT PRIMARY KEY NOT NULL, profile TEXT NOT NULL, slots TEXT NOT NULL,
    phase TEXT NOT NULL CHECK(phase IN ('open','retired')),
    evidence TEXT NOT NULL, seal TEXT NOT NULL)"""


def receipt_schema(conn):
    found = conn.execute("SELECT type,sql FROM sqlite_master WHERE name='retirement_v2' COLLATE NOCASE").fetchall()
    require(not found or found == [('table', RECEIPTS)])
    return bool(found)


def _rows(conn, query, args=()):
    rows = []
    remaining = 16 * 1024 * 1024
    for row in conn.execute(query+' LIMIT 513', args):
        remaining -= sum(len(v) for v in row if isinstance(v,(bytes,str)))
        require(len(rows) < 512 and remaining >= 0)
        rows.append(row)
    return rows


def _snapshot(conn, device):
    conn.execute('BEGIN')
    try:
        _profile_store(conn, device)
        schema = conn.execute("SELECT type,sql FROM sqlite_master WHERE name='recovery_v2' COLLATE NOCASE").fetchall()
        require(not schema or schema == [('table', c.SCHEMA)])
        tables = _rows(conn, "SELECT name FROM sqlite_master WHERE type IN ('table','view')")
        allowed = {'meta','settings','games','drive_roots','recovery_v2','retirement_v2'}
        require(all(name in allowed or name.startswith('sqlite_') for name, in tables))
        rows = _rows(conn, 'SELECT profile,slots,operation,phase FROM recovery_v2') if schema else []
        keys = _rows(conn, "SELECT key FROM meta WHERE key GLOB 'restore-marker/*'")
        owner = conn.execute('SELECT last_account FROM settings WHERE device_id=?',(device,)).fetchone()
        games = _rows(conn, 'SELECT name,account_id,profile FROM games WHERE device_id=? ORDER BY position',(device,))
        bindings = _rows(conn, 'SELECT account_id,folder_id,name FROM drive_roots ORDER BY account_id')
        opened, retired = [], []
        if receipt_schema(conn):
            require(schema)
            receipts = _rows(conn, 'SELECT * FROM retirement_v2 ORDER BY operation')
            profiles = {c.digest([device,name]):(name,account,text) for name,account,text in games}
            folders = {account:(folder,title) for account,folder,title in bindings}
            for op, profile, slots, phase, raw, seal in receipts:
                evidence, row = _receipt(op,profile,slots,phase,raw,seal)
                actual = conn.execute('SELECT * FROM recovery_v2 WHERE operation=?',(op,)).fetchone()
                if phase == 'retired':
                    require(actual is None)
                    retired.append((slots, _history(op,evidence,seal)))
                else:
                    require(actual == tuple(row))
                    require(profile in profiles)
                    name, account, text = profiles[profile]
                    accounts = sorted({account,owner[0] if owner else None}-{None})
                    roots = [(a,folders.get(a)) for a in accounts]
                    binding = (device,name,owner,roots)
                    game = json.loads(text, object_pairs_hook=c.app._unique_fields)
                    require(game.get('account') == account)
                    items = c.roots(game)
                    require(c.keys(binding,items) == (profile,slots))
                    # _evidence binds each destination to its source and op.
                    # Compare in logical slot order, not sorted key order.
                    marker, previous = c.paths(items)
                    require([obj[0] for obj in evidence['objects']] ==
                            [p.name for p in previous + [marker]])
                    require(evidence['owner']==c.digest([binding,game]))
                    opened.append((profile,slots,op,'archive-open'))
        return schema, rows + opened, keys, owner, games, bindings, retired
    finally:
        conn.rollback()


def _receipt(op,profile,slots,phase,raw,seal):
    require(phase in ('open','retired') and re.fullmatch('[0-9a-f]{32}',op))
    require(len(raw) <= 131072 and seal == c.digest([op,profile,slots,phase,raw]))
    evidence = json.loads(raw)
    if isinstance(evidence,dict) and evidence.get('format') in ('empty-staging-v1','empty-staging-v2'):
        require(phase=='retired' and c.encode(evidence)==raw)
        return evidence, _empty(evidence,profile,slots,op)
    return evidence, _evidence(evidence,raw,profile,slots,op)


def _empty(e,profile,slots,op):
    fields = {'format','row','order','notice','ancestors','parent_review'}
    if e['format']=='empty-staging-v2':
        fields.add('identities')
    require(set(e)==fields)
    require(e['parent_review'] is True and re.fullmatch('[0-9a-f]{32}',op))
    row = e['row']
    require(type(row) is list and len(row)==6 and row[:4]==[profile,slots,op,'staging'])
    require(c.digest(row[:-1])==row[-1] and len(row[4])<=65536)
    record = json.loads(row[4])
    require(c.encode(record)==row[4] and set(record)=={'version','before','after','source','prior'})
    require(re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.zip',record['version']))
    order, ancestors = e['order'], e['ancestors']
    require(type(order) is list and type(record['prior']) is list and
            0<len(order)==len(set(order))==len(record['prior'])<=32 and e['notice'] in order)
    if 'identities' in e:
        identities = e['identities']
        require(type(identities) is list and len(identities)==len(order))
        for i, (kind,parent,leaf) in enumerate(identities):
            require(kind in ('file','folder') and parent in ancestors)
            require((leaf is None)==(record['prior'][i] is None))
            require(leaf is None or re.fullmatch('[0-9a-f]{64}',leaf))
    require(type(ancestors) is list and ancestors and sorted(set(ancestors))==ancestors)
    for key in [profile,slots,*order,*ancestors,record['before'],record['after'],record['source'],
                *(v for v in record['prior'] if v is not None)]:
        require(re.fullmatch('[0-9a-f]{64}',key))
    return row


def _history(op,evidence,seal):
    # Preserve the original sequence and seal across review and CAS.
    if evidence['format'] in ('empty-staging-v1','empty-staging-v2'):
        order = tuple('.savephoenix-v2-previous-'+key for key in evidence['order'])
        return (op,order,'.savephoenix-v2-notice-'+evidence['notice'],seal,
                evidence['row'][0],tuple(evidence['ancestors']),
                tuple(map(tuple,evidence.get('identities',()))))
    *previous, notice = evidence['objects']
    return op, tuple(obj[0] for obj in previous), notice[0], seal


def _pin(chain, present=True):
    require(isinstance(chain,list) and len(chain)>=2)
    if not present:
        require(chain[-1] is None)
        chain = chain[:-1]
    for identity in chain:
        require(isinstance(identity,list) and len(identity)==2)
        require(all(type(n) is int for n in identity) and identity[1]!=0)


def _evidence(evidence, raw, profile, slots, op):
    require(isinstance(evidence,dict) and c.encode(evidence)==raw)
    require(set(evidence)=={'format','row','owner','db','objects'})
    require(evidence['format']=='retirement-v2')
    _pin(evidence['db'])
    row = evidence['row']
    require(isinstance(row,list) and len(row)==6 and row[:4]==[profile,slots,op,'committed'])
    record = json.loads(row[4])
    require(c.encode(record)==row[4] and set(record)=={'before','after','version','source','prior','installed'})
    require(re.fullmatch(r'PG-\d{8}-\d{6}-[0-9a-f]{10}\.zip',record['version']))
    prior, installed = record['prior'], record['installed']
    require(isinstance(prior,list) and isinstance(installed,list) and 0<len(prior)==len(installed)<=32)
    for value in [profile,slots,evidence['owner'],record['before'],record['after'],record['source'],
                  *installed,*(x for x in prior if x is not None)]:
        require(re.fullmatch('[0-9a-f]{64}',value))
    objects = evidence['objects']
    require(isinstance(objects,list) and len(objects)==len(prior)+1)
    for i,(source,dest,pin) in enumerate(objects):
        notice = i==len(prior)
        role = 'notice' if notice else 'previous'
        require(re.fullmatch(r'\.savephoenix-v2-'+role+'-[0-9a-f]{64}',source))
        suffix = 'notice' if notice else source.rsplit('-',1)[1]
        require(dest==f'.savephoenix-v2-archive-{op}-{suffix}')
        _pin(pin, notice or prior[i] is not None)
    # Retired receipts can outlive their profile. The notice must still
    # refer to one of the distinct original slots, even for a null prior.
    keys = {obj[0].rsplit('-',1)[1] for obj in objects[:-1]}
    require(len(keys)==len(prior) and objects[-1][0].rsplit('-',1)[1] in keys)
    require(row[-1]==c.digest([*row[:-1],objects[-1][2]]))
    return row
