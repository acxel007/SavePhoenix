"""Windows only. Use a temporary profile and two short-lived external processes."""
import ctypes as ct
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import Partidas
import arcade
import idiomas
import vigilancia
from perfil_db import ProfileDB


def counters():
    class Memory(ct.Structure):
        _fields_ = [('size',ct.c_ulong), ('faults',ct.c_ulong),
                    ('peak',ct.c_size_t), ('working',ct.c_size_t),
                    ('remaining',ct.c_size_t*6)]
    memory = Memory()
    memory.size = ct.sizeof(memory)
    current = ct.c_void_p(-1)
    raw = (ct.c_ulonglong*6)()
    if not ct.windll.psapi.GetProcessMemoryInfo(current,ct.byref(memory),memory.size):
        raise ct.WinError()
    if not ct.windll.kernel32.GetProcessIoCounters(current,ct.byref(raw)):
        raise ct.WinError()
    return time.monotonic(),time.process_time(),memory.working,raw[3],raw[4]


def main():
    assert os.name=='nt'
    exe = Path(sys.executable).with_name('pythonw.exe')
    assert exe.is_file() and Path(sys.executable).name.lower()=='python.exe'
    with tempfile.TemporaryDirectory() as directory:
        home=Path(directory)
        save=home/'game'
        cache=home/'cache'
        mirror=home/'mirror'
        for folder in [save,cache,mirror]:
            folder.mkdir()
        cfg=home/'.partidas-pg.json'
        appdata=home/'local-app-data'
        db_path=appdata/'SavePhoenix'/'settings.sqlite3'
        g=dict(save=str(save),cloud=str(cache),mirror=str(mirror),device='Demo',
               mode='auto',observe=True,exe=str(exe))
        Partidas.persist(cfg,{'Arcade demo':g})
        legacy=cfg.read_bytes()
        (save/'slot.sav').write_bytes(b'level 1')
        errors=[]
        children=[]
        original=tk.Tk.mainloop
        timings=[]
        def run(root):
            def failed(kind,exc,tb):
                errors.append(exc)
                root.quit()
            root.report_callback_exception=failed
            def start():
                assert root.state()=='iconic',root.state()
                print('Minimized startup OK',flush=True)
                for seconds in (6,14):
                    children.append(subprocess.Popen([str(exe),'-I','-c',
                                      f'import time;time.sleep({seconds})']))
                root.after(4000,begin)
            def begin():
                assert vigilancia.snapshot([str(exe)])[str(exe)] is True
                assert db_path.is_file()
                with patch.dict(os.environ, {'LOCALAPPDATA':str(appdata)}):
                    database=ProfileDB(legacy_path=cfg)
                    assert database.load_games()['Arcade demo']['pending_backup']
                assert cfg.read_bytes()==legacy
                for mock in heavy:mock.reset_mock()
                timings.append(counters())
                root.after(8000,sample)
            def sample():
                end=counters()
                assert children[0].poll()==0 and children[1].poll() is None
                assert not list(cache.iterdir()) and not list(mirror.iterdir())
                for mock in heavy:mock.assert_not_called()
                start=timings[0]
                seconds=end[0]-start[0]
                print('Monitoring %.2fs, CPU %.3f%% of one logical core, working set %.2f MiB, process I/O read %d B write %d B' %
                      (seconds,100*(end[1]-start[1])/seconds,end[2]/1048576,end[3]-start[3],end[4]-start[4]),flush=True)
                (save/'slot.sav').write_bytes(b'level 2')
                root.after(16500,done)
            def done():
                copies=list(cache.glob('PG-*.zip'))
                assert len(copies)==1, copies
                assert (mirror/copies[0].name).read_bytes()==copies[0].read_bytes()
                assert Partidas.info(copies[0])['files']==Partidas.scan(save)
                print('External close, single verified local snapshot + mirror OK',flush=True)
                root.deiconify()
                root.after(300,full)
            def full():
                root.event_generate('<F11>')
                root.after(450,medium)
            def medium():
                assert root.attributes('-fullscreen')
                root.event_generate('<Escape>')
                root.after(450,finish)
            def finish():
                assert not root.attributes('-fullscreen')
                print('F11 and Escape OK',root.winfo_geometry(),flush=True)
                root.quit()
            root.after(1000,start)
            root.after(45000,lambda:failed(None,TimeoutError(),None))
            original(root)
            root.destroy()
        import intercambio
        import nube
        try:
            with patch.dict(os.environ, {'LOCALAPPDATA':str(appdata)}), \
                 patch.object(Path,'home',return_value=home),patch.object(tk.Tk,'mainloop',run), \
                 patch.object(sys,'argv',['SavePhoenix.exe','--minimized']), \
                 patch.object(nube,'credentials_path',return_value=appdata/'no-live-credentials.json'), \
                 patch.object(Partidas,'history',wraps=Partidas.history) as history, \
                 patch.object(Partidas,'backup',wraps=Partidas.backup) as backup, \
                 patch.object(Partidas,'source_files',wraps=Partidas.source_files) as files, \
                 patch.object(Partidas,'local_files',wraps=Partidas.local_files) as local, \
                 patch.object(intercambio,'exchange',wraps=intercambio.exchange) as network:
                heavy=[history,backup,files,local,network]
                with patch('first_use.pending', return_value=(False, False)):
                    Partidas.main()
        finally:
            for child in children:
                child.wait(timeout=20)
        if errors:raise errors[0]


if __name__=='__main__':
    main()
