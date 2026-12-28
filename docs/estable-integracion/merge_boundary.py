"""Run from clean 2915ec5 checkout. Only synthetic temporary data."""
import os, sys, multiprocessing, tempfile
from pathlib import Path
from unittest.mock import patch

def run(selected=None):
    import Partidas as app
    from perfil_db import ProfileDB
    root=Path.home()
    db=ProfileDB()
    if selected is not None:
        g=db.load_games()['Demo']
        def stop_before_merge(*args,**kwargs):
            assert kwargs.get('merge')
            os._exit(42)
        with patch.object(app,'backup',stop_before_merge):
            app.resolve(g,Path(g['cloud'])/selected)
        raise AssertionError()
    s=root/'save'; s.mkdir()
    c=root/'history'; c.mkdir()
    f=s/'slot'
    g=dict(save=str(s),cloud=str(c),mode='manual',game_key='a'*64,device='demo')
    f.write_bytes(b'base');app.backup(g)
    remote=g.copy()
    f.write_bytes(b'other');app.backup(remote)
    f.write_bytes(b'local');app.backup(g)
    db.save_games({'Demo':g})
    original={z.name:z.read_bytes() for z in c.glob('*.zip')}
    assert len(app.graph(g)[0])==2
    proc=multiprocessing.get_context('spawn').Process(target=run,args=(remote['id'],))
    proc.start()
    proc.join(15)
    assert proc.exitcode==42
    fresh=ProfileDB().load_games()['Demo']
    assert fresh==g and f.read_bytes()==b'other'
    assert not app.recovery_pending(fresh)
    assert original=={z.name:z.read_bytes() for z in c.glob('*.zip')}
    assert [p.read_bytes() for p in root.glob('save.previa-*/slot')]==[b'local']
    print('after exit: DB=local active=other previous=local marker=False heads=2 ZIP=3 unchanged')
    f.write_bytes(b'next')
    app.backup(fresh)
    parent=app.info(c/fresh['id'])['parent']
    print('next backup parent:', 'local' if parent==g['id'] else 'other')
    assert parent==g['id']

if __name__=='__main__':
    sys.path.insert(0,str(Path.cwd()))
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home,LOCALAPPDATA=home,USERPROFILE=home)
        run()
