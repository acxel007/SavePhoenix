"""From repo root with PYTHONPATH=. and isolated Xvfb only."""
import os,subprocess,time,tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch
from test_main_window import MainWindow,descendants,Partidas,ProfileDB,wait_history

for mode in ('manual','monitor'):
    case=MainWindow()
    try:
        with case.monitor_window() as (snapshot,_,clock,tick,_,labels,key,cache,tmp):
            root=tk.Tk()
            db=ProfileDB()
            if mode=='monitor':
                snapshot.return_value={key:True}
                with patch('vigilancia.time') as sampled:
                    sampled.monotonic.return_value=0
                    tick()
                    snapshot.return_value={key:False}
                    sampled.monotonic.return_value=1
                    tick()
                    assert not list(cache.iterdir())
            wait_history(root)
            with (Path(tmp)/'save'/'level').open('wb') as f:
                for _ in range(100):f.write(b'L'*1048576)
            btn=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Respaldar ahora')
            original=Partidas.hash_file
            delay=[.4]
            def slow(p):
                if delay:time.sleep(delay.pop())
                return original(p)
            times=[];timer=[]
            def pulse():
                times.append(time.perf_counter()-start)
                if os.getenv('SHOTS') and len(times)==3:
                    root.update_idletasks()
                    subprocess.run(['import','-window',str(root.winfo_id()),f'{mode}-{root.winfo_screenwidth()}.png'],check=True)
                timer[:]=[root.after(50,pulse)]
            with patch.object(Partidas,'hash_file',slow):
                start=time.perf_counter()
                timer[:]=[root.after(50,pulse)]
                if mode=='manual':btn.invoke()
                else:
                    with patch('vigilancia.time') as sampled:
                        sampled.monotonic.return_value=9
                        tick()
                while True:
                    root.update()
                    if times and db.load_games()['PrivateGame'].get('id'):break
                    assert time.perf_counter()-start<12,labels()
                    time.sleep(.005)
                root.after_cancel(timer[0])
                print(mode,'first/max gap/total (s)',times[0],max(b-a for a,b in zip([0]+times,times)),time.perf_counter()-start)
                assert len(list(cache.glob('PG-*.zip')))==1
                wait_history(root)
    finally:case.doCleanups()
