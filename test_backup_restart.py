import json,subprocess,tempfile,unittest
import os,sys,time,sqlite3,tkinter as tk
from pathlib import Path
from unittest.mock import patch
from tkinter import ttk
from test_main_window import descendants,Partidas,ProfileDB,wait_backup,wait_history,idiomas

def start(base,phase):
    save=base/'save'
    copies=base/'history'
    assert base==Path.home() and (base/'fixture').exists()
    db=ProfileDB()
    if phase in ('fail','lock','late','crash','stage','commit'):
        save.mkdir()
        copies.mkdir()
        g=dict(save=str(save),cloud=str(copies),mode='manual',game_key='1'*64,device='test')
        (save/'level').write_bytes(b'old')
        Partidas.backup(g)
        db.save_games({'Demo':g})
        (save/'level').write_bytes(b'new')
    root=tk.Tk()
    with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
          patch.object(idiomas,'current','es'),patch('first_use.pending',return_value=(False,False)),
          patch('nube.credentials_path',return_value=base/'absent'),patch('Partidas.monitor_supported',return_value=False),
          patch('tkinter.messagebox.askokcancel',return_value=True),patch('tkinter.messagebox.showerror') as error):
        Partidas.main()
        wait_history(root)
        button=next(w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']=='Respaldar ahora')
        conn=sqlite3.connect(db.path,check_same_thread=False)
        if phase=='lock':conn.execute('BEGIN EXCLUSIVE')
        original=ProfileDB.save_games
        publish=Partidas._publish_local if hasattr(Partidas,'_publish_local') else None
        def stage(*args):
            if phase=='stage':os._exit(37)
            publish(*args)
        def write(self,*a,**kw):
            if phase=='late':
                conn.execute('BEGIN EXCLUSIVE')
                arm_timer()
            if phase=='fail':raise sqlite3.OperationalError()
            if phase=='crash':os._exit(37)
            original(self,*a,**kw)
            if phase=='commit':os._exit(37)
        times=[]
        def arm_timer():
            started=time.perf_counter()
            root.after(50,lambda:times.append(time.perf_counter()-started))
        if phase!='late':arm_timer()
        with patch.object(ProfileDB,'save_games',write),patch.object(Partidas,'_publish_local',stage,create=True):
            button.invoke()
            wait_backup(root)
            deadline=time.perf_counter()+2
            while not times:
                assert time.perf_counter()<deadline
                root.update()
        conn.close()
        print(json.dumps([times[0],error.call_count,db.load_games()['Demo']['id']]),flush=True)
        root.destroy()

class Restart(unittest.TestCase):
    def setUp(self):
        try:
            probe=tk.Tk()
            probe.destroy()
        except tk.TclError as exc:self.skipTest(str(exc))

    def launch(self,base,phase):
        (base/'fixture').touch()
        env=dict(os.environ,HOME=str(base),LOCALAPPDATA=str(base),USERPROFILE=str(base))
        result=subprocess.run([sys.executable,'-X','faulthandler',__file__,str(base),phase],
                              env=env,text=True,capture_output=True,timeout=25)
        if phase in ('stage','crash','commit'):
            self.assertEqual(result.returncode,37,result.stderr)
            return
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn('Exception in Tkinter',result.stderr)
        elapsed,errors,version=json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(errors,int(phase!='retry'))
        if phase in ('lock','late'):
            print(phase,'50ms timer',round(1000*elapsed),'ms',flush=True)
            self.assertLess(elapsed,.75)
        return version

    def archives(self,base):
        return {p.name:p.read_bytes() for p in (base/'history').glob('PG-*.zip')}

    def test_interruption(self):
        for phase in ('fail','stage','crash','commit'):
            with self.subTest(phase=phase),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                self.launch(base,phase)
                before=self.archives(base)
                self.assertEqual(len(before),1 if phase=='stage' else 2)
                version=self.launch(base,'retry')
                after=self.archives(base)
                self.assertEqual(len(after),2)
                self.assertTrue(before.items()<=after.items())
                self.assertEqual(Partidas.info(base/'history'/version)['files'],{'level':Partidas.digest(b'new')})
                self.assertEqual(self.launch(base,'retry'),version)
                self.assertEqual(after,self.archives(base))
                self.assertEqual((base/'save'/'level').read_bytes(),b'new')

    def test_new_progress_after_crash(self):
        import zipfile
        for phase in ('fail','stage','crash'):
            with self.subTest(phase=phase),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                self.launch(base,phase)
                before=self.archives(base)
                db=ProfileDB(base/'SavePhoenix'/'settings.sqlite3')
                game=db.load_games()['Demo']
                self.assertFalse(db.observations())
                with self.assertRaises(PermissionError):
                    db.commit_game('Demo',game,dict(game,save=str(base/'different')),None,{})
                with self.assertRaises(PermissionError):
                    db.commit_game('Other',None,dict(game,save=str(base/'different')),None,{})
                db.commit_game('Other',None,dict(save=str(base/'different'),cloud=str(base/'separate')),None,{})
                self.assertEqual(db.load_games()['Demo'],game)
                (base/'save'/'level').write_bytes(b'later')
                head=self.launch(base,'retry')
                after=self.archives(base)
                self.assertEqual(len(after),3)
                self.assertTrue(before.items()<=after.items())
                for payload in (b'later',b'new',b'old'):
                    path=base/'history'/head
                    with zipfile.ZipFile(path) as z:self.assertEqual(z.read('data/level'),payload)
                    head=Partidas.info(path)['parent']
                self.assertIsNone(head)
                for _ in range(2):
                    self.launch(base,'retry')
                    self.assertEqual(self.archives(base),after)
                    self.assertEqual((base/'save'/'level').read_bytes(),b'later')

    def test_refuse_changed_context(self):
        for case in ('account','corrupt','ambiguous','missing','profile'):
            with self.subTest(case=case),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                old=self.launch(base,'fail')
                new=base/'history'/next(iter(set(self.archives(base))-{old}))
                db=ProfileDB(base/'SavePhoenix'/'settings.sqlite3')
                if case=='account':db.remember_account('other')
                if case=='corrupt':new.write_bytes(b'invalid')
                if case=='ambiguous':(new.parent/'PG-unknown.zip').write_bytes(new.read_bytes())
                if case=='missing':new.rename(base/'elsewhere')
                if case=='profile':
                    data=db.load_games()
                    data['Demo']['game_key']='2'*64
                    # Simulate out-of-band corruption: ordinary profile saves
                    # now protect the receipt and cannot produce this state.
                    with db._connect() as conn:
                        conn.execute('UPDATE games SET profile=? WHERE name=?',(json.dumps(data['Demo']),'Demo'))
                before=self.archives(base),db.load_games(),(base/'save'/'level').read_bytes()
                self.assertEqual(old,self.launch(base,'reject'))
                self.assertEqual(before,(self.archives(base),db.load_games(),(base/'save'/'level').read_bytes()))

    def test_exclusive(self):
        for phase in ('lock','late'):
            with self.subTest(phase=phase),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                old=self.launch(base,phase)
                self.assertEqual(len(self.archives(base)),1 if phase=='lock' else 2)
                self.assertNotEqual(self.launch(base,'retry'),old)
                self.assertEqual(len(self.archives(base)),2)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[2] in ('stage','crash','fail','late','lock','commit','reject','retry'):
        start(Path(sys.argv[1]),sys.argv[2])
    else:unittest.main()
