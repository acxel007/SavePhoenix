"""Only fixtures perform transitions. The evaluator must leave every byte alone."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_recovery_registry as fixtures
import test_recovery_closure as closed
from recovery_protocol import prepared as p, registry as r, classifier as c


class Prepared(unittest.TestCase):
    fixture = fixtures.Registry.fixture
    setup_operation = fixtures.Registry.setup_operation
    disk = fixtures.Registry.disk
    publish = fixtures.Registry.publish

    def start(self, multi=False, missing=False):
        self.setup_operation(multi)
        if missing:
            self.items[0][0].rename(self.home/'outside')
            raw = r.proposal(self.db, 'A', self.op, self.version)
            self.notice.write_bytes(c.notice(self.op, json.loads(raw)))
            self.args = (*self.args[:3], raw, c.physical_path(self.notice))
        r.prepare(self.db, *self.args)

    def check(self, *states):
        before = self.disk(), self.db.path.read_bytes()
        if states:
            result = p.plan(self.db, 'A')
            self.assertEqual(result.operation, self.op)
            self.assertEqual(result.version, self.version)
            self.assertEqual(result.notice, 'temporary' if self.notice.exists() else 'final')
            self.assertEqual(tuple(row[-1] for row in result.slots), states)
        else:
            with self.assertRaises(p.ReviewRequired):
                p.plan(self.db, 'A')
        self.assertEqual(before, (self.disk(), self.db.path.read_bytes()))

    def test_all_cut_points(self):
        for multi in (False, True):
            for missing in (False, True):
                self.start(multi, missing)
                states = ['origin'] * len(self.items)
                if missing:
                    states[0] = 'prior-null'
                self.check(*states)
                self.notice.rename(self.marker)
                self.check(*states)
                for i,(active,_) in enumerate(self.items):
                    if active.exists():
                        active.rename(self.old[i])
                        states[i] = 'displaced'
                        self.check(*states)
                    self.staged[i].rename(active)
                    states[i] = 'installed'
                    self.check(*states)
                r.commit(self.db, *self.args)
                self.check()

    def test_invalid_order(self):
        for case in ('temporary', 'gap', 'double', 'reverse'):
            self.start(True)
            if case != 'temporary':
                self.notice.rename(self.marker)
            self.items[1][0].rename(self.old[1])
            if case in ('temporary', 'double'):
                self.items[0][0].rename(self.old[0])
            if case == 'reverse':
                self.staged[1].rename(self.items[1][0])
            self.check()

    def test_invalid_evidence(self):
        for case in ('advance','after','old','notice','both','missing','stage','alias',
                     'owner','seal','source','pin','binding','stage-content'):
            with self.subTest(case=case):
                self.start()
                if case in ('after','old'):
                    self.publish()
                    (self.files[0] if case=='after' else self.old[0]/'slot').write_text('later')
                elif case=='advance':
                    self.files[0].write_text('played')
                elif case=='notice':
                    self.notice.write_bytes(b'changed')
                elif case=='both':
                    self.marker.write_bytes(self.notice.read_bytes())
                elif case=='missing':
                    self.notice.rename(self.home/'missing')
                elif case=='stage':
                    self.staged[0].rename(self.home/'missing')
                elif case=='stage-content':
                    (self.staged[0]/'slot').write_text('bad')
                elif case=='alias':
                    c.journal(self.items).write_text('old')
                elif case=='owner':
                    self.db.remember_account('other')
                elif case=='seal':
                    with self.db._connect() as conn:
                        conn.execute("UPDATE recovery_v2 SET seal='bad'")
                elif case=='source':
                    (Path(self.g['cloud'])/self.version).write_bytes(b'bad')
                elif case=='binding':
                    games,_ = self.db.restore_context('A')
                    games['A']['game_key'] = 'b'*64
                    self.db.save_games(games)
                elif case=='pin':
                    self.notice.rename(self.home/'original')
                    self.notice.write_bytes((self.home/'original').read_bytes())
                self.check()

    def test_foreign_ownership_before_content(self):
        self.start()
        games,_ = self.db.restore_context('A')
        games['B']['locations'] = [dict(path=games['B']['save'], kind='folder')]
        for path in (self.notice, self.staged[0], self.staged[0]/'slot', self.old[0]):
            games['B']['save'] = str(path)
            self.db.save_games(games)
            with patch.object(c,'state') as state, patch.object(c,'check_notice') as notice:
                self.check()
                state.assert_not_called()
                notice.assert_not_called()
        games['B']['save'] = str(self.home/'elsewhere')
        self.db.save_games(games)
        self.check('origin')

    def test_change_during_inspection(self):
        source = c.source
        for account in (False, True):
            self.start()
            def inject(*args):
                answer = source(*args)
                if account:
                    self.db.remember_account('different')
                else:
                    self.files[0].write_text('external')
                return answer
            with patch.object(c,'source',inject), self.assertRaises(p.ReviewRequired):
                p.plan(self.db,'A')

    def test_retired_stage_and_receipt(self):
        t = closed.Closure()
        self.addCleanup(t.doCleanups)
        t.setup_archive(False)
        t.finish()
        t.next_operation('prepare')()
        self.assertEqual(p.plan(t.db,'A').notice,'temporary')
        temp, _ = r.staging(t.items,t.op)
        temp.write_bytes(b'old')
        with self.assertRaises(p.ReviewRequired):
            p.plan(t.db,'A')
        temp.rename(t.home/'elsewhere')
        with t.db._connect() as conn:
            conn.execute("UPDATE retirement_v2 SET seal='bad'")
        with self.assertRaises(p.ReviewRequired):
            p.plan(t.db,'A')
