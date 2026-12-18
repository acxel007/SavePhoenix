from idiomas import tr
from pathlib import Path
import hashlib,json,re,os
def connect(interactive):
    import keyring,requests
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import AuthorizedSession,Request
    from google.oauth2.credentials import Credentials
    client=Path(__file__).with_name('credentials.json')
    if not client.exists():raise ValueError(tr('Falta credentials.json de Google Cloud. Consultá LEEME.txt.'))
    service='PartidasPG-'+hashlib.sha256(client.read_bytes()).hexdigest()
    raw=keyring.get_password(service,'drive')
    c=None
    if raw:
        data=json.loads(client.read_text())['installed']
        c=Credentials(None,refresh_token=raw,token_uri='https://oauth2.googleapis.com/token',client_id=data['client_id'],client_secret=data['client_secret'])
        try:c.refresh(Request())
        except Exception:
            if not interactive:raise
            c=None
    if not c:
        if not interactive:return
        flow=InstalledAppFlow.from_client_secrets_file(str(client),['https://www.googleapis.com/auth/drive.file'],autogenerate_code_verifier=True)
        c=flow.run_local_server(host='127.0.0.1',port=0,prompt='consent',timeout_seconds=180)
        if not c.refresh_token:raise ValueError(tr('Google no devolvió una sesión persistente.'))
        keyring.set_password(service,'drive',c.refresh_token)
    session=AuthorizedSession(c)
    r=session.get('https://www.googleapis.com/drive/v3/about',params={'fields':'user(emailAddress,permissionId)'},timeout=20)
    r.raise_for_status()
    return session,r.json()['user']

def sync(connection,g):
    if not connection or connection[1]['permissionId']!=g['account']:raise ValueError(tr('Conectá la cuenta de Google original.'))
    session=connection[0]
    key=g['key']
    folder=Path(g['cloud'])
    url='https://www.googleapis.com/drive/v3/files'
    params={'q':"trashed=false and appProperties has { key='pg' and value='"+key+"' }",'fields':'nextPageToken,files(id,name,md5Checksum)'}
    seen=set()
    def md5(p):return hashlib.md5(p.read_bytes()).hexdigest()
    while True:
        r=session.get(url,params=params,timeout=30)
        r.raise_for_status()
        page=r.json()
        for f in page.get('files',[]):
            name=f['name']
            if not re.fullmatch(r'PG-[0-9]{8}-[0-9]{6}-[a-f0-9]{10}\.zip',name):continue
            p=folder/name
            if not p.exists():
                r=session.get(url+'/'+f['id'],params={'alt':'media'},timeout=120)
                r.raise_for_status()
                if hashlib.md5(r.content).hexdigest()!=f['md5Checksum']:raise ValueError(tr('Descarga incompleta'))
                tmp=p.with_suffix('.download')
                tmp.write_bytes(r.content)
                tmp.replace(p)
            if md5(p)!=f['md5Checksum']:raise ValueError(tr('Copia diferente con el mismo nombre.'))
            seen.add(name)
        if not page.get('nextPageToken'):break
        params['pageToken']=page['nextPageToken']
    for p in folder.glob('PG-*.zip'):
        if p.name in seen:continue
        meta={'name':p.name,'appProperties':{'pg':key}}
        boundary=os.urandom(20).hex()
        typ='multipart/related; boundary='+boundary
        body=(('--'+boundary+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+json.dumps(meta)+'\r\n--'+boundary+'\r\nContent-Type: application/zip\r\n\r\n').encode()+p.read_bytes()+('\r\n--'+boundary+'--\r\n').encode())
        r=session.post('https://www.googleapis.com/upload/drive/v3/files',params={'uploadType':'multipart','fields':'id,md5Checksum'},data=body,headers={'Content-Type':typ},timeout=180)
        r.raise_for_status()
        if r.json()['md5Checksum']!=md5(p):raise ValueError(tr('Subida sin verificar'))
