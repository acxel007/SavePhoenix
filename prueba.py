from Partidas import *
import nube
class Mock:
    data={}
    def raise_for_status(self):pass
    def json(self):return self.result
    def post(self,url,params,data,headers,timeout):
        _,meta,body,_=data.split(b'--'+headers['Content-Type'].split('=')[1].encode())
        name=json.loads(meta.split(b'\r\n\r\n')[1])['name']
        self.data[name]=body.split(b'\r\n\r\n',1)[1][:-2]
        self.result={'md5Checksum':hashlib.md5(self.data[name]).hexdigest()}
        return self
    def get(self,url,params,timeout):
        if 'alt' in params:self.content=self.data[url.split('/')[-1]]
        else:self.result={'files':[dict(name=k,id=k,md5Checksum=hashlib.md5(v).hexdigest()) for k,v in self.data.items()]}
        return self
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    for x in 'abcd':(root/x).mkdir()
    a,b=[dict(save=str(root/x),cloud=str(root/y),account='1',key='demo') for x,y in ['ab','cd']]
    conn=Mock(),dict(permissionId='1')
    f=root/'a'/'partida.sav'
    f.write_bytes(b'1')
    backup(a);backup(a)
    assert len(history(a))==1
    nube.sync(conn,a);nube.sync(conn,b)
    restore(b,candidate(b))
    h=root/'c'/f.name
    assert h.read_bytes()==b'1'
    f.write_bytes(b'2');backup(a);nube.sync(conn,a);nube.sync(conn,b)
    h.write_bytes(b'3')
    try:candidate(b)
    except ValueError:pass
    else:raise AssertionError()
    backup(b);nube.sync(conn,b);nube.sync(conn,a)
    try:candidate(a)
    except ValueError:pass
    else:raise AssertionError()
    p=history(a)[0]
    p.write_bytes(b'broken')
    try:restore(a,p)
    except zipfile.BadZipFile:pass
    else:raise AssertionError()
    assert f.read_bytes()==b'2'
    print('OK')
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    s=root/'save';s.mkdir()
    b=root/'copies';b.mkdir()
    g=dict(save=str(s),cloud=str(b))
    f=s/'test';f.write_bytes(b'old')
    begin_trial(g)
    g=json.loads(json.dumps(g))
    f.write_bytes(b'new')
    assert not history(g)
    old=rollback(g)
    assert f.read_bytes()==b'old' and (old/'test').read_bytes()==b'new'
    begin_trial(g)
    f.write_bytes(b'keep')
    backup(g)
    del g['trial']
    assert info(history(g)[0])['files']==scan(s)
    print('Prueba OK')

# Dos equipos, dos avances y una elección explícita.
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    for x in 'abcd': (root/x).mkdir()
    a,b=[dict(save=str(root/x),cloud=str(root/y),account='1',key='demo') for x,y in ['ab','cd']]
    Mock.data.clear()
    f,h=[root/x/'slot.sav' for x in 'ac']
    f.write_bytes(b'base')
    backup(a)
    def transfer(src,dst):
        nube.sync(conn,src)
        nube.sync(conn,dst)
    transfer(a,b)
    restore(b,candidate(b))
    f.write_bytes(b'PC')
    h.write_bytes(b'Legion')
    backup(a)
    backup(b)
    transfer(b,a)
    assert len(graph(a)[0])==2
    choice=root/'b'/b['id']
    original=resolve(a,choice)
    assert (original/f.name).read_bytes()==b'PC'
    assert f.read_bytes()==b'Legion'
    assert len(history(a))==4 and graph(a)[0]==[a['id']]
    transfer(a,b)
    restore(b,candidate(b))
    assert candidate(b) is None
    h.write_bytes(b'next')
    backup(b)
    transfer(b,a)
    restore(a,candidate(a))
    assert f.read_bytes()==b'next'
    cfg=root/'profiles.json'
    persist(cfg,{'demo':a})
    assert json.loads(cfg.read_text())['demo']==a
    def rejected(fn):
        try: fn()
        except ValueError: return
        raise AssertionError('Se esperaba un bloqueo')
    rejected(lambda:validate_profile('nuevo',dict(save=a['save'],cloud=b['cloud']),{'PC':a}))
    rejected(lambda:validate_profile(' pc ',b,{'PC':a}))
    rejected(lambda:nube.sync((conn[0],dict(permissionId='2')),a))
    assert len(Mock.data)==5
    choice.unlink()
    rejected(lambda:candidate(a))
    transfer(b,a)
    assert candidate(a) is None
    bad=root/'bad.zip'
    for name in ('../escape','C:/escape','CON','/escape','a/../../escape','a\\escape','ok'):
        with zipfile.ZipFile(bad,'w') as z:
            z.writestr('index.json',json.dumps(dict(files={name:digest(b'other')},parent=None)))
            z.writestr('data/'+name,b'bad')
        rejected(lambda:restore(a,bad))
        assert f.read_bytes()==b'next' and not (root/'escape').exists()
    print('OK · conflicto resuelto, sincronización posterior, perfiles, rutas y verificación')
