"""Disposable profiles and real PG archives. No writes by the diagnostic."""
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

import test_recovery_protocol as fixtures
from recovery_protocol import abandon, classifier as c, lineage, pending, retirement, staging


class Lineage(unittest.TestCase):
    fixture = fixtures.Classifier.fixture

    def setup_history(self,case='normal'):
        self.fixture(case=='multi')
        retirement.install_schema(self.db)
        if case=='manual':
            self.g['category']='documents'
        if case=='null':
            self.items[0][0].rename(self.home/'elsewhere')
        if case=='bad-base':
            self.g['base']={'slot':'0'*64}
        if case=='no-base':
            self.g.pop('id')
            self.g.pop('base')
        games = self.db.load_games()
        self.db.save_games(dict(games,A=self.g))
        self.cache = Path(self.g['cloud'])
        self.source = self.cache/self.version
        view = staging.review(self.db,'A',self.version)
        self.op = view.operation
        with patch.object(staging,'_copy',side_effect=OSError),self.assertRaises(staging.InspectPending):
            staging.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        abandon.cancel(self.db,abandon.review(self.db,'A'),guard=lambda:True,confirm=lambda _:True)

    def disk(self):
        return {p:(p.stat().st_ino,p.stat().st_mtime_ns,p.read_bytes() if p.is_file() else None)
                for p in self.home.rglob('*')}

    def check(self,status,local=None):
        before = self.disk()
        result = lineage.review(self.db,'A',self.op)
        self.assertEqual(before,self.disk())
        self.assertEqual(result.status,status)
        if local:self.assertEqual(result.local,local)
        self.assertTrue(pending.inspect(self.db).automation_blocked('A'))
        return result

    def test_progress(self):
        for case in ('normal','manual','multi'):
            self.setup_history(case)
            first = self.check('aligned','pending')
            self.assertFalse(first.changed_since_close)
            for p in self.files:p.write_text('latest')
            same = self.check('aligned','unchanged')
            self.assertTrue(same.changed_since_close)
            self.assertNotEqual(first.fingerprint,same.fingerprint)
            self.files[0].write_text('newer')
            last = self.check('aligned','pending')
            self.assertTrue(last.changed_since_close)
            self.assertEqual(last.parent,self.g['id'])
            self.assertEqual(last.versions,2)

    def test_actual_parent_rules(self):
        for case in ('normal','manual'):
            self.setup_history(case)
            g = dict(self.g)
            self.files[0].write_text('third')
            c.app.backup(g)
            self.files[0].write_text('new progress')
            report = self.check('would-branch' if case=='normal' else 'parent-mismatch')
            self.assertEqual(report.heads,(g['id'],))
            with patch.object(c.app,'write_snapshot') as writer:
                c.app.backup(self.g)
                self.assertEqual(writer.call_args.args[4],report.parent)
            self.files[0].write_text('branch')
            c.app.backup(dict(self.g,category='game'))
            conflict = self.check('conflict')
            self.assertEqual(len(conflict.heads),2)
            if case=='manual':
                self.assertIsNone(conflict.parent)
                with self.assertRaises(ValueError):c.app.backup(self.g)

    def test_absence_and_invalid_base(self):
        self.setup_history('null')
        self.check('no-local-data','absent')
        self.setup_history('no-base')
        self.check('reference-required','unknown-base')
        self.setup_history('bad-base')
        self.check('base-mismatch','unknown-base')

    def test_gaps_corruption_and_replacement(self):
        for case in ('missing','replace','corrupt','cycle','gap','layout'):
            self.setup_history()
            if case=='missing':
                self.source.rename(self.home/'lost')
                self.check('history-missing')
            elif case=='replace':
                tmp = self.home/'replacement'
                tmp.write_bytes(self.source.read_bytes())
                tmp.replace(self.source)
                self.check('source-changed')
            elif case=='corrupt':
                (self.cache/self.g['id']).write_bytes(b'bad')
                self.check('history-unverified')
            else:
                import json
                path = self.cache/self.g['id']
                with zipfile.ZipFile(path) as src:
                    data = json.loads(src.read('index.json'))
                    slot = src.read('data/slot')
                if case=='layout':data['layout']=['different']
                else:data['parent']=path.name if case=='cycle' else 'PG-20260101-010101-aaaaaaaaaa.zip'
                with zipfile.ZipFile(path,'w') as out:
                    out.writestr('index.json',json.dumps(data))
                    out.writestr('data/slot',slot)
                self.check('history-missing' if case=='gap' else 'history-unverified')

    def test_wrong_context_before_content(self):
        for case in ('owner','path','overlap','receipt','identity'):
            self.setup_history()
            games = self.db.load_games()
            if case=='owner':
                self.db.remember_account('other')
            elif case=='receipt':
                with self.db._connect() as conn:
                    conn.execute("UPDATE retirement_v2 SET seal='bad'")
            else:
                if case=='path':games['A']['save']=str(self.home/'new')
                if case=='overlap':games['B']['save']=str(self.cache)
                if case=='identity':games['A']['game_key']='f'*64
                self.db.save_games(games)
            with patch.object(c,'state') as read:
                self.check('context-unverified')
                read.assert_not_called()

    def test_independent_and_races(self):
        self.setup_history()
        other = self.home/'other'
        other.mkdir()
        (other/'slot').write_text('private')
        real = c.app.hash_file
        def audit(path):
            self.assertNotIn(other,path.parents)
            return real(path)
        with patch.object(c.app,'hash_file',side_effect=audit):
            self.check('aligned')
        self.assertFalse(pending.inspect(self.db).blocked('B'))
        original = c.app.local_files
        for case in ('content','history','db'):
            self.setup_history()
            def change(game):
                files = original(game)
                if case=='content':self.files[0].write_text('changed')
                if case=='history':self.source.rename(self.home/'lost')
                if case=='db':self.db.remember_account('other')
                return files
            with patch.object(c.app,'local_files',side_effect=change):
                self.assertEqual(lineage.review(self.db,'A',self.op).status,'context-unverified')

    def test_payload_hash(self):
        import json
        self.setup_history()
        path = self.cache/self.g['id']
        with zipfile.ZipFile(path) as src:
            data = json.loads(src.read('index.json'))
        with zipfile.ZipFile(path,'w') as out:
            out.writestr('index.json',json.dumps(data))
            out.writestr('data/slot',b'wrong')
        result = self.check('history-unverified')
        self.assertEqual(result.next_step,'review-reference-or-independent-root')
        self.assertIsNone(result.parent)

    def test_null_slot_and_remaining_progress(self):
        self.fixture(True)
        retirement.install_schema(self.db)
        self.items[0][0].rename(self.home/'absent-file')
        view = staging.review(self.db,'A',self.version)
        self.op = view.operation
        with patch.object(staging,'_copy',side_effect=OSError),self.assertRaises(staging.InspectPending):
            staging.stage(self.db,view,guard=lambda:True,confirm=lambda _:True)
        abandon.cancel(self.db,abandon.review(self.db,'A'),guard=lambda:True,confirm=lambda _:True)
        self.check('partial-local-data','partial')
        self.files[0].write_text('changed')
        self.assertTrue(self.check('partial-local-data').changed_since_close)
