"""Synthetic PG files, disposable SQLite stores and actual process exits."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

import test_recovery_lineage as fixtures
from recovery_protocol import decision as d, pending


class Decisions(unittest.TestCase):
    fixture = fixtures.Lineage.fixture
    setup_history = fixtures.Lineage.setup_history

    def view(self):
        return d.propose(self.db,'A',self.op)

    def save(self,v,confirm=lambda _:True,guard=lambda:True):
        d.record(self.db,v,guard=guard,confirm=confirm)

    def matches(self):
        return d.matches(self.db,'A',self.op)

    def test_ack_only(self):
        for case in ('normal','manual','multi'):
            self.setup_history(case)
            self.files[0].write_text('advanced')
            v = self.view()
            self.assertTrue(v.report.changed_since_close)
            self.assertEqual(v.report.local,'pending')
            before = {p:p.read_bytes() for p in self.home.rglob('*')
                      if p.is_file() and p!=self.db.path}
            games = self.db.load_games()
            self.save(v)
            self.assertTrue(self.matches())
            self.assertEqual(games,self.db.load_games())
            self.assertTrue(pending.inspect(self.db).automation_blocked('A'))
            self.assertEqual(before,{p:p.read_bytes() for p in before})
            with self.assertRaises(ValueError):self.save(v)
            self.files[0].write_text('again')
            self.assertFalse(self.matches())

    def test_consent_and_ineligible(self):
        for case in ('bad-base','no-base','null'):
            self.setup_history(case)
            with self.assertRaises(ValueError):self.view()
        self.setup_history()
        v = self.view()
        for answer in (None,lambda _:1,lambda _:False):
            with self.assertRaises(ValueError):self.save(v,answer)
        with self.assertRaises(ValueError):self.save(v,guard=lambda:1)
        self.assertFalse(self.matches())

    def test_disjoint_and_tamper(self):
        self.setup_history()
        self.files[0].write_text('latest')
        v = self.view()
        self.assertEqual(v.report.local,'unchanged')
        def edit(_):
            games = self.db.load_games()
            games['B']['save'] = str(self.home/'different')
            self.db.save_games(games)
            return True
        self.save(v,edit)
        self.assertTrue(self.matches())
        self.assertEqual(self.db.load_games()['B']['save'],str(self.home/'different'))
        with self.db._connect() as conn:
            conn.execute('UPDATE meta SET value=substr(value,1,30) WHERE key=?',(d._entry(v)[0],))
        self.assertFalse(self.matches())
        with self.assertRaises(ValueError):self.save(v)

    def test_changed_during_review(self):
        for case in ('active','history','account','overlap'):
            self.setup_history()
            v = self.view()
            def race(_):
                if case=='active':self.files[0].write_text('later')
                elif case=='history':
                    other = self.home/'other'
                    other.write_bytes(self.source.read_bytes())
                    other.replace(self.source)
                elif case=='account':self.db.remember_account('other')
                else:
                    games = self.db.load_games()
                    games['B']['save'] = self.g['save']
                    self.db.save_games(games)
                return True
            with self.assertRaises(ValueError):self.save(v,race)
            with self.db._connect() as conn:
                self.assertIsNone(d._read(conn,d._entry(v)[0]))

    def test_lock_and_trigger(self):
        self.setup_history()
        v = self.view()
        with self.db._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            with self.assertRaises(sqlite3.OperationalError):self.save(v)
            conn.rollback()
            conn.execute("CREATE TRIGGER fail AFTER INSERT ON meta BEGIN "
                         "UPDATE settings SET last_account='changed'; END")
        with self.assertRaises(ValueError):self.save(v)
        self.assertEqual(self.view(),v)
        self.assertFalse(self.matches())

    def test_process_exit(self):
        self.setup_history()
        script = """
from contextlib import contextmanager
from pathlib import Path
from perfil_db import ProfileDB
from recovery_protocol import decision as d
import sys,os
db = ProfileDB.__new__(ProfileDB)
db.path,db.device = Path(sys.argv[1]),sys.argv[2]
original = d.r._write
@contextmanager
def crash(db):
    with original(db) as conn:
        yield conn
        if sys.argv[4]=='before':os._exit(79)
    os._exit(79)
d.r._write = crash
d.record(db,d.propose(db,'A',sys.argv[3]),guard=lambda:True,confirm=lambda _:True)
"""
        for phase in ('before','after'):
            result = subprocess.run([sys.executable,'-B','-c',script,self.db.path,
                                     self.db.device,self.op,phase],timeout=15)
            self.assertEqual(result.returncode,79)
            self.assertEqual(self.matches(),phase=='after')
            self.assertTrue(pending.inspect(self.db).automation_blocked('A'))

    def test_final_guard(self):
        for case in ('account','active'):
            self.setup_history()
            v = self.view()
            calls = iter(range(3))
            def guard():
                if next(calls)==2:
                    if case=='account':self.db.remember_account('different')
                    else:self.files[0].write_text('changed')
                return True
            with self.assertRaises(ValueError):self.save(v,guard=guard)
            with self.db._connect() as conn:
                self.assertIsNone(d._read(conn,d._entry(v)[0]))
