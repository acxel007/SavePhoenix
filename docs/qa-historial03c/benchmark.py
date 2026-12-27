"""Local Tk inventory timing with synthetic data only. See README for invocation."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import tkinter as tk
from unittest.mock import patch
import zipfile

import Partidas
import test_sidebar
from test_main_window import descendants


def fixtures(folder):
    chunk=b'x'*(1024*1024)
    parent=None
    for n in range(120):
        name=f'PG-20260101-120000-{n:010x}.zip'
        with zipfile.ZipFile(folder/name,'x') as z:
            files={}
            if n==0:
                h=hashlib.sha256()
                with z.open('data/slot','w') as f:
                    for _ in range(100):
                        f.write(chunk)
                        h.update(chunk)
                files['slot']=h.hexdigest()
            else:
                for i in range(8192 if n==1 else 128):
                    path=f'slot{i}.sav'
                    z.writestr('data/'+path,b'x')
                    files[path]=Partidas.digest(b'x')
            z.writestr('index.json',json.dumps(dict(files=files,parent=parent,device='Demo')))
        parent=name


class Bench(test_sidebar.Sidebar):
    def test_bench(self):
        tree=self.window(2)
        listing=next(w for w in descendants(self.root) if isinstance(w,tk.Listbox))
        folder=self.home/'cache1'
        fixtures(folder)
        self.root.update()
        real=Partidas.local_inventory
        opened=[]
        original=zipfile.ZipFile.open
        def observe(z,entry,*args,**kwargs):
            opened.append(getattr(entry,'filename',entry))
            return original(z,entry,*args,**kwargs)
        def capture(label):
            if 'SHOTS' in os.environ:
                file=Path(os.environ['SHOTS'])/f'{label}-{self.root.winfo_screenwidth()}.png'
                subprocess.run(['import','-window',str(self.root.winfo_id()),str(file)],check=True)
        for delay in (0,.4):
            ticks=[]
            elapsed=[]
            def read(g):
                if delay:time.sleep(delay)
                result=real(g)
                elapsed.append((threading.current_thread() is threading.main_thread(),time.perf_counter()-start))
                return result
            self.root.update()
            opened.clear()
            with patch.object(Partidas,'local_inventory',read),patch.object(zipfile.ZipFile,'open',observe):
                start=time.perf_counter()
                self.root.after(50,lambda:ticks.append(time.perf_counter()-start))
                x,y,w,h=tree.bbox(tree.get_children()[1],'game')
                for event in ('<Button-1>','<ButtonRelease-1>'):
                    tree.event_generate(event,x=x+8,y=y+h//2)
                self.root.update()
                if delay and os.environ.get("SHOTS"):capture("carga")
                while (listing.size()!=120 or not ticks) and time.perf_counter()-start<12:
                    self.root.update()
                    time.sleep(.002)
                print('delay, timer, ready, (main thread, reader returned)',delay,ticks,time.perf_counter()-start,elapsed)
                self.assertEqual(listing.size(),120)
                self.assertEqual(opened,['index.json']*120)
                if delay:capture('resultado')
            tree.selection_set(tree.get_children()[0])
            self.root.update()
            while getattr(listing,'loading',False):
                self.root.update()
                time.sleep(.005)
