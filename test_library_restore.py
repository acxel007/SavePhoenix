import os
from pathlib import Path
import tempfile
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import unittest
import weakref
from unittest.mock import patch

import Partidas as app
import drive_folders as folders
from perfil_db import ProfileDB
from test_drive_folders import Drive


class LibraryRestore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.running = set()
        for ctx in (patch.dict(os.environ, LOCALAPPDATA=str(home), HOME=str(home)),
                    patch.object(Path, 'home', return_value=home),
                    patch('idiomas.current','es'),
                    patch('vigilancia.snapshot',side_effect=lambda paths:{p:p in self.running for p in paths})):
            ctx.start()
            self.addCleanup(ctx.stop)
        drive=Drive()
        drive.folder('chosen','Demo')
        self.conn=drive,dict(permissionId='A')
        self.games={}
        self.items={}
        for name in 'ABCDE':
            source,history,save,cache=[home/(name+x) for x in ('source','history','save','cache')]
            for path in (source,history,save,cache):path.mkdir()
            (source/'slot').write_text(name)
            key=app.digest(name.encode())
            first=dict(save=str(source),cloud=str(history),game_key=key,key=key,
                       game_name=name,account='A',drive_root='chosen')
            app.backup(first)
            folders.sync(self.conn,first)
            item,=folders.discover(self.conn,'A','chosen',game_id=key)
            self.items[name]=item
            if name=='D':continue
            exe=home/(name+'.exe')
            exe.touch()
            g=dict(item,save=str(save),cloud=str(cache),key=key,game_key=key,exe=str(exe),mode='manual')
            self.games[name]=g
            folders.sync(self.conn,g)
        drive.calls.clear()

    def bulk(self,done,guard=lambda:None,owner='A',dest=None,**options):
        usb=Path.home()/'usb'
        usb.mkdir(exist_ok=True)
        return app.export_library(self.conn,owner,'chosen',list(self.items.values()),dest or usb,
                                  list(self.games.values()),guard,done,**options)

    def test_export_mixed_metadata(self):
        drive=self.conn[0]
        a=self.items['A']
        def add(tag,stamp):
            return drive.archive(tag,'PG-20260101-010203-'+stamp+'.zip',b'bad',a['game_id'],a['drive_folder'])
        add('wrongtype','1'*10)['mimeType']='text/plain'
        add('badchecksum','2'*10)['md5Checksum']='bad'
        add('dup1','3'*10)
        add('dup2','3'*10)
        for row in drive.entries.values():
            if row.get('parents')==[self.items['B']['drive_folder']]:row['md5Checksum']='bad'
        self.items.pop('B')
        counts={}
        done=[]
        self.assertFalse(self.bulk(done,counts=counts))
        self.assertEqual(counts,dict(private=0,invalid=5))
        self.assertEqual({x['game_key'] for x in done},{x['game_id'] for x in self.items.values()})
        self.assertEqual(sum(params.get('alt')=='media' for _,_,params in drive.calls),4)
        with self.assertRaises(ValueError):folders.library_versions(self.conn,a,lambda:None)

    def test_export_privacy_and_alias(self):
        for bad in ('CON','lpt1','..','a/b','a@b.com','a'*25,' '):
            with self.assertRaises(ValueError):self.bulk([],alias=bad)
        for part in ('credentials.json','credentials.desktop.json','token.txt','me@example.org','id_rsa'):
            self.assertTrue(app.private_part(part))
        for n,slot in [('A','slot@2.sav'),('B','token.json')]:
            g=self.games[n]
            (Path(g['save'])/slot).write_text('fixture')
            app.backup(g)
            folders.sync(self.conn,g)
        done=[]
        counts={}
        self.assertFalse(self.bulk(done,alias='Demo 1',counts=counts))
        self.assertEqual(counts,dict(private=1,invalid=0))
        self.assertEqual(len(done),6)
        base,=(Path.home()/'usb'/'SavePhoenix').iterdir()
        self.assertTrue(base.name.startswith('Demo 1-'))

    def test_bulk_branches_roundtrip(self):
        import json,hashlib
        drive=self.conn[0]
        g=self.games['A']
        for n in (1,2):
            (Path(g['save'])/'slot').write_text(str(n))
            g.pop('base',None)
            g.pop('id',None)
            app.backup(g)
            folders.sync(self.conn,g)
        for name in 'AD':
            drive.entries[self.items[name]['drive_folder']]['name']='Same'
            self.items[name]['name']='Same'
        drive.entries[self.items['D']['drive_folder']]['appProperties']['sp_steam']='427520'
        self.items['D']['steam_id']='427520'
        drive.calls.clear()
        done=[]
        self.assertTrue(self.bulk(done))
        self.assertEqual(len(done),7)
        self.assertEqual(len({row['game'] for row in done}),5)
        self.assertTrue(all(call[0]=='get' for call in drive.calls))
        base,=(Path.home()/'usb'/'SavePhoenix').iterdir()
        for entry in done:
            self.assertEqual(hashlib.sha256((base/entry['path']).read_bytes()).hexdigest(),entry['sha256'])
            self.assertEqual(entry['hint'],dict(root='Roaming',relative='Factorio/saves')
                             if entry['game_key']==self.items['D']['game_id'] else None)
        self.assertEqual(json.loads((base/'index.json').read_text()),dict(schema=1,complete=True,archives=done))
        self.assertCountEqual([p.read_bytes() for p in base.rglob('*.zip')],drive.payloads.values())
        d=self.items['D']
        original=next(base.glob('*'+d['game_id'][:16]+'/versions/*.zip'))
        save,history=Path.home()/'local',Path.home()/'versions'
        save.mkdir()
        history.mkdir()
        target=dict(save=str(save),cloud=str(history),game_key=d['game_id'],mode='manual')
        imported=app.portable_zip(target,original,history,lambda:None,importing=True)
        app.restore(target,imported)
        self.assertEqual((save/'slot').read_text(),'D')

    def test_bulk_partial_and_cancel(self):
        import errno,hashlib
        drive=self.conn[0]
        tag=next(iter(drive.payloads))
        drive.payloads[tag]=b'corrupt'
        drive.entries[tag]['md5Checksum']=hashlib.md5(b'corrupt').hexdigest()
        done=[]
        self.assertFalse(self.bulk(done))
        self.assertEqual(len(done),4)
        for error in [InterruptedError(),OSError(errno.ENOSPC,'full'),OSError(errno.ENODEV,'gone')]:
            done=[]
            def guard():
                if done:raise error
            with self.assertRaises(type(error)):self.bulk(done,guard)
            self.assertEqual(len(done),1)
        usb=Path.home()/'usb'
        self.assertEqual(len(list(usb.rglob('*.zip'))),7)
        with patch('os.fsync',side_effect=OSError(errno.ENOSPC,'full')):
            with self.assertRaises(OSError):self.bulk([])
        self.assertFalse(list(usb.rglob('*.partial')))
        import json
        manifests=[json.loads(p.read_text()) for p in usb.rglob('index.json')]
        self.assertEqual(len(manifests),4)
        self.assertTrue(all(not m['complete'] for m in manifests))

    def test_bulk_identity_paths_collision(self):
        with self.assertRaises(ValueError):self.bulk([],owner='B')
        usb=Path.home()/'usb'
        with self.assertRaises((PermissionError,ValueError)):self.bulk([],dest=Path(self.games['A']['save']))
        self.assertFalse(list(usb.iterdir()))
        real=time.strftime
        with patch('uuid.uuid4') as uid, patch('time.strftime',side_effect=lambda fmt,*a:'date' if not a else real(fmt,*a)):
            uid.return_value.hex='a'*32
            self.assertTrue(self.bulk([]))
            with self.assertRaises(FileExistsError):self.bulk([])
        self.assertEqual(len(list(usb.rglob('*.zip'))),5)
        if os.name!='nt':
            link=Path.home()/'alias'
            link.symlink_to(usb)
            with self.assertRaises(ValueError):self.bulk([],dest=link)

    def preview(self,name):
        return app.library_candidate(self.games,self.items[name],self.conn,lambda:None)

    def test_library_rejects_unsupported_codec_even_with_matching_drive_checksum(self):
        import zipfile
        g=self.games['A']
        _,version,_=self.preview('A')
        path=Path(g['cloud'])/version
        with zipfile.ZipFile(path) as z:
            metadata=z.read('index.json')
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('index.json',metadata)
            z.writestr('data/slot',b'A',compress_type=zipfile.ZIP_BZIP2)
        drive=self.conn[0]
        tag,=[k for k,row in drive.entries.items() if row['name']==version]
        raw=path.read_bytes()
        drive.archive(tag,version,raw,g['key'],g['drive_folder'])
        with patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('opened a member')):
            with self.assertRaises(ValueError):self.preview('A')
        self.assertEqual(path.read_bytes(),raw)
        self.assertFalse(list(Path(g['save']).iterdir()))

    def test_identity_overlap_conflicts_and_repetition(self):
        self.assertIsNone(self.preview('D'))
        g=self.games['A']
        for change in (dict(account='B'),dict(drive_root='other'),dict(drive_folder='elsewhere'),
                       dict(save=self.games['C']['save']),dict(game_id='b'*64)):
            with patch.dict(g,change):
                with self.assertRaises(ValueError):self.preview('A')
        with patch.object(self.conn[0],'get',side_effect=ConnectionError):
            with self.assertRaises(ConnectionError):self.preview('A')
        _,version,_=self.preview('A')
        archive=Path(g['cloud'])/version
        duplicate=archive.with_name(version[:-14]+'1234567890.zip')
        duplicate.write_bytes(archive.read_bytes())
        self.conn[0].archive('extra',duplicate.name,duplicate.read_bytes(),g['key'],g['drive_folder'])
        with self.assertRaisesRegex(ValueError,'conflicto'):self.preview('A')
        self.assertFalse(list(Path(g['save']).iterdir()))
        b=self.games['B']
        app.apply_ready(b,self.preview('B')[1],lambda:None)
        with self.assertRaisesRegex(ValueError,'Sin versión'):self.preview('B')

    def check_long_library(self,lang):
        with patch('idiomas.current',lang):
            self.localized_library(lang,app.tr('Google Drive conectado.'),app.tr('Usuario actual'),(),
                                   app.tr('Biblioteca de Drive'),app.tr('Restaurar seleccionados'),
                                   app.tr('Seleccionar todos los listos'))

    def test_spanish_long_library(self):
        self.check_long_library('es')

    def test_english_long_library(self):
        self.check_long_library('en')

    def test_portuguese_long_library(self):
        self.check_long_library('pt')

    def test_french_account_and_library(self):
        self.localized_library('fr','Google Drive connecté.','Utilisateur actuel',
                               ('Se déconnecter','Changer de compte Google','Créer un compte Google'),
                               'Bibliothèque Drive','Restaurer la sélection','Sélectionner les jeux prêts')

    def test_german_account_and_library(self):
        self.localized_library('de','Google Drive verbunden.','Aktueller Benutzer',
                               ('Abmelden','Google-Konto wechseln','Google-Konto erstellen'),
                               'Drive-Bibliothek','Auswahl wiederherstellen','Alle bereiten Spiele auswählen')

    def test_chinese_account_and_library(self):
        self.localized_library('zh-CN','已连接 Google Drive。','当前用户',
                               ('退出登录','切换 Google 账号','创建 Google 账号'),
                               'Drive 备份库','恢复所选游戏','全选已就绪的游戏')

    def test_japanese_account_and_library(self):
        self.localized_library('ja','Google ドライブに接続しました。','現在のユーザー',
                               ('ログアウト','Google アカウントを切り替え','Google アカウントを作成'),
                               'ドライブのライブラリ','選択したゲームを復元','準備完了のゲームをすべて選択')

    def localized_library(self,lang,status,user,actions,library,restore,select):
        import gc
        from test_main_window import descendants
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.save_games(self.games)
        db.save_root('A','chosen','Demo')
        db.remember_account('A')
        db.library_seen('A',mark=True)
        db.profile_name('A','Demo')
        db.close()

        def button(title):
            return next((w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==title),None)
        def wait(predicate):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('Localized UI timeout')
        with (patch('idiomas.current',lang),patch.object(tk,'Tk',return_value=root),
              patch.object(root,'mainloop'),patch('nube.connect',return_value=self.conn),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False)):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            wait(lambda:any(isinstance(w,ttk.Label) and status in w['text']
                            for w in descendants(root)))
            avatar=button(user)
            avatar.invoke()
            root.update()
            self.assertFalse(button(app.tr('Conectar con Google')).winfo_viewable())
            self.assertTrue(button(app.tr('Editar nombre')).winfo_viewable())
            self.assertLessEqual(button(app.tr('Editar nombre')).master.winfo_rooty()+
                                 button(app.tr('Editar nombre')).master.winfo_height(),
                                 root.winfo_rooty()+root.winfo_height())
            for title in actions:
                self.assertTrue(button(title).winfo_viewable())
            avatar.invoke()
            for name in 'AB':
                self.conn[0].entries[self.items[name]['drive_folder']]['name']='Demo'*37
            button(library).invoke()
            wait(lambda:button(restore))
            pane=root.grab_current()
            self.assertEqual(pane.title(),library)
            root.update_idletasks()
            self.assertIsNone(button(app.tr('Activar avisos de Steam')))
            for w in descendants(pane):
                if w is button(app.tr('Reintentar')):
                    self.assertFalse(w.winfo_ismapped())
                    continue
                if isinstance(w,(ttk.Button,ttk.Label)):
                    self.assertGreaterEqual(w.winfo_width(),w.winfo_reqwidth(),w.cget('text'))
                    self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),pane.winfo_rootx()+pane.winfo_width())
            labels=[w['text'] for w in descendants(pane) if isinstance(w,ttk.Label)]
            for name in 'AB':
                self.assertIn(name,labels)
                self.assertTrue(any(Path(self.games[name]['save']).name in t for t in labels))
                self.assertFalse(any(self.items[name]['game_id'][:12] in t for t in labels))
            boxes=[w for w in descendants(pane) if isinstance(w,ttk.Checkbutton)]
            self.assertEqual(len(boxes),5)
            self.assertTrue(all(w.instate(['!selected']) for w in boxes))
            self.assertLessEqual(pane.winfo_reqwidth(),root.winfo_screenwidth())
            self.assertLessEqual(pane.winfo_reqheight(),root.winfo_screenheight()-50)
            button(select).invoke()
            self.assertTrue(any(w.instate(['selected']) for w in boxes))
            export=button(app.tr('Exportar biblioteca a USB'))
            self.assertTrue(export.winfo_viewable())
            usb=Path.home()/'usb'
            usb.mkdir()
            with (patch('tkinter.filedialog.askdirectory',return_value=usb.anchor),
                  patch.object(messagebox,'askyesno') as ask,patch.object(messagebox,'showwarning') as warn):
                export.invoke()
                warn.assert_called_once()
                ask.assert_not_called()
            self.assertFalse(any(isinstance(w,ttk.Entry) and not (
                isinstance(w,ttk.Combobox) and w.instate(['readonly'])) for w in descendants(pane)))
            tick=[]
            def slow(*args):
                time.sleep(.25)
                return real(*args)
            real=app.export_library
            with (patch('tkinter.filedialog.askdirectory',return_value=str(usb)),
                  patch.object(messagebox,'askyesno',side_effect=[False,True]),
                  patch.object(messagebox,'showinfo') as info,
                  patch.object(messagebox,'showwarning') as warning,
                  patch.object(app,'export_library',side_effect=slow)):
                export.invoke()
                self.assertFalse(list(usb.iterdir()))
                root.after(50,lambda:tick.append(not info.called))
                export.invoke()
                wait(lambda:info.called or warning.called)
                warning.assert_not_called()
                self.assertEqual(tick,[True])
                self.assertTrue(next((usb/"SavePhoenix").iterdir()).name.startswith("Demo-"))
                self.assertEqual(len(list(usb.rglob('*.zip'))),5)
            button(library).invoke()
            wait(lambda:button(restore))
            with (patch('tkinter.filedialog.askdirectory',return_value=str(usb)),
                  patch.object(messagebox,'askyesno',return_value=True),
                  patch.object(messagebox,'showinfo') as info,
                  patch.object(messagebox,'showwarning') as warning,
                  patch.object(app,'export_library',side_effect=slow)):
                button(app.tr('Exportar biblioteca a USB')).invoke()
                button(app.tr('Cancelar')).invoke()
                wait(lambda:warning.called)
                info.assert_not_called()
                self.assertIn(app.tr('Exportación cancelada · {n} ZIP verificados').format(n=0),warning.call_args.args[1])
                self.assertEqual(len(list(usb.rglob('*.zip'))),5)
            error.assert_not_called()

    def test_selection_in_tk(self):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        # Finalize Tk cycles on this thread before another test starts workers.
        import gc
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.save_games(self.games)
        db.save_root('A','chosen','Demo')
        db.remember_account('A')

        def widgets(parent):
            for child in parent.winfo_children():
                yield child
                yield from widgets(child)

        def button(title):
            return next((w for w in widgets(root) if isinstance(w,ttk.Button) and w.cget('text')==title),None)

        def wait(predicate):
            end=time.monotonic()+5
            while time.monotonic()<end:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail('Timed out')

        def boxes():
            return [w for w in widgets(root.grab_current()) if isinstance(w,ttk.Checkbutton)]

        variables=[]
        boolean=tk.BooleanVar
        def track_variable(master=None,*args,**kwargs):
            var=boolean(master,*args,**kwargs)
            if isinstance(master,tk.Toplevel):
                variables.append(weakref.ref(var))
            return var

        def finish():
            wait(lambda:any(isinstance(w,ttk.Label) and str(w.cget('text')).startswith('Aplicados:') and (button('Reintentar').winfo_ismapped() or button(action))
                            for w in widgets(root)))
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
            # Closed dialogs must release Tk variables before another worker can collect them.
            self.assertTrue(variables)
            self.assertFalse(any(ref() is not None for ref in variables))
            variables.clear()

        def slot(name):return Path(self.games[name]['save'])/'slot'
        action='Restaurar seleccionados'
        with (patch.object(tk,'BooleanVar',track_variable),patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(messagebox,'askyesno',return_value=True) as confirm,
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False)):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            tick=threading.Event()
            wait(lambda:root.grab_current() is not None)
            self.assertTrue(confirm.called)
            wait(lambda:button(action))
            self.assertTrue(db.library_seen('A'))
            self.assertFalse(db.library_seen('B'))
            self.assertEqual(len(boxes()),5)
            self.assertTrue(all(not w.instate(['selected']) for w in boxes()))
            self.assertTrue(boxes()[3].instate(['disabled']))
            boxes()[0].invoke()
            self.assertFalse(button('Reintentar').winfo_ismapped())
            with patch.object(self.conn[0],'get',side_effect=ConnectionError):
                button(action).invoke()
                wait(lambda:button('Reintentar').winfo_ismapped())
                self.assertFalse(boxes())
                self.assertIsNone(button(action))
            with patch.object(folders,'discover',return_value=[]):
                button('Reintentar').invoke()
                wait(lambda:button('Reintentar').winfo_ismapped())
                self.assertFalse(boxes())
                self.assertIsNone(button(action))
            button('Reintentar').invoke()
            wait(lambda:button(action))
            self.assertEqual(len(boxes()),5)
            self.assertFalse(any(box.instate(['selected']) for box in boxes()))
            boxes()[0].invoke()
            with patch.object(messagebox,'askyesno',return_value=False) as decline:
                button(action).invoke()
                wait(lambda:decline.called and button(action) and button(action).instate(['disabled']))
                decline.assert_called_once()
                self.assertIn(self.games['A']['save'],decline.call_args.args[1])
                self.assertFalse(boxes()[0].instate(['selected']))
                boxes()[0].invoke()
                self.assertFalse(slot('A').exists())
            button(action).invoke()
            finish()
            self.assertEqual(slot('A').read_text(),'A')
            self.assertFalse(slot('B').exists())
            self.assertTrue(list(slot('A').parent.parent.glob('Asave.previa-*')))
            for scenario in ('changed','identity','corrupt','ok'):
                button('Biblioteca de Drive').invoke()
                wait(lambda:button(action))
                button('Seleccionar todos los listos').invoke()
                if scenario=='changed':
                    slot('B').write_text('local')
                    self.running.add(self.games['C']['exe'])
                    boxes()[4].invoke()
                if scenario=='identity':
                    db.remember_account('B')
                if scenario=='corrupt':
                    boxes()[4].invoke()
                    archive=next(Path(self.games['B']['cloud']).glob('*.zip'))
                    original=archive.read_bytes()
                    archive.write_bytes(b'bad')
                if scenario=='ok':
                    real=folders.discover
                    responsive=[]
                    def delayed(*args,**kwargs):
                        responsive.append(tick.wait(2))
                        return real(*args,**kwargs)
                    def observe_other(*args,**kwargs):
                        from perfil_db import Observation
                        other=ProfileDB()
                        current=other.load_games()['A']
                        task=Observation.capture(other.device,'A',current,'A')
                        other.mark_observed('A',task,current,'A')
                        return True
                    confirm.side_effect=observe_other
                    with patch.object(folders,'discover',side_effect=delayed):
                        root.after(50,tick.set)
                        button(action).invoke()
                        finish()
                    self.assertTrue(db.load_games()['A']['pending_backup'])
                    self.assertGreaterEqual(len(responsive),3)
                    self.assertTrue(all(responsive))
                else:
                    button(action).invoke()
                    finish()
                if scenario=='identity':
                    self.assertTrue(all(not slot(n).exists() for n in 'BCE'))
                    db.remember_account('A')
                if scenario=='changed':
                    self.assertEqual(slot('B').read_text(),'local')
                    self.assertFalse(slot('C').exists())
                    slot('B').unlink()
                    self.running.clear()
                if scenario=='corrupt':
                    self.assertFalse(slot('B').exists())
                    self.assertFalse(slot('C').exists())
                    archive.write_bytes(original)
            self.assertEqual(slot('B').read_text(),'B')
            self.assertEqual(slot('E').read_text(),'E')
            self.assertEqual(confirm.call_count,5)
            original=folders.discover
            def many(*args,**kw):
                if kw.get('game_id'):return original(*args,**kw)
                return [dict(self.items['D'],game_id=app.digest(str(i).encode()),drive_folder='new'+str(i),name='Demo '+str(i)) for i in range(30)]
            with patch.object(folders,'discover',side_effect=many):
                button('Biblioteca de Drive').invoke()
                wait(lambda:button(action))
                self.assertEqual(len(boxes()),30)
                self.assertTrue(button(action).instate(['disabled']))
                links=[w for w in widgets(root.grab_current()) if isinstance(w,ttk.Button) and w['text']=='Vincular juego']
                links[-1].focus_force()
                root.update()
                self.assertLess(links[-1].winfo_rooty(),button(action).winfo_rooty())
                pane=root.grab_current()
                pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
            error.assert_not_called()
            self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in self.conn[0].calls))

    def test_legacy_only_missing_fields(self):
        original=self.games['A']
        item=self.items['A']
        for fields in [('game_id',),('drive_folder',),('game_id','drive_folder')]:
            profile={k:v for k,v in original.items() if k not in fields}
            games={'Alias':profile}
            with self.assertRaises(app.IncompleteLink):
                app.library_candidate(games,item,self.conn,lambda:None)
            _,_,patch_ids=app.library_link(games,item,self.conn,lambda:None)
            self.assertEqual(dict(profile,**patch_ids),original)
            self.assertEqual(set(patch_ids),set(fields))
        for change in (dict(account='B'),dict(drive_root='other'),dict(key='c'*64),
                       dict(game_key='b'*64),dict(game_id='c'*64),dict(drive_folder='wrong'),
                       dict(drive_folder=''),dict(game_id=None),dict(pending_upload=True)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                app.library_link({'Demo':dict(profile,**change)},item,self.conn,lambda:None)
        with self.assertRaises(ValueError):
            app.library_link(dict(A=profile,B=profile),item,self.conn,lambda:None)
        drive=self.conn[0]
        drive.folder('duplicate','Alias','chosen',drive.entries[item['drive_folder']]['appProperties'])
        with self.assertRaises(ValueError):
            app.library_link(games,item,self.conn,lambda:None)
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in drive.calls))

    def test_preview_never_recovers_journal(self):
        with patch.object(app,'paths',side_effect=AssertionError('write-capable path')):
            self.assertEqual(self.preview('A')[0],'A')
            marker=app.restore_marker(Path(self.games['A']['save']))
            marker.write_text('fixture')
            with self.assertRaisesRegex(ValueError,'restauración pendiente'):self.preview('A')
            self.assertEqual(marker.read_text(),'fixture')

    def test_library_block_reasons(self):
        g=self.games['A']
        with patch.dict(g,exe=''):
            with self.assertRaisesRegex(ValueError,'exe'):self.preview('A')
        with patch.dict(g,save=str(Path.home()/'missing')):
            with self.assertRaisesRegex(ValueError,'rutas'):self.preview('A')
        for state in (True,None):
            with patch('vigilancia.snapshot',return_value={g['exe']:state}):
                with self.assertRaisesRegex(ValueError,'abierto'):self.preview('A')
        with patch.dict(g,pending_upload=True):
            with self.assertRaisesRegex(ValueError,'Subida pendiente'):self.preview('A')
        _,version,_=self.preview('A')
        drive=self.conn[0]
        tag,=[k for k,row in drive.entries.items() if row['name']==version]
        with patch.dict(drive.entries[tag],md5Checksum='bad'):
            # No verifiable version remains, so discovery rejects the folder itself.
            with self.assertRaisesRegex(ValueError,'No se pudo verificar la biblioteca'):self.preview('A')
        with patch.dict(drive.entries[tag],md5Checksum='0'*32):
            with self.assertRaisesRegex(ValueError,'Falló la verificación'):self.preview('A')
        archive=Path(g['cloud'])/version
        archive.rename(archive.with_suffix('.tmp'))
        with self.assertRaisesRegex(ValueError,'Faltan descargas'):self.preview('A')
        archive.with_suffix('.tmp').rename(archive)
        app.apply_ready(g,version,lambda:None)
        (Path(g['save'])/'slot').write_text('changed')
        with self.assertRaisesRegex(ValueError,'cambios locales'):self.preview('A')
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in drive.calls))

    def cached_versions(self):
        g=self.games['A']
        first=self.preview('A')[1]
        app.apply_ready(g,first,lambda:None)
        slot=Path(g['save'])/'slot'
        slot.write_text('latest')
        app.backup(g)
        folders.sync(self.conn,g)
        g.pop('pending_upload')
        g['synced_id']=g['id']
        self.conn[0].calls.clear()
        return g,slot,first

    def test_interlock_unlink(self):
        self.interlock('unlink')

    def test_interlock_stage(self):
        self.interlock('stage')

    def test_interlock_manual(self):
        self.interlock('manual')

    def interlock(self,point):
        from perfil_db import Observation
        g,slot,first=self.cached_versions()
        slot.write_text('later-unbacked')
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        db.save_games(self.games)
        other=ProfileDB()
        task=Observation.capture(db.device,'A',g,'A')
        marker=app.restore_marker(slot.parent)
        calls=[]
        def inject():
            try:other.mark_observed('A',task,g,'A' if point!='stage' else 'other')
            except BlockingIOError:calls.append('deferred')
            else:calls.append('admitted')
        rename,unlink=Path.rename,Path.unlink
        def moving(path,target):
            if point=='stage' and target==slot.parent:inject()
            if point=='manual' and path==slot.parent:inject()
            return rename(path,target)
        def removing(path,*a,**kw):
            if point=='unlink' and path==marker:inject()
            return unlink(path,*a,**kw)
        def guard():db.require_unobserved('A',g,'A',{})
        args=(self.games,self.items['A'],self.conn,guard,'A',first)
        review=app.review_library_version(*args)
        with patch.object(Path,'rename',moving),patch.object(Path,'unlink',removing):
            if point=='manual':
                prior=app.restore(g,Path(g['cloud'])/first,manual=True,require_closed=guard)
                self.assertEqual((prior/'slot').read_text(),'later-unbacked')
            else:app.restore_library_version(*args,review)
        self.assertEqual(calls,['deferred'])
        self.assertFalse(db.observations())
        self.assertFalse(marker.exists())

    def test_other_observed(self):
        from perfil_db import Observation
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        db.save_games(self.games)
        expected=db.load_games()
        other=ProfileDB()
        task=Observation.capture(db.device,'A',expected['A'],'A')
        other.mark_observed('A',task,expected['A'],'A')
        args=(self.games,self.items['B'],self.conn,lambda:None,'B',self.preview('B')[1])
        review=app.review_library_version(*args)
        profile,_=app.restore_library_version(*args,review)
        db.commit_library_restore('A',db.root_for('A'),expected,'B',args[-1],profile['base'],False)
        self.assertTrue(db.load_games()['A']['pending_backup'])
        self.assertEqual(db.load_games()['B']['id'],args[-1])

    def test_cached_manual_recheck_and_previous(self):
        g,slot,first=self.cached_versions()
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',first)
        review=app.review_library_version(*args)
        slot.write_text('unsaved')
        with self.assertRaises(ValueError):app.restore_library_version(*args,review)
        review=app.review_library_version(*args)
        with patch.dict(g,drive_root='wrong'):
            with self.assertRaises(ValueError):app.restore_library_version(*args,review)
        with patch.dict(self.conn[1],permissionId='B'):
            with self.assertRaises(ValueError):app.restore_library_version(*args,review)
        with patch('vigilancia.snapshot',return_value={g['exe']:True}):
            with self.assertRaises(ValueError):app.restore_library_version(*args,review)
        with patch.object(app,'write_snapshot',side_effect=OSError('full')):
            with self.assertRaises(OSError):app.restore_library_version(*args,review)
        self.assertEqual(slot.read_text(),'unsaved')
        rename=Path.rename
        def fail_publish(source,target):
            if target==slot.parent and source.name.startswith('.savephoenix-stage-'):
                raise OSError('blocked')
            return rename(source,target)
        with patch.object(Path,'rename',fail_publish):
            with self.assertRaises(OSError):app.restore_library_version(*args,review)
        self.assertEqual(slot.read_text(),'unsaved')
        self.assertEqual(g['id'],g['synced_id'])
        self.assertFalse(app.restore_marker(slot.parent).exists())
        archive=Path(g['cloud'])/first
        import zipfile
        archive.write_bytes(b'invalid')
        with self.assertRaises(zipfile.BadZipFile):app.restore_library_version(*args,review)
        self.assertEqual(slot.read_text(),'unsaved')

    def test_receiver_accepts_only_empty_head(self):
        g,slot,first=self.cached_versions()
        head=g.pop('id')
        g.pop('base')
        args=(self.games,self.items['A'],self.conn,lambda:None,'A')
        with self.assertRaises(ValueError):app.review_library_version(*args,head)
        slot.unlink()
        with self.assertRaises(ValueError):app.review_library_version(*args,first)
        review=app.review_library_version(*args,head)
        slot.write_text('late')
        with self.assertRaises(ValueError):app.restore_library_version(*args,head,review)
        self.assertEqual(slot.read_text(),'late')
        slot.unlink()
        app.restore_library_version(*args,head,review)
        self.assertEqual(slot.read_text(),'latest')

    def test_cached_payload_and_conflict(self):
        import zipfile
        g,slot,first=self.cached_versions()
        path=Path(g['cloud'])/first
        duplicate=path.with_name(first[:-14]+'0123456789.zip')
        duplicate.write_bytes(path.read_bytes())
        drive=self.conn[0]
        drive.archive('extra',duplicate.name,duplicate.read_bytes(),g['key'],g['drive_folder'])
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',first)
        with self.assertRaisesRegex(ValueError,'conflicto'):app.review_library_version(*args)
        duplicate.unlink()
        drive.entries.pop('extra')
        tag,=[k for k,row in drive.entries.items() if row['name']==first]
        with zipfile.ZipFile(path) as archive:metadata=archive.read('index.json')
        for filename in ['data/slot','data/../slot']:
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('index.json',metadata)
                archive.writestr(filename,b'tampered')
            drive.archive(tag,first,path.read_bytes(),g['key'],g['drive_folder'])
            with self.assertRaises(ValueError):app.review_library_version(*args)
        self.assertEqual(slot.read_text(),'latest')

    def test_manual_does_not_recover_a_new_marker(self):
        import json
        g,slot,version=self.cached_versions()
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',version)
        review=app.review_library_version(*args)
        restore=app.restore
        marker=app.restore_marker(slot.parent)
        contents=json.dumps({'previous':slot.parent.name+'.previa-12345678'})
        def inject(*args,**kwargs):
            marker.write_text(contents)
            return restore(*args,**kwargs)
        with patch.object(app,'restore',inject),self.assertRaises(ValueError):
            app.restore_library_version(*args,review)
        self.assertEqual(marker.read_text(),contents)
        self.assertEqual(slot.read_text(),'latest')

    def test_late_manual_changes(self):
        for change in ('destination','parent','exe','cache','selected','prior_missing',
                       'prior_corrupt','prior_replaced','remote','marker','stage','old'):
            with self.subTest(change=change):
                case=LibraryRestore()
                case.setUp()
                try:case.late_change(change)
                finally:case.doCleanups()

    def late_change(self,change):
        import shutil
        g,slot,version=self.cached_versions()
        parent=slot.parent.with_name('dedicated')
        parent.mkdir()
        dest=parent/'save'
        slot.parent.rename(dest)
        slot=dest/'slot'
        g['save']=str(dest)
        cache=Path(g['cloud'])
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',version)
        review=app.review_library_version(*args)
        original=shutil.copyfileobj
        touched=[]
        def inject(src,out,*a):
            original(src,out,*a)
            if '.savephoenix-stage-' not in str(getattr(out,'name','')):return
            touched.append(True)
            prior,=cache.glob('Previa-*/*.zip')
            if change.startswith('prior'):
                if change=='prior_missing':prior.unlink()
                elif change=='prior_corrupt':prior.write_bytes(b'bad')
                else:
                    previous=prior.with_suffix('.hold')
                    prior.rename(previous)
                    shutil.copyfile(previous,prior)
            elif change=='marker':app.restore_marker(dest).write_text('foreign')
            elif change=='remote':
                self.conn[0].archive('extra',version[:-14]+'0123456789.zip',
                                     (cache/version).read_bytes(),g['key'],g['drive_folder'])
            elif change=='parent':
                moved=parent.with_name('other-parent')
                parent.rename(moved)
                parent.mkdir()
                for child in moved.iterdir():child.rename(parent/child.name)
            elif change=='old':
                dest.with_name('save.previa-12345678').mkdir()
            else:
                p={'destination':dest,'exe':Path(g['exe']),
                   'cache':cache,'selected':cache/version,'stage':Path(out.name).parent}[change]
                old=p.with_name('displaced')
                p.rename(old)
                if old.is_dir():shutil.copytree(old,p)
                else:shutil.copyfile(old,p)
        with patch.object(shutil,'copyfileobj',inject), patch.object(app.uuid,'uuid4') as token:
            token.return_value.hex='12345678'+'a'*24
            with self.assertRaises((ValueError,OSError)):
                app.restore_library_version(*args,review)
        self.assertTrue(touched)
        self.assertEqual(slot.read_text(),'latest')
        self.assertEqual(g['id'],g['synced_id'])
        if change=='marker':self.assertEqual(app.restore_marker(dest).read_text(),'foreign')
        if change=='stage':self.assertTrue(list(parent.glob('.savephoenix-stage-*')))

    def test_final_single_root_checks(self):
        for fault in ('destination','marker','unlink'):
            with self.subTest(fault=fault):
                case=LibraryRestore()
                case.setUp()
                try:case.final_single_root(fault)
                finally:case.doCleanups()

    def final_single_root(self,fault):
        from copy import deepcopy
        import zipfile
        g,slot,version=self.cached_versions()
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',version)
        review=app.review_library_version(*args)
        dest=slot.parent
        marker=app.restore_marker(dest)
        rename,unlink,restore=Path.rename,Path.unlink,app.restore
        attempts=[]
        profiles=[]
        moved=[]
        def capture(profile,*args,**kwargs):
            profiles.append((profile,deepcopy(profile)))
            return restore(profile,*args,**kwargs)
        def publish(source,target):
            if source==dest:moved.append(target)
            rename(source,target)
            if target==dest and source.name.startswith('.savephoenix-stage-'):
                if fault=='destination':
                    slot.write_text('unexpected')
                elif fault=='marker':
                    rename(marker,marker.with_suffix('.original'))
                    marker.write_text('foreign')
        def remove(path,*args,**kwargs):
            if path==marker:
                attempts.append(path)
                if fault=='unlink':raise PermissionError('locked')
            return unlink(path,*args,**kwargs)
        with (patch.object(Path,'rename',publish),patch.object(Path,'unlink',remove),
              patch.object(app,'restore',capture),self.assertRaises(
                  PermissionError if fault=='unlink' else ValueError)):
            app.restore_library_version(*args,review)
        self.assertEqual(attempts,[marker] if fault=='unlink' else [])
        self.assertTrue(marker.exists())
        if fault=='marker':self.assertEqual(marker.read_text(),'foreign')
        self.assertEqual(slot.read_text(),'unexpected' if fault=='destination' else 'A')
        profile,before=profiles[0]
        self.assertEqual(profile,before)
        self.assertEqual(g['id'],g['synced_id'])
        old,=moved
        self.assertEqual((old/'slot').read_text(),'latest')
        prior,=Path(g['cloud']).glob('Previa-*/*.zip')
        with zipfile.ZipFile(prior) as archive:
            self.assertEqual(archive.read('data/slot'),b'latest')

    def test_manual_multiple_transaction(self):
        import ubicaciones
        g=self.games['A']
        dest=Path(g['save'])
        extra=dest.parent/'other.sav'
        g['locations']=[dict(path=str(dest),kind='folder',label='a'),
                        dict(path=str(extra),kind='file',label='b')]
        slot=dest/'slot'
        slot.write_text('first')
        extra.write_text('first')
        g['id']=next(Path(g['cloud']).glob('PG-*.zip')).name
        app.backup(g)
        folders.sync(self.conn,g)
        g.pop('pending_upload')
        slot.write_text('later')
        extra.write_text('later')
        args=(self.games,self.items['A'],self.conn,lambda:None,'A',g['id'])
        review=app.review_library_version(*args)
        marker=ubicaciones.journal(app.roots(g))
        get=self.conn[0].get
        def no_get_after_publish(*a,**kw):
            self.assertFalse(marker.exists())
            return get(*a,**kw)
        rename=Path.rename
        reached=[]
        def fail(source,target):
            if source==extra:
                reached.append(slot.read_text())
                raise OSError('blocked')
            return rename(source,target)
        with patch.object(self.conn[0],'get',no_get_after_publish):
            with patch.object(Path,'rename',fail),self.assertRaises(OSError):
                app.restore_library_version(*args,review)
            self.assertEqual(reached,['first'])
            self.assertFalse(marker.exists())
            self.assertEqual([slot.read_text(),extra.read_text()],['later','later'])
            def replace_second(source,target):
                rename(source,target)
                if target==dest and source.name=='item':
                    rename(extra,extra.with_suffix('.hold'))
                    extra.write_text('later')
            with patch.object(Path,'rename',replace_second),self.assertRaises(ValueError):
                app.restore_library_version(*args,review)
            self.assertFalse(marker.exists())
            self.assertEqual([slot.read_text(),extra.read_text()],['later','later'])
            review=app.review_library_version(*args)
            app.restore_library_version(*args,review)
            self.assertEqual([slot.read_text(),extra.read_text()],['first','first'])
            self.assertFalse(marker.exists())

    def test_review_blocks_commit_and_link(self):
        from perfil_db import Observation
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        games=dict(self.games,A=dict(self.games['A']))
        missing={'drive_folder':games['A'].pop('drive_folder')}
        db.save_games(games)
        expected=db.load_games()
        other=ProfileDB()
        intent=Observation.capture(db.device,'A',expected['A'],'A')
        other.mark_observed('A',intent,expected['A'],'changed')
        with self.assertRaises(PermissionError):
            db.complete_drive_link('A',expected['A'],missing)
        with self.assertRaises(PermissionError):
            db.commit_library_restore('A',db.root_for('A'),expected,'A','version',{},True)
        self.assertEqual(db.load_games(),expected)

    def test_library_commit_locked_and_scoped(self):
        import sqlite3
        from contextlib import contextmanager
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        db.save_games(self.games)
        expected=db.load_games()
        args=('A',db.root_for('A'),expected,'A','version',{'slot':'hash'},True)
        other=ProfileDB()
        # A second connection wins after the caller's guard but before BEGIN.
        other.save_games(dict(expected,B=dict(expected['B'],save='different')))
        with self.assertRaises(PermissionError):db.commit_library_restore(*args)
        self.assertEqual(other.load_games()['B']['save'],'different')
        other.save_games(expected)
        other.remember_account('B')
        with self.assertRaises(PermissionError):db.commit_library_restore(*args)
        other.remember_account('A')
        other.save_root('A','other','Demo')
        with self.assertRaises(PermissionError):db.commit_library_restore(*args)
        other.save_root('A','chosen','Demo')
        connect=db._connect
        attempts=[]
        def contender(sql):
            if sql.startswith('UPDATE games'):
                conn=sqlite3.connect(db.path,timeout=0)
                try:conn.execute('BEGIN IMMEDIATE')
                except sqlite3.OperationalError as exc:attempts.append(exc.sqlite_errorcode)
                finally:conn.close()
        @contextmanager
        def racing():
            with connect() as conn:
                conn.set_trace_callback(contender)
                yield conn
        with patch.object(db,'_connect',racing):
            updated=db.commit_library_restore(*args)
        self.assertEqual(attempts,[sqlite3.SQLITE_BUSY])
        self.assertEqual(updated,dict(expected['A'],id='version',base={'slot':'hash'},manual_restore=True))
        self.assertEqual(other.load_games(),dict(expected,A=updated))
        with self.assertRaises(PermissionError):db.commit_library_restore(*args)

    def test_callback_path_race(self):
        self.callback_race('path')

    def test_callback_account_race(self):
        self.callback_race('account')

    def callback_race(self,change):
        from test_main_window import descendants
        import gc
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        g,slot,first=self.cached_versions()
        slot.write_text('local')
        db=ProfileDB()
        db.save_games(self.games)
        db.save_root('A','chosen','Demo')
        db.remember_account('A')
        db.library_seen('A',mark=True)
        applied=[]
        durable=[]
        real=app.restore_library_version
        def intercept(*args):
            result=real(*args)
            applied.append(args[4])
            if len(applied)==1:
                other=ProfileDB()
                profiles=other.load_games()
                if change=='path':
                    profiles['B']['save']=str(Path.home()/'new-target')
                    other.save_games(profiles)
                else:other.remember_account('B')
                durable.append(profiles)
            return result
        def button(title):
            return next((w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==title),None)
        def wait(check):
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                root.update()
                if check():return
                time.sleep(.01)
            self.fail('Timed out')
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(messagebox,'askyesno',return_value=True) as ask,
              patch.object(app,'restore_library_version',side_effect=intercept),
              patch.object(app,'monitor_supported',return_value=False),
              patch('first_use.pending',return_value=(False,False))):
            app.main()
            wait(lambda:any(isinstance(w,ttk.Label) and 'Google Drive conectado.' in w['text'] for w in descendants(root)))
            button('Biblioteca de Drive').invoke()
            wait(lambda:button('Restaurar seleccionados'))
            pane=root.grab_current()
            boxes=[w for w in descendants(pane) if isinstance(w,ttk.Checkbutton)]
            for box in boxes[:2]:box.invoke()
            button('Restaurar seleccionados').invoke()
            def failed():
                return any(isinstance(w,ttk.Label) and 'no se pudo guardar el perfil' in w['text'] for w in descendants(pane))
            wait(lambda:failed() or len(applied)>1 or button('Reintentar').winfo_ismapped())
            self.assertEqual(db.load_games(),durable[0])
            self.assertEqual(db.last_account(),'B' if change=='account' else 'A')
            self.assertEqual(applied,['A'])
            self.assertTrue(failed())
            self.assertEqual(ask.call_count,1)
            self.assertEqual(slot.read_text(),'latest')
            self.assertFalse((Path(self.games['B']['save'])/'slot').exists())
            self.assertFalse((Path.home()/'new-target').exists())
            self.assertTrue(any(app.info(p)['files']=={'slot':app.digest(b'local')}
                                for p in Path(g['cloud']).glob('Previa-*/*.zip')))

    def test_cached_manual_tk(self):
        from test_main_window import descendants
        import gc
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        g,slot,first=self.cached_versions()
        for key in 'BCDE':
            self.conn[0].entries[self.items[key]['drive_folder']]['trashed']=True
        latest=g['id']
        self.assertNotIn('steam_id',g)
        original={p.name:p.read_bytes() for p in app.history(g)}
        db=ProfileDB()
        name='NFS Most Wanted 2005'
        db.save_games({name:g})
        db.save_root('A','chosen','Demo')
        db.remember_account('A')
        db.library_seen('A',mark=True)
        def button(text):
            return next((w for w in descendants(root) if isinstance(w,ttk.Button) and w['text']==text),None)
        def wait(predicate):
            end=time.monotonic()+5
            while time.monotonic()<end:
                root.update()
                if predicate():return
                time.sleep(.01)
            self.fail([w['text'] for w in descendants(root) if isinstance(w,ttk.Label)])
        action='Restaurar seleccionados'
        def select(index=0):
            pane=root.grab_current()
            picker=next(w for w in descendants(pane) if isinstance(w,ttk.Combobox))
            self.assertEqual(len(picker['values']),2)
            picker.current(index)
            picker.event_generate('<<ComboboxSelected>>')
            box=next(w for w in descendants(pane) if isinstance(w,ttk.Checkbutton))
            root.update_idletasks()
            for event in ('<Enter>','<ButtonPress-1>','<ButtonRelease-1>'):
                box.event_generate(event,x=6,y=10)
            self.assertTrue(box.instate(['selected']))
            self.assertTrue(button(action).instate(['!disabled']))
        with (patch.object(app,'apply_ready',side_effect=AssertionError) as old,
              patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn),
              patch.object(messagebox,'askyesno',side_effect=[False,True,True]) as ask,
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False),
              patch('first_use.pending',return_value=(False,False))):
            app.main()
            wait(lambda:any(isinstance(w,ttk.Label) and 'Google Drive conectado.' in w['text'] for w in descendants(root)))
            button('Biblioteca de Drive').invoke()
            wait(lambda:button(action))
            self.assertEqual(len([w for w in descendants(root.grab_current()) if isinstance(w,ttk.Checkbutton)]),1)
            for scenario in ('observation','account','path','game','archive'):
                state=db.load_games()
                expected=slot.read_bytes()
                path=Path(g['cloud'])/latest
                def race(*args,**kw):
                    if scenario=='observation':
                        from perfil_db import Observation
                        task=Observation.capture(db.device,name,state[name],'A')
                        db.mark_observed(name,task,state[name],'changed')
                    if scenario=='account':db.remember_account('B')
                    if scenario=='path':db.save_games({name:dict(state[name],save=str(Path.home()/'unapproved'))})
                    if scenario=='game':self.running.add(g['exe'])
                    if scenario=='archive':path.write_bytes(b'changed')
                    return True
                select()
                with patch.object(messagebox,'askyesno',side_effect=race) as question:
                    button(action).invoke()
                    wait(lambda:button('Reintentar').winfo_ismapped())
                    question.assert_called_once()
                self.assertEqual(slot.read_bytes(),expected)
                self.assertFalse(list(Path(g['cloud']).glob('Previa-*')))
                self.assertFalse((Path.home()/'unapproved').exists())
                self.running.clear()
                if scenario=='observation':
                    self.assertEqual(db.load_games(),state)
                    button('Reintentar').invoke()
                    wait(lambda:button(action))
                    self.assertTrue(button(action).instate(['disabled']))
                    self.assertTrue(next(w for w in descendants(root.grab_current())
                                         if isinstance(w,ttk.Checkbutton)).instate(['disabled']))
                    with db._connect() as conn:
                        conn.execute('DELETE FROM observations WHERE device_id=? AND name=?',(db.device,name))
                db.remember_account('A')
                db.save_games(state)
                if scenario=='archive':path.write_bytes(original[latest])
                button('Reintentar').invoke()
                wait(lambda:button(action))
            self.assertTrue(button('Seleccionar todos los listos').instate(['disabled']))
            self.assertTrue(button(action).instate(['disabled']))
            self.assertIsNone(button('Restaurar esta versión'))
            self.assertTrue(button(action).winfo_viewable())
            select()
            picker=next(w for w in descendants(root.grab_current()) if isinstance(w,ttk.Combobox))
            picker.set('')
            button(action).invoke()
            ask.assert_not_called()
            picker.current(1)
            picker.event_generate('<<ComboboxSelected>>')
            self.assertTrue(button(action).instate(['disabled']))
            select()
            latest_zip=Path(g['cloud'])/latest
            latest_zip.write_bytes(b'invalid')
            button(action).invoke()
            wait(lambda:button('Reintentar').winfo_ismapped())
            ask.assert_not_called()
            latest_zip.write_bytes(original[latest])
            button('Reintentar').invoke()
            wait(lambda:button(action))
            slot.write_text('different')
            saved_before=db.load_games()
            select()
            button(action).invoke()
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
            self.assertTrue(pane.winfo_exists())
            self.assertTrue(any(isinstance(w,ttk.Label) and 'transferencia en curso' in w['text']
                                for w in descendants(pane)))
            wait(lambda:ask.called and button(action) and not button(action).instate(['!disabled']))
            self.assertEqual(db.load_games(),saved_before)
            self.assertEqual(slot.read_text(),'different')
            self.assertFalse(list(Path(g['cloud']).glob('Previa-*')))
            for i,version,expected in [(0,latest,'latest'),(1,first,'A')]:
                select(i)
                before=slot.read_text()
                previous=button(action)
                button(action).invoke()
                wait(lambda:button(action) and button(action) is not previous)
                self.assertNotIn(version,ask.call_args.args[1])
                self.assertIn('UTC',ask.call_args.args[1])
                self.assertIn(g['save'],ask.call_args.args[1])
                self.assertEqual(ask.call_args.kwargs['default'],'no')
                self.assertEqual(slot.read_text(),expected)
                saved=db.load_games()[name]
                self.assertEqual(saved['id'],version)
                self.assertTrue(saved['manual_restore'])
                self.assertEqual(saved['synced_id'],latest)
                self.assertNotIn('pending_upload',saved)
                self.assertTrue(any(app.info(p)['files']=={'slot':app.digest(before.encode())}
                                    for p in Path(g['cloud']).glob('Previa-*/*.zip')))
            select()
            with patch.object(ProfileDB,'commit_library_restore',side_effect=OSError),patch.object(messagebox,'askyesno',return_value=True):
                button(action).invoke()
                wait(lambda:button('Cerrar') and button('Cerrar').winfo_ismapped())
                self.assertTrue(any(isinstance(w,ttk.Label) and 'no se pudo guardar el perfil' in w['text']
                                    for w in descendants(pane)))
                self.assertIsNone(button(action))
                self.assertEqual(db.load_games()[name]['id'],first)
                reopened=ProfileDB().load_games()[name]
                marker=app.restore_marker(slot.parent)
                self.assertTrue(marker.exists())
                previous_slot=app.previous_directory(slot.parent,marker)/'slot'
                self.assertEqual(previous_slot.read_text(),'A')
                self.assertEqual(slot.read_text(),'latest')
                slot.write_text('after crash')
                plan=app.recovery_plan(reopened)
                app.recover_pending(reopened,plan,lambda:None)
                self.assertEqual(slot.read_text(),'after crash')
                self.assertEqual(previous_slot.read_text(),'A')
                self.assertFalse(marker.exists())
            old.assert_not_called()
            self.assertFalse(button('Reintentar').winfo_ismapped())
            error.assert_not_called()
        self.assertEqual(original,{p.name:p.read_bytes() for p in app.history(g)})
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in self.conn[0].calls))

    def test_new_id_with_identical_progress_is_not_selectable(self):
        g=self.games['A']
        app.apply_ready(g,self.preview('A')[1],lambda:None)
        other=dict(g)
        other.pop('base')
        app.backup(other)
        self.assertNotEqual(other['id'],g['id'])
        folders.sync(self.conn,other)
        with self.assertRaisesRegex(ValueError,'Sin versión'):self.preview('A')

    def test_older_drive_cannot_replace_new_local(self):
        g=self.games['A']
        app.apply_ready(g,self.preview('A')[1],lambda:None)
        slot=Path(g['save'])/'slot'
        slot.write_text('newer local')
        app.backup(g)
        with self.assertRaisesRegex(ValueError,'Subida pendiente'):self.preview('A')
        g.pop('pending_upload')  # Legacy profiles without a pending flag must also fail closed.
        with self.assertRaisesRegex(ValueError,'falta en Drive'):self.preview('A')
        self.assertEqual(slot.read_text(),'newer local')
        self.assertEqual(len(app.history(g)),2)

    def test_pl01_repair_in_tk(self):
        self.repair_window(newer=False)

    def test_manual_repair_newer_in_tk(self):
        self.repair_window(newer=True)

    def repair_window(self,newer):
        import gc
        import intercambio
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        self.addCleanup(root.destroy)
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        db.library_seen('A',mark=True)
        # Reproduce PL01: backup and exchange on this same PC, no saved folder ID.
        g=self.games['A'].copy()
        app.apply_ready(g,self.preview('A')[1],lambda:None)
        g.pop('drive_folder')
        g.update(device='Demo',game_name='Example',on_exit=False)
        slot=Path(g['save'])/'slot'
        slot.write_text('example')
        app.backup(g)
        intercambio.exchange(g,self.conn,lambda:None,db=db)
        self.assertNotIn('drive_folder',g)
        g.pop('pending_upload')
        g['synced_id']=g['id']
        if newer:
            other=dict(g,save=str(Path.home()/'other'))
            Path(other['save']).mkdir()
            (Path(other['save'])/'slot').write_text('new')
            app.backup(other)
            folders.sync(self.conn,other)
            g.pop('game_id')
        db.save_games({'Example':g})
        drive=self.conn[0]
        drive.calls.clear()
        cache=Path(g['cloud'])
        original={p.name:p.read_bytes() for p in cache.iterdir()}
        def tree(w):
            for child in w.winfo_children():
                yield child
                yield from tree(child)
        def button(text):
            return next((w for w in tree(root) if isinstance(w,ttk.Button) and w.cget('text')==text),None)
        def label(text):
            return any(isinstance(w,ttk.Label) and text in w.cget('text') for w in tree(root))
        def wait(check):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if check():return
                time.sleep(.01)
            self.fail('timeout')
        def close():
            pane=root.grab_current()
            pane.tk.call(pane.protocol('WM_DELETE_WINDOW'))
        def verify_row():
            wait(lambda:button('Seleccionar todos los listos') and
                 (label('Listo para restaurar') if newer else label('Ya está en el historial')))
            self.assertIsNone(button('Reparar vínculo'))
            self.assertEqual(button('Seleccionar todos los listos').instate(['disabled']),not newer)
            if newer:
                self.assertTrue(label('Listo para restaurar'))
                button('Seleccionar todos los listos').invoke()
                boxes=[w for w in tree(root.grab_current()) if isinstance(w,ttk.Checkbutton)]
                self.assertEqual([w.instate(['selected']) for w in boxes],[True,False,False,False,False])
                picker=next(w for w in tree(root.grab_current()) if isinstance(w,ttk.Combobox))
                picker.current(1)
                picker.event_generate('<<ComboboxSelected>>')
                button('Seleccionar todos los listos').invoke()
                self.assertFalse(any(w.instate(['selected']) for w in boxes))
                self.assertTrue(button('Restaurar seleccionados').instate(['disabled']))
        with (patch.object(tk,'Tk',return_value=root),patch.object(root,'mainloop'),
              patch('nube.credentials_path',return_value=Path(__file__)),
              patch('nube.connect',return_value=self.conn) as login,
              patch.object(messagebox,'askyesno',side_effect=[False,True,True]),
              patch.object(messagebox,'showerror') as error,
              patch.object(app,'monitor_supported',return_value=False),
              patch.object(app,'restore') as restore,patch('nube.sync') as sync):
            with patch('first_use.pending', return_value=(False, False)):
                app.main()
            wait(lambda:login.called and label('Google Drive conectado.'))
            button('Biblioteca de Drive').invoke()
            for changed in (True,False):
                wait(lambda:button('Reparar vínculo'))
                self.assertTrue(button('Restaurar seleccionados').instate(['disabled']))
                if changed:
                    button('Reparar vínculo').invoke()
                    self.assertEqual(db.load_games()['Example'],g)
                    db.remember_account('B')
                if changed:
                    button('Reparar vínculo').invoke()
                    wait(lambda:label('No se pudo verificar la biblioteca'))
                    self.assertEqual(db.load_games()['Example'],g)
                    db.remember_account('A')
                    self.assertIsNotNone(button('Reintentar'))
                    button('Reintentar').invoke()
                else:
                    # Verification succeeds; the follow-up full catalog read fails.
                    discover=folders.discover
                    def flaky(*args,**kwargs):
                        if 'game_id' not in kwargs:raise ConnectionError()
                        return discover(*args,**kwargs)
                    with patch.object(folders,'discover',side_effect=flaky):
                        button('Reparar vínculo').invoke()
                        wait(lambda:label('No se pudo verificar la biblioteca'))
                    self.assertIsNone(button('Reparar vínculo'))
                    self.assertFalse(button('Reintentar').instate(['disabled']))
                    self.assertTrue(label('Identidad vinculada'))
                    button('Reintentar').invoke()
                    wait(lambda:db.load_games()['Example'].get('drive_folder'))
                    verify_row()
                    saved=ProfileDB().load_games()['Example']
                    self.assertEqual(saved,dict(g,drive_folder=self.items['A']['drive_folder'],game_id=g['game_key']))
                    if newer:self.assertEqual(app.library_candidate({'Example':saved},self.items['A'],self.conn,lambda:None)[1],other['id'])
            close()
            button('Biblioteca de Drive').invoke()
            verify_row()
            close()
            restore.assert_not_called()
            sync.assert_not_called()
            error.assert_not_called()
        self.assertEqual(original,{p.name:p.read_bytes() for p in cache.iterdir()})
        self.assertEqual(slot.read_text(),'example')
        self.assertTrue(all(c[0]=='get' and c[2].get('alt')!='media' for c in drive.calls))

    def test_repair_does_not_overwrite_changed_profile(self):
        db=ProfileDB()
        db.remember_account('A')
        db.save_root('A','chosen','Demo')
        old=self.games['A'].copy()
        folder=old.pop('drive_folder')
        changed=dict(old,drive_folder='another')
        db.save_games({'Example':changed})
        with self.assertRaises(PermissionError):
            db.complete_drive_link('Example',old,dict(drive_folder=folder))
        self.assertEqual(db.load_games()['Example'],changed)
        with self.assertRaises(ValueError):
            db.complete_drive_link('Example',changed,dict(drive_folder=folder))
