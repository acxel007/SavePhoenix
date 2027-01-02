"""Offline eligibility only. No association, Drive media or active file reads."""
from pathlib import Path
import unittest

import test_drive_catalog
from recovery_protocol import drive_catalog, drive_eligibility, operations


class Eligibility(unittest.TestCase):
    def setUp(self):
        test_drive_catalog.Discovery.setUp(self)
        self.name='Luna Deluxe'
        self.game=self.games[self.name]
        self.game.update(game_id=self.game['game_key'],game_name=self.name)
        self.db.save_games(self.games)
        self.view=operations.inspect(self.db,self.name)
        self.catalog=drive_catalog.discover(self.db,self.link,guard=lambda:True)
        self.entry,=self.catalog.libraries
        self.choice=self.entry.versions[0]
        self.cache=Path(self.game['cloud'])

    def plan(self,guard=lambda:True):
        return drive_eligibility.plan(self.db,self.view,self.link,self.catalog,self.entry,self.choice,guard=guard)

    def test_read_only_and_peer(self):
        def disk():
            return {p:p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        before=disk()
        result=self.plan()
        self.assertEqual(result.local_key,'f'*64)
        self.assertEqual(result.library.game_key,'a'*64)
        self.assertEqual(result.destinations,((self.game['save'],'folder'),))
        self.assertEqual(result.version,self.choice)
        self.assertEqual(before,disk())
        self.games['B']['device']='peer'
        self.db.save_games(self.games)
        self.assertEqual(result.recheck(self.db,self.link,guard=lambda:True),result)
        self.assertEqual(self.db.load_games(),self.games)

    def test_existing_state(self):
        for field,value in [('id','x'),('base',{}),('head','x'),('trial','v'),('pending_backup',True),
                            ('pending_backup',0),('pending_upload',True),('account','owner'),('local_branch',True)]:
            with self.subTest(field=field):
                self.game[field]=value
                self.db.save_games(self.games)
                self.view=operations.inspect(self.db,self.name)
                with self.assertRaises(ValueError):self.plan()
                del self.game[field]

    def test_duplicate(self):
        for field in ('game_key','game_id','key'):
            with self.subTest(field=field):
                self.games['B'][field]=self.entry.game_key
                self.db.save_games(self.games)
                with self.assertRaises(ValueError):self.plan()
                self.games['B'].pop(field)

    def test_cache_and_pin(self):
        result=self.plan()
        (self.cache/'unknown').write_bytes(b'prior')
        with self.assertRaises(ValueError):self.plan()
        self.cache.rename(self.cache.with_name('old'))
        self.cache.mkdir()
        with self.assertRaises(ValueError):result.recheck(self.db,self.link,guard=lambda:True)

    def test_guard_selection_and_drift(self):
        with self.assertRaises(ValueError):self.plan(lambda:1)
        result=self.plan()
        with self.assertRaises(ValueError):
            result._replace(version=self.choice._replace(tag='changed')).recheck(self.db,self.link,guard=lambda:True)
        self.service.payloads[self.choice.tag]+=b'changed'
        with self.assertRaises(ValueError):result.recheck(self.db,self.link,guard=lambda:True)

    def test_during_scan(self):
        def late(*args):
            self.hook=lambda *a:None
            self.game['device']='peer'
            self.db.save_games(self.games)
        self.hook=late
        with self.assertRaises(ValueError):self.plan()

    def test_owner(self):
        result=self.plan()
        self.db.remember_account('other')
        with self.assertRaises(ValueError):result.recheck(self.db,self.link,guard=lambda:True)

    def test_editor_fields(self):
        row=dict(path=self.game['save'],kind='folder')
        self.game.update(locations=[row],observe=False,on_exit=False,auto=False,
                         pending_backup=False,device='PC',exe='')
        self.db.save_games(self.games)
        self.view=operations.inspect(self.db,self.name)
        self.assertEqual(self.plan().destinations,((row['path'],'folder'),))
        for field,value in [('observe','yes'),('observe',1),('auto','no'),('auto',0),
                            ('on_exit',1),('device',[]),('device',123),('exe',False),
                            ('pending_backup',0),('locations',[dict(row,label=False)]),
                            ('locations',[dict(row,extra='x')]),('locations',[dict(row,kind='dest')])]:
            with self.subTest(field=field,value=value):
                self.db.save_games({**self.games,self.name:dict(self.game,**{field:value})})
                self.view=operations.inspect(self.db,self.name)
                with self.assertRaises(ValueError):self.plan()
                self.assertEqual(self.db.load_games()['B'],self.games['B'])
