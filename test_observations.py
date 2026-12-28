"""Synthetic close observations. No Tk or network required."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from perfil_db import Observation, Phase, ProfileDB


class Observations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'settings.db'
        self.db = self.reopen()
        self.db.remember_account('one')
        self.a = dict(game_key='first', save='old', locations=[{'path':'old'}], observe=True)
        self.db.save_games({'A':self.a, 'B':{'save':'other'}})
        self.task = Observation.capture(self.db.device,'A',self.a,'one')

    def reopen(self):
        return ProfileDB(self.path, self.path.with_suffix('.absent'))

    def test_frozen_identity(self):
        task = self.task
        self.assertEqual(task.phase,Phase.WAITING)
        self.assertEqual(task.transition(True).phase,Phase.READY)
        held = task.transition(False)
        self.assertEqual(held.transition(True),held)
        self.assertEqual(held.transition(False,confirmed=True),held)
        self.assertEqual(held.transition(True,confirmed=True).phase,Phase.READY)
        for field in ('game_key','save','exe','account','drive_root','id'):
            self.assertFalse(task.matches(self.db.device,'A',{**self.a,field:'different'},'one'))
        self.assertFalse(task.matches(self.db.device,'A',self.a,'two'))
        self.assertFalse(task.matches('another','A',self.a,'one'))
        self.a['locations'][0]['path']='moved'
        self.assertFalse(task.matches(self.db.device,'A',self.a,'one'))

    def test_lock_restart_owner_and_double_commit(self):
        lock = sqlite3.connect(self.path)
        try:
            lock.execute('BEGIN EXCLUSIVE')
            with self.assertRaises(sqlite3.OperationalError):
                self.db.mark_observed('A',self.task,self.a,'one')
        finally:
            lock.close()
        self.db.remember_account('two')
        held=self.db.mark_observed('A',self.task,self.a,'two')
        db=self.reopen()
        self.assertEqual(db.observations(),{'A':held})
        self.assertEqual(held.phase,Phase.REVIEW)
        self.assertEqual(db.mark_observed('A',held,self.a,'two',confirmed=True),held)
        self.assertEqual(db.load_games()['A'],self.a)
        db.remember_account('one')
        db.mark_observed('A',held,self.a,'one',confirmed=True)
        db=self.reopen()
        self.assertEqual(db.observations()['A'].phase,Phase.READY)
        previous,owner=db.backup_context('A')
        self.assertTrue(previous['pending_backup'])
        expected=('A',previous,owner,'cache',None)
        db.remember_account('two')
        with self.assertRaises(PermissionError):
            db.save_games({'A':self.a},backup_expected=expected)
        db.remember_account('one')
        db.save_games({'A':self.a},backup_expected=expected)
        with self.assertRaises(PermissionError):
            db.save_games({'A':self.a},backup_expected=expected)
        self.assertFalse(self.reopen().observations())
        self.assertEqual(db.load_games(),{'A':self.a,'B':{'save':'other'}})

    def test_same_name_replacement_held_and_explicit_discard(self):
        replacement=dict(self.a,save='different',game_key='second')
        self.reopen().save_games({'A':replacement,'B':{'save':'other'}})
        held=self.db.mark_observed('A',self.task,self.a,'one')
        self.assertEqual(held.phase,Phase.REVIEW)
        db=self.reopen()
        db.save_games({'A':self.a,'B':{'save':'other','synced_id':'v2'}})
        self.assertEqual(db.load_games()['A'],replacement)
        with self.assertRaises(PermissionError):
            db.discard_observation('A',held,self.a)
        db.remember_account('two')
        with self.assertRaises(PermissionError):
            db.discard_observation('A',held,replacement)
        db.remember_account('one')
        db.discard_observation('A',held,replacement)
        self.assertFalse(db.observations())
        self.assertEqual(db.load_games(),{'A':replacement,'B':{'save':'other','synced_id':'v2'}})
