"""Real temporary files and independent SQLite connections. No GUI or network."""
from copy import deepcopy
from dataclasses import replace
from recovery_protocol import local_backup as b
from pathlib import Path
import sqlite3
import time
import unittest

from perfil_db import ProfileDB
from recovery_protocol.session import Session
import test_partial_backup as fixtures


class ProfileWrites(unittest.TestCase):
    fixture = fixtures.PartialBackup.fixture
    setup_store = fixtures.PartialBackup.setup_store
    other = fixtures.PartialBackup.other
    run_backup = fixtures.PartialBackup.run_backup
    pending = fixtures.PartialBackup.pending
    crash_backup = fixtures.PartialBackup.crash_backup
    reserve = fixtures.PartialBackup.reserve
    partial = fixtures.PartialBackup.partial
    retain = fixtures.PartialBackup.retain

    def setup_pair(self):
        self.setup_store()
        self.other()
        self.peer = ProfileDB(self.db.path,self.home/'absent')
        self.session = Session(self.db)

    def test_backup_request_copies(self):
        self.setup_pair()
        rows=self.db.load_games()
        rows['A'].pop('pending_backup',None)
        self.db.save_games(rows)
        self.db.remember_account('no-root')
        s=Session(self.db)
        rows['B']['device']='peer'
        self.peer.save_games(rows)
        with self.peer._connect() as conn:
            revision=conn.execute('PRAGMA data_version').fetchone()
            req=s.backup_request('A')
            self.assertEqual(revision,conn.execute('PRAGMA data_version').fetchone())
        self.assertIs(req.observed,False)
        with self.assertRaises(AttributeError):req.name='B'
        games,owner=req.expected()
        games['A']['base'].clear()
        owner[3].clear()
        self.assertEqual(req.expected(),({'A':rows['A']},self.db.restore_context('A')[1]))
        self.assertEqual(s.model['A'],rows['A'])
        self.assertEqual(self.db.load_games(),rows)
        self.assertNotEqual(s.before['B'],rows['B'])
        for value in (True,False,1,None):
            rows['A']['pending_backup']=value
            self.peer.save_games(rows)
            fresh=Session(self.db)
            if type(value) is bool:self.assertIs(fresh.backup_request('A').observed,value)
            else:
                with self.assertRaises(ValueError):fresh.backup_request('A')

    def test_backup_request_race(self):
        from unittest.mock import patch
        from recovery_protocol import session
        read=session._read
        for change in ('waiting','pending','owner','stale'):
            self.setup_pair()
            s=self.session
            before=deepcopy(s.model)
            def race(*args):
                snapshot=read(*args)
                if change=='waiting':s.waiting.add('A')
                elif change=='pending':
                    rows=self.peer.load_games()
                    rows['A']['pending_backup']=True
                    self.peer.save_games(rows)
                return snapshot
            if change=='owner':self.peer.remember_account('different')
            if change=='stale':
                rows=self.peer.load_games()
                rows['A']['device']='changed'
                self.peer.save_games(rows)
            with patch.object(session,'_read',race),self.assertRaises(ValueError):
                s.backup_request('A')
            self.assertEqual(s.before,before)
            self.assertEqual(s.model,before)

    def test_adopt_backup_ticket_scope(self):
        self.setup_pair()
        s=self.session
        ticket=s.backup_ticket('A')
        wrong=(s.ticket('A'),s.backup_ticket('B'),Session(self.peer).backup_ticket('A'))
        with self.assertRaises(AttributeError):ticket.name='B'
        self.assertIsInstance(ticket.owner[1],tuple)
        before=deepcopy(s.model)
        result=b.backup(self.db,'A',expected=self.db.restore_context('A'),receipt=True,guard=lambda:True)
        for foreign in wrong:
            with self.assertRaises(ValueError):s.adopt_backup('A',result,ticket=foreign)
            self.assertEqual(s.before,before)
            self.assertEqual(s.model,before)
        s.adopt_backup('A',result,ticket=ticket)
        self.assertEqual(s.model['A']['id'],result.version)
        s.waiting.add('A')
        with self.assertRaises(ValueError):s.backup_ticket('A')

    def test_adopt_backup(self):
        self.setup_pair()
        games=self.db.load_games()
        games['A']['pending_backup']=True
        self.db.save_games(games)
        s=Session(self.db)
        ticket=s.backup_ticket('A')
        result=b.backup(self.db,'A',expected=self.db.restore_context('A'),
                        observed=True,receipt=True,guard=lambda:True)
        self.assertEqual(result.outcome,'created')
        rows=self.peer.load_games()
        rows['B']['device']='other'
        self.peer.save_games(rows)
        with self.peer._connect() as conn:
            revision=b.c.encode(conn.execute('PRAGMA data_version').fetchone())
            s.adopt_backup('A',result,ticket=ticket)
            self.assertEqual(revision,b.c.encode(conn.execute('PRAGMA data_version').fetchone()))
        self.assertEqual(s.model['B'],games['B'])
        self.assertEqual(s.before['A'],rows['A'])
        fresh=s.backup_ticket('A')
        done=b.complete_observation(self.db,'A',expected=self.db.restore_context('A'),
                                    receipt=True,guard=lambda:True)
        with self.assertRaises(ValueError):s.adopt_backup('A',done,ticket=ticket)
        ticket=fresh
        for bad in (replace(done,outcome='unchanged'),replace(done,row_json=done.row_json+' '),
                    replace(done,owner=()),replace(done,original_binding='bad')):
            with self.assertRaises(ValueError):s.adopt_backup('A',bad,ticket=ticket)
        s.waiting.add('A')
        with self.assertRaises(ValueError):s.adopt_backup('A',done,ticket=ticket)
        s.waiting.clear()
        s.model['A']['device']='unsaved'
        with self.assertRaises(ValueError):s.adopt_backup('A',done,ticket=ticket)
        self.assertIs(s.model['A']['pending_backup'],True)
        s.model['A']=deepcopy(s.before['A'])
        s.adopt_backup('A',done,ticket=ticket)
        rows['A']['pending_backup']=False
        self.assertEqual(s.model['A'],rows['A'])
        self.assertEqual(self.peer.load_games(),rows)

    def test_adopt_backup_late_changes(self):
        for account in (False,True):
            self.setup_pair()
            s=self.session
            ticket=s.backup_ticket('A')
            before=deepcopy(s.before)
            result=b.backup(self.db,'A',expected=self.db.restore_context('A'),receipt=True,guard=lambda:True)
            if account:self.peer.remember_account('different')
            else:
                rows=self.peer.load_games()
                rows['A']['pending_backup']=True
                self.peer.save_games(rows)
            with self.assertRaises(ValueError):s.adopt_backup('A',result,ticket=ticket)
            self.assertEqual(s.before,before)
            self.assertEqual(s.model,before)
            self.assertEqual(s.generation['A'],ticket.generation)
            with self.assertRaises(ValueError):s.backup_ticket('A')

    def test_local_and_stale_edits(self):
        self.setup_pair()
        other = Session(self.peer)
        before = self.session.before
        ticket = self.session.ticket('A')
        new_b = dict(before['B'],device='changed')
        other.commit('B',new_b,kind='edit')
        self.session.commit('A',dict(before['A'],device='A'),kind='edit')
        self.assertEqual(self.db.load_games()['B'],new_b)
        self.assertEqual(list(self.db.load_games()),['A','B'])
        with self.assertRaises(ValueError):self.session.check_ticket('A',ticket)
        with self.assertRaises(ValueError):self.session.commit('B',before['B'])
        self.assertEqual(self.peer.load_games()['B'],new_b)

    def test_a_deleted_never_recreated(self):
        self.setup_pair()
        self.peer.save_games({'B':self.session.before['B']})
        with self.assertRaises(ValueError):self.session.commit('A',self.g)
        self.assertEqual(list(self.db.load_games()),['B'])

    def test_observation_blocked_then_durable(self):
        self.setup_pair()
        games = self.peer.load_games()
        games['A']['observe'] = True
        self.peer.save_games(games)
        s = Session(self.db)
        s.waiting.add('A')
        with self.peer._connect() as conn:
            conn.execute('BEGIN EXCLUSIVE')
            start = time.monotonic()
            with self.assertRaises(sqlite3.OperationalError):s.commit('A',games['A'],kind='observe')
            self.assertLess(time.monotonic()-start,.4)
        self.assertEqual(self.db.load_games(),games)
        self.assertFalse(Session(self.peer).waiting)
        with self.assertRaises(ValueError):s.change_owner(None)
        with self.assertRaises(ValueError):s.guard('A')
        with self.assertRaises(ValueError):s.commit('A',dict(games['A'],save='gone'),kind='edit')
        s.commit('B',dict(games['B'],device='independent'))
        s.commit('A',games['A'],kind='observe')
        self.assertFalse(s.waiting)
        for kind in ('edit','update'):
            with self.assertRaises(ValueError):s.commit('A',games['A'],kind=kind)
        self.assertTrue(Session(self.peer).before['A']['pending_backup'])

    def test_block_stale_owner_and_route(self):
        for change in ('account','path','replace'):
            self.setup_pair()
            games = self.db.load_games()
            if change=='account':self.peer.remember_account('different')
            elif change=='path':
                self.peer.save_games(dict(games,A=dict(games['A'],save=str(self.home/'new'))))
            else:
                save=Path(self.g['save'])
                save.rename(self.home/'displaced')
                save.mkdir()
            expected = self.peer.load_games()
            with self.assertRaises(ValueError):self.session.commit('A',dict(self.g,device='x'))
            self.assertEqual(self.db.load_games(),expected)

    def test_reservation_scope_and_add(self):
        for phase in ('reserve','prepare'):
            self.setup_pair()
            self.crash_backup(phase)
            raw = self.pending()
            s = self.session
            with self.assertRaises(ValueError):s.guard('A')
            with self.assertRaises(ValueError):s.commit('A',dict(self.g,device='x'))
            with self.assertRaises(ValueError):s.change_owner(None)
            with self.assertRaises(ValueError):s.commit('new',self.g,kind='add')
            s.commit('B',dict(s.before['B'],device='B'))
            self.assertEqual(self.pending(),raw)
            self.assertEqual(self.db.load_games()['B']['device'],'B')

    def test_legacy_marker_and_retained(self):
        self.setup_pair()
        self.marker.write_bytes(b'incomplete')
        with self.assertRaises(ValueError):self.session.commit('A',dict(self.g,device='x'))
        self.session.commit('B',dict(self.session.before['B'],device='independent'))
        self.retain(self.partial())
        s = Session(self.db)
        with self.assertRaises(ValueError):s.guard('A')
        with self.assertRaises(ValueError):s.change_owner('B')
        self.assertEqual(self.tmp.read_bytes(),b'PK\x03partial')

    def test_receipt_and_session_change_invalidate_callbacks(self):
        self.setup_pair()
        s = self.session
        ticket = s.ticket('A')
        s.change_owner('next')
        s.change_owner('owner')
        with self.assertRaises(ValueError):s.check_ticket('A',ticket)
        saved = deepcopy(s.before)
        self.peer.save_games(dict(saved,A=dict(saved['A'],device='different')))
        with self.assertRaises(PermissionError):s.accepted('A',saved['A'],saved['A'])
        with self.assertRaises(ValueError):s.guard('A')
        self.assertEqual(self.peer.load_games()['A']['device'],'different')

    def test_trigger_rolls_back_both_rows(self):
        self.setup_pair()
        with self.peer._connect() as conn:
            conn.execute("CREATE TRIGGER changed AFTER UPDATE ON games BEGIN DELETE FROM games WHERE name='B'; END")
        with self.assertRaises(ValueError):self.session.commit('A',dict(self.g,device='changed'))
        self.assertEqual(self.db.load_games(),self.session.before)

    def test_only_verified_backup_can_set_head(self):
        self.setup_pair()
        s = self.session
        for kind in ('edit','update','backup'):
            for changes in (dict(id='PG-nonexistent.zip',base={}),dict(base={})):
                with self.subTest(kind=kind,changes=changes), self.assertRaises(ValueError):
                    s.commit('A',dict(self.g,**changes),kind=kind)
        self.assertEqual(self.db.load_games(),s.before)

    def test_old_zip_cannot_clear_observation(self):
        self.setup_pair()
        s = self.session
        observed = dict(self.g,observe=True)
        s.commit('A',observed,kind='edit')
        s.commit('A',observed,kind='observe')
        before = self.db.load_games()
        with self.assertRaises(ValueError):s.commit('A',observed,kind='backup')
        self.assertTrue(before['A']['pending_backup'])
        self.assertEqual(self.peer.load_games(),before)
        self.files[0].write_text('latest')
        s.commit('A',observed,kind='backup')
        self.assertEqual(self.peer.load_games()['A'],observed)

    def test_verified_child_and_wrong_parent(self):
        import Partidas
        self.setup_pair()
        s = self.session
        other = dict(self.g,id=self.version)
        Partidas.backup(other)
        with self.assertRaises(ValueError):s.commit('A',other,kind='backup')
        self.assertEqual(self.db.load_games(),s.before)
        self.setup_pair()
        child = deepcopy(self.g)
        Partidas.backup(child)
        self.session.commit('A',child,kind='backup')
        self.assertEqual(self.peer.load_games()['A'],child)

    def test_add_starts_without_history(self):
        self.setup_pair()
        save,cache = self.home/'C',self.home/'cacheC'
        save.mkdir()
        cache.mkdir()
        clean = dict(save=str(save),cloud=str(cache),mode='manual',game_key='c'*64)
        s = self.session
        for fields in (dict(id='PG-20260101-120000-0123456789.zip'),dict(base={'slot':'f'*64})):
            with self.assertRaises(ValueError):s.commit('C',dict(clean,**fields),kind='add')
            self.assertEqual(self.peer.load_games(),s.before)
        new = dict(clean,id=None,base={})
        s.commit('C',new,kind='add')
        self.assertEqual(self.peer.load_games()['C'],new)

    def test_new_source_at_writer_preserves_pending(self):
        import Partidas
        self.setup_pair()
        s = self.session
        candidate = dict(self.g,observe=True)
        s.commit('A',candidate,kind='edit')
        s.commit('A',candidate,kind='observe')
        before = self.peer.load_games()
        self.assertTrue(before['A']['pending_backup'])
        Partidas.backup(candidate)
        original = s._writer
        def late(*args):
            (self.files[0].parent/'new-slot').write_text('new progress')
            return original(*args)
        s._writer = late
        with self.assertRaises(ValueError):s.commit('A',candidate,kind='backup')
        self.assertEqual(self.peer.load_games(),before)
        self.assertEqual(s.before,before)

    def test_add_checks_current_device_names_inside_cas(self):
        self.setup_pair()
        def profile(key):
            save,cache = self.home/key,self.home/('cache-'+key)
            save.mkdir()
            cache.mkdir()
            return dict(save=str(save),cloud=str(cache),mode='manual',game_key=key*64)
        peer = Session(self.peer)
        peer.commit('lowercase',profile('c'),kind='add')
        peer.commit('Straße',profile('d'),kind='add')
        candidate = profile('e')
        before = self.peer.load_games()
        for title in ('LOWERCASE','  STRASSE  ','straße '):
            with self.subTest(title=title), self.assertRaises(ValueError):
                self.session.commit(title,candidate,kind='add')
            self.assertEqual(self.peer.load_games(),before)
            self.assertNotIn(title,self.session.before)
        # Simulate pre-existing duplicates outside the new name.
        before['LowerCase'] = profile('f')
        self.peer.save_games(before)
        self.session.commit('Independent',candidate,kind='add')
        self.assertEqual(self.peer.load_games(),dict(before,Independent=candidate))
