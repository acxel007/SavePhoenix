import gc
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import Partidas
import idiomas
from perfil_db import ProfileDB
from test_main_window import descendants,wait_history,wait_backup


class Sidebar(unittest.TestCase):
    def test_inventory_navigation(self):
        import time,threading
        tree=self.window(31)
        wait_history(self.root)
        real=Partidas.local_inventory
        calls=[]
        ticks=[]
        def slow(g):
            calls.append((g['cloud'],threading.get_ident()))
            time.sleep(.4)
            return real(g)
        def select(i):
            tree.selection_set(tree.get_children()[i])
            self.root.update()
        with patch.object(Partidas,'local_inventory',slow):
            start=time.monotonic()
            self.root.after(50,lambda:ticks.append(time.monotonic()-start))
            select(1)
            select(0)
            select(1)
            select(0)
            while not ticks and time.monotonic()-start<3:self.root.update()
            self.assertLess(ticks[0],.25)
            self.assertTrue(self.button('Restaurar versión seleccionada').instate(['disabled']))
            self.assertTrue(self.button('Exportar respaldo').instate(['disabled']))
            wait_history(self.root)
            self.assertTrue(self.button('Restaurar versión seleccionada').instate(['disabled']))
            self.assertTrue(self.button('Exportar respaldo').instate(['disabled']))
            self.assertLessEqual(len(calls),2)
            self.assertEqual(calls[-1][0],str(self.home/'cache0'))
            self.assertTrue(all(t!=threading.get_ident() for _,t in calls))
        self.assertEqual(self.db.load_games(),self.prior)

    def test_inventory_changed_cache(self):
        import arcade
        import threading
        create=arcade.GameLibrary
        def capture(*args):
            self.library=create(*args)
            return self.library
        with patch.object(arcade,'GameLibrary',side_effect=capture):
            tree=self.window(2)
        wait_history(self.root)
        listing=next(w for w in descendants(self.root) if isinstance(w,tk.Listbox))
        g=self.library.games['Bosque']
        Partidas.backup(g.copy())
        read=Partidas.local_inventory
        seen=[]
        staged=threading.Event()
        release=threading.Event()
        def slow(profile):
            seen.append(profile['cloud'])
            result=read(profile)
            staged.set()
            release.wait(3)
            return result
        with patch.object(Partidas,'local_inventory',slow):
            try:
                tree.selection_set(tree.get_children()[1])
                self.root.update()
                self.assertTrue(staged.wait(2))
                other=self.home/'empty'
                other.mkdir()
                g['cloud']=str(other)
            finally:release.set()
            wait_history(self.root)
        self.assertEqual(seen,[str(self.home/'cache1'),str(other)])
        self.assertEqual(listing.size(),0)
        self.assertEqual(listing.curselection(),())
        self.assertEqual(self.db.load_games(),self.prior)

    def test_inventory_account_change_error_and_close(self):
        import threading
        tree=self.window(2)
        wait_history(self.root)
        listing=next(w for w in descendants(self.root) if isinstance(w,tk.Listbox))
        def select(i):
            tree.selection_set(tree.get_children()[i])
            self.root.update()
        started=threading.Event()
        release=threading.Event()
        finished=threading.Event()
        def blocked(g):
            started.set()
            release.wait(3)
            finished.set()
            return None,{}
        with patch.object(Partidas,'local_inventory',side_effect=[(None,{}),([], {})]) as read:
            select(1)
            self.db.remember_account('different')
            wait_history(self.root)
            self.assertEqual(read.call_count,2)
            self.assertTrue(any(isinstance(w,ttk.Label) and w['text']=='Todavía no hay copias locales.'
                                for w in descendants(self.root)))
        with patch.object(Partidas,'local_inventory',side_effect=OSError('private')):
            select(0)
            wait_history(self.root)
            self.assertEqual(listing.size(),0)
            self.assertTrue(any(isinstance(w,ttk.Label) and w['text'].startswith('Historial incompleto')
                                for w in descendants(self.root)))
        with patch.object(Partidas,'local_inventory',blocked):
            try:
                select(1)
                self.assertTrue(started.wait(1))
                self.root.tk.call(self.root.protocol('WM_DELETE_WINDOW'))
                self.closed_by_test=True
                self.assertFalse(finished.is_set())
                for key in self.root.tk.call('after','info'):
                    self.assertNotIn('poll_inventory',str(self.root.tk.call('after','info',key)))
            finally:
                release.set()
                self.assertTrue(finished.wait(2))

    def window(self,count,names=()):
        try:root=tk.Tk()
        except tk.TclError as exc:self.skipTest(str(exc))
        self.addCleanup(gc.collect)
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        for ctx in (patch.dict(os.environ,LOCALAPPDATA=tmp.name,HOME=tmp.name),
                    patch.object(Path,'home',return_value=home),patch.object(idiomas,'current','es'),
                    patch.object(idiomas,'settings',home/'lang'),patch.object(tk,'Tk',return_value=root),
                    patch.object(root,'mainloop'),patch('first_use.pending',return_value=(False,False)),
                    patch('nube.credentials_path',return_value=home/'absent'),
                    patch.object(Partidas,'monitor_supported',return_value=False)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.addCleanup(lambda:root.destroy() if not getattr(self,"closed_by_test",False) else None)
        games={}
        for i in range(count):
            save=home/f'save{i}'
            save.mkdir()
            (home/f'cache{i}').mkdir()
            (save/'level').write_text(str(i))
            name=('Aventura','Bosque')[i] if i<2 else f'Circuito {i:02d}'
            if i<len(names):name=names[i]
            games[name]=dict(save=str(save),cloud=str(home/f'cache{i}'),exe='',mode='manual')
        self.db=ProfileDB()
        self.addCleanup(self.db.close)
        self.db.save_games(games)
        self.prior=games
        Partidas.main()
        root.update()
        self.root=root
        self.home=home
        self.assertFalse(any(isinstance(w,ttk.Combobox) and w.get() in games for w in descendants(root)))
        return next(w for w in descendants(root) if isinstance(w,ttk.Treeview))

    def test_list(self):
        tree=self.window(31)
        self.assertTrue(tree.winfo_viewable())
        self.assertEqual(len(tree.get_children()),31)
        self.assertGreaterEqual(tree.winfo_height(),100)
        before=self.db.load_games()
        self.assertEqual(before,self.prior)
        def click(index):
            x,y,w,h=tree.bbox(tree.get_children()[index],'game')
            for event in ('<Button-1>','<ButtonRelease-1>'):
                tree.event_generate(event,x=x+8,y=y+h//2)
            self.root.update()
        click(1)
        self.assertEqual(tree.set(tree.selection()[0],'game'),'Bosque')
        self.assertEqual(before,self.db.load_games())
        with patch('tkinter.messagebox.askokcancel',return_value=True),patch('tkinter.messagebox.showerror',side_effect=AssertionError):
            self.button('Respaldar ahora').invoke()
            wait_backup(self.root)
        self.assertEqual(len(list((self.home/'cache1').glob('PG-*.zip'))),1)
        self.assertFalse(list((self.home/'cache0').glob('PG-*.zip')))
        self.assertTrue(self.db.load_games()['Bosque']['id'])
        entry=next(w for w in descendants(tree.master) if type(w) is ttk.Entry)
        entry.insert(0,'30')
        self.root.update()
        self.assertEqual(len(tree.get_children()),2)
        click(1)
        entry.delete(0,'end')
        self.root.update()
        self.assertEqual(tree.set(tree.selection()[0],'game'),'Circuito 30')
        self.assertTrue(tree.bbox(tree.selection()[0]))
        tree.focus_force()
        self.root.update()
        tree.event_generate('<Up>')
        self.root.update()
        self.assertEqual(tree.set(tree.selection()[0],'game'),'Circuito 29')
        self.assertTrue(any(isinstance(w,ttk.Label) and w['text']=='Circuito 29' for w in descendants(self.root)))

    def button(self,text):
        return next(w for w in descendants(self.root) if isinstance(w,ttk.Button) and w['text']==text)

    def test_empty(self):
        tree=self.window(0)
        self.assertFalse(tree.selection())
        self.assertTrue(self.button('Configurar juego').instate(['disabled']))
        self.assertTrue(self.button('Agregar juego').winfo_viewable())
        self.assertFalse(self.button('Agregar').winfo_viewable())

    def test_single(self):
        tree=self.window(1)
        self.assertTrue(tree.bbox(tree.selection()[0]))
        self.assertTrue(self.button('Agregar').winfo_viewable())
        self.assertFalse(self.button('Agregar juego').winfo_viewable())

    def test_account_and_language_refresh(self):
        import time
        from unittest.mock import MagicMock
        tree=self.window(31)
        tree.selection_set(tree.get_children()[1])
        self.root.update()
        entry=next(w for w in descendants(tree.master) if type(w) is ttk.Entry)
        entry.insert(0,'unmatched')
        self.root.update()
        self.assertEqual(tree.get_children(),tree.selection())
        self.assertTrue(any(isinstance(w,ttk.Label) and w.winfo_viewable() and 'Sin coincidencias' in w['text']
                            for w in descendants(tree.master)))
        before=self.db.load_games()
        with patch('nube.credentials_path',return_value=Path(__file__)),patch('nube.connect') as connect,patch('drive_folders.verify_root'):
            for owner,button in [('A','Conectar con Google'),('B','Cambiar de cuenta de Google')]:
                self.db.profile_name(owner,'Demo')
                self.db.save_root(owner,'folder','Test')
                connect.return_value=(MagicMock(),dict(permissionId=owner,emailAddress='demo@example.invalid'))
                self.button('Usuario actual').invoke()
                self.button(button).invoke()
                end=time.monotonic()+2
                while time.monotonic()<end and self.db.last_account()!=owner:
                    self.root.update()
                    time.sleep(.01)
                self.assertEqual(self.db.last_account(),owner)
                self.root.after(250,self.root.quit)
                self.root.tk.mainloop()
                self.assertEqual(tree.set(tree.selection()[0],'game'),'Bosque')
        self.assertEqual(before,self.db.load_games())
        combo=next(w for w in descendants(self.root) if isinstance(w,ttk.Combobox))
        for i,code in enumerate(idiomas.names):
            combo.current(i)
            combo.event_generate('<<ComboboxSelected>>')
            self.root.update()
            self.assertEqual(idiomas.current,code)
            self.assertEqual(tree.set(tree.selection()[0],'game'),'Bosque')
            self.assertEqual(tree.set(tree.selection()[0],'mode'),idiomas.tr('Local'))
            self.assertGreaterEqual(entry.winfo_width(),48)

    def test_long_titles(self):
        import arcade
        self.window(0)
        parent=tk.Toplevel(self.root)
        parent.geometry('240x270')
        names=['Los viajes de la galaxia '*3+suffix for suffix in ('Á','語')]
        games={name:dict(game_key=str(i)) for i,name in enumerate(names)}
        lib=arcade.GameLibrary(parent,games)
        self.root.update()
        rows=lib.tree.get_children()
        self.assertNotEqual(*(lib.tree.set(row,'game') for row in rows))
        lib.tree.selection_set(rows[1])
        self.root.update()
        self.assertEqual(lib.get(),names[1])
        lib.config(state='disabled')
        self.assertTrue(lib.entry.instate(['disabled']))
        lib.tree.selection_set(rows[0])
        self.root.update()
        self.assertEqual(lib.get(),names[1])
        lib.config(state='normal')
        games[names[1]]['pending_backup']=True
        lib.update()
        self.assertEqual(lib.tree.set(rows[1],'mode'),'Pendiente')
        games['Nuevo']=games.pop(names[1])
        lib.choose('Nuevo')
        self.root.update()
        self.assertEqual(games[lib.get()]['game_key'],'1')
        del games[names[0]]
        lib.update()
        self.root.update()
        self.assertEqual(lib.tree.get_children(),lib.tree.selection())

    def test_collisions(self):
        names=['Saga del bosque encantado edición extensa '+('Bosque '+color+' ')*3+
               'videojuego original edición definitiva' for color in ('Azul','Rojo','緑')]
        names+=['Saga del…finitiva','1 · Saga…tiva','星  港','星 港']
        tree=self.window(len(names),names)
        rows=tree.get_children()
        labels=[tree.set(row,'game') for row in rows]
        self.assertNotEqual(labels[0],labels[1])
        self.assertEqual(len(set(labels)),len(names))
        x,y,w,h=tree.bbox(rows[1],'game')
        for event in ('<Button-1>','<ButtonRelease-1>'):
            tree.event_generate(event,x=x+8,y=y+h//2)
        self.root.update()
        def heading():
            return next(w for w in descendants(self.root) if isinstance(w,ttk.Label) and w['text'] in names)
        self.assertEqual(heading()['text'],names[1])
        combo=next(w for w in descendants(self.root) if isinstance(w,ttk.Combobox))
        for i in range(len(idiomas.names)):
            combo.current(i)
            combo.event_generate('<<ComboboxSelected>>')
            self.root.update()
            self.assertEqual(labels,[tree.set(row,'game') for row in rows])
        entry=next(w for w in descendants(tree.master) if type(w) is ttk.Entry)
        entry.insert(0,'Rojo')
        self.root.update()
        self.assertEqual(tree.get_children(),(rows[1],))
        self.assertEqual(tree.set(rows[1],'game'),labels[1])
        entry.delete(0,'end')
        tree.focus_force()
        self.root.update()
        tree.event_generate('<Down>')
        self.root.update()
        self.assertEqual(heading()['text'],names[2])
        with patch('tkinter.messagebox.askokcancel',return_value=True):
            self.button(idiomas.tr('Respaldar ahora')).invoke()
            wait_backup(self.root)
        self.assertEqual([p.parent.name for p in self.home.glob('cache*/PG-*.zip')],['cache2'])
        self.assertEqual(labels,[tree.set(row,'game') for row in rows])

    def lose_active(self,count):
        import arcade
        create=arcade.GameLibrary
        def capture(*args):
            self.library=create(*args)
            return self.library
        with patch.object(arcade,'GameLibrary',side_effect=capture):
            tree=self.window(count)
        lib=self.library
        del lib.games[lib.get()]
        lib.update()
        self.root.update()
        self.assertEqual(lib.get(),'')
        self.assertFalse(tree.selection())
        self.assertTrue(self.button('Respaldar ahora').instate(['disabled']))
        return tree

    def test_removed_selection(self):
        tree=self.lose_active(3)
        lib=self.library
        lib.config(state='disabled')
        tree.selection_set(tree.get_children()[0])
        self.root.update()
        self.assertFalse(tree.selection())
        self.assertFalse(lib.get())
        lib.config(state='normal')
        tree.selection_set(tree.get_children()[0])
        self.root.update()
        self.assertEqual(lib.get(),'Bosque')
        self.assertFalse(self.button('Respaldar ahora').instate(['disabled']))
        lib.games.clear()
        lib.update()
        self.root.update()
        self.assertFalse(lib.get())
        self.assertFalse(tree.selection())

    def test_reserved_label(self):
        import arcade
        self.window(0)
        parent=tk.Toplevel(self.root)
        games={'Bosque '+'X'*55+c+'Z'*45: {} for c in 'ABC'}
        lib=arcade.GameLibrary(parent,games)
        natural=lib.tree.set(lib.tree.get_children()[0],'game')
        games[natural]={}
        lib.update()
        labels=[lib.tree.set(row,'game') for row in lib.tree.get_children()]
        self.assertEqual(len(set(labels)),4)
        self.assertEqual(labels[-1],natural)
        self.assertTrue(all(lib.font.measure(label)<=122 for label in labels))

    def add_after_loss(self,count):
        tree=self.lose_active(count)
        save=self.home/'nuevo'
        save.mkdir()
        (save/'slot').write_bytes(b'new')
        def edit():
            win=self.root.grab_current()
            try:
                next(w for w in descendants(win) if type(w) is ttk.Entry).insert(0,'Nuevo')
                self.button('+ Carpeta').invoke()
                self.button('Guardar configuración').invoke()
            finally:
                if win.winfo_exists():win.destroy()
        with patch('tkinter.filedialog.askdirectory',return_value=str(save)),patch('tkinter.messagebox.showerror') as error:
            self.root.after(120,edit)
            self.button('Agregar').invoke()
            self.root.update()
            error.assert_not_called()
            self.assertEqual(self.library.get(),'Nuevo')
            self.assertEqual(len(tree.get_children()),count)
            self.assertEqual(tree.set(tree.selection()[0],'game'),'Nuevo')
            backup=self.button('Respaldar ahora')
            self.assertTrue(backup.winfo_viewable())
            self.assertFalse(backup.instate(['disabled']))
            with patch('tkinter.messagebox.askokcancel',return_value=True):
                backup.invoke()
                wait_backup(self.root)
            error.assert_not_called()
        profile=self.db.load_games()['Nuevo']
        self.assertEqual(list(self.home.rglob('PG-*.zip')),[Path(profile['cloud'])/profile['id']])

    def test_replace_only_game(self):
        self.add_after_loss(1)

    def test_add_after_loss_with_other_games(self):
        self.add_after_loss(4)

    def test_history_navigation_never_replays_pending(self):
        tree=self.window(31)
        save=self.home/'save30'
        old=save.with_name('save30.previa-01234567')
        Partidas.write_restore_marker(save,old)
        save.rename(old)
        def disk():
            return {p.relative_to(self.home):p.read_bytes() if p.is_file() else None
                    for p in self.home.rglob('*')}
        before=disk()
        with (patch('intercambio.exchange') as exchange,patch('nube.connect') as connect,
              patch.object(ProfileDB,'save_games') as write,patch('Partidas.restore') as restore,
              patch('Partidas.backup') as backup):
            for pos in (30,0,30):
                row=tree.get_children()[pos]
                tree.see(row)
                self.root.update()
                x,y,w,h=tree.bbox(row,'game')
                for event in ('<Button-1>','<ButtonRelease-1>'):
                    tree.event_generate(event,x=x+5,y=y+h//2)
                self.root.update()
                self.assertEqual(tree.selection(),(row,))
                self.assertEqual(self.button('Respaldar ahora').instate(['disabled']),pos==30)
                self.assertEqual(self.button('Recuperar operación interrumpida').winfo_viewable(),pos==30)
                self.assertEqual(before,disk())
            for action in (exchange,connect,write,restore,backup):action.assert_not_called()
