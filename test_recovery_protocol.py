"""Only the fixture simulates writes. No production restore is invoked."""
from pathlib import Path
import tempfile
import unittest

import Partidas as app
from perfil_db import ProfileDB
from recovery_protocol import classifier as c


class Classifier(unittest.TestCase):
    def fixture(self, multi=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = h = Path(temp.name)
        self.db = db = ProfileDB(h/'profiles.db', h/'absent')
        db.remember_account('owner')
        folder = h/'save'
        folder.mkdir()
        cache = h/'cache'
        cache.mkdir()
        self.files = [folder/'slot']
        g = dict(save=str(folder), cloud=str(cache), game_key='a'*64, mode='manual')
        if multi:
            self.files.append(h/'extra')
            g['locations'] = [dict(path=str(folder), kind='folder'),dict(path=str(h/'extra'), kind='file')]
        for value in ('first','latest'):
            for p in self.files:p.write_text(value)
            app.backup(g)
            if value == 'first':self.version = g['id']
        for p in self.files:p.write_text('unsaved')
        db.save_games({'A':g, 'B':dict(save=str(h/'other'),cloud=str(h/'other-cache'))})
        with db._connect() as conn:conn.execute(c.SCHEMA)
        games, self.owner = db.restore_context('A')
        self.g = games['A']
        self.items = app.roots(self.g)
        self.marker,self.old = c.paths(self.items)
        self.stages = []
        for i,(_,kind) in enumerate(self.items):
            stage = h/f'stage{i}'
            self.stages.append(stage)
            if kind=='folder':
                stage.mkdir()
                (stage/'slot').write_text('first')
            else:stage.write_text('first')
        fingerprint, files = c.source(self.g,self.version)
        self.after = dict(self.g,id=self.version,base=files,manual_restore=True)
        self.record = dict(before=c.context(self.owner,self.items,self.g),
                           after=c.context(self.owner,self.items,self.after),
                           version=self.version,source=fingerprint,
                           prior=[c.state(p,k) for p,k in self.items],
                           installed=[c.state(p,k) for p,(_,k) in zip(self.stages,self.items)])
        self.temp = h/'notice.tmp'
        self.op = '1'*32
        self.temp.write_bytes(c.notice(self.op,self.record))

    def register(self, committed=False):
        phase = 'committed' if committed else 'prepared'
        values = [*c.keys(self.owner,self.items),self.op,phase,c.encode(self.record)]
        pin = c.physical_path(self.marker if committed else self.temp)
        seal = c.digest(values+[pin])
        with self.db._connect() as conn:
            if committed:
                conn.execute('UPDATE games SET profile=? WHERE name=?',(c.encode(self.after),'A'))
                conn.execute('DELETE FROM recovery_v2')
            conn.execute('INSERT INTO recovery_v2 VALUES (?,?,?,?,?,?)', (*values,seal))

    def install(self, committed=False):
        self.register()
        self.temp.rename(self.marker)
        for (p,_),stage,old in zip(self.items,self.stages,self.old):
            p.rename(old)
            stage.rename(p)
        if committed:self.register(True)

    def check(self, expected, name='A'):
        def snapshot():
            return {p.relative_to(self.home):(p.lstat().st_ino,p.read_bytes() if p.is_file() else None)
                    for p in self.home.rglob('*')}
        before=snapshot()
        self.assertEqual(c.classify(self.db,name),expected)
        self.assertEqual(snapshot(),before)

    def test_boundaries(self):
        for multi in (False,True):
            self.fixture(multi)
            self.check(c.NONE)
            self.register()
            self.check(c.REVIEW)
            self.temp.rename(self.marker)
            self.check(c.REVIEW)
            for i,((p,_),stage,old) in enumerate(zip(self.items,self.stages,self.old)):
                p.rename(old)
                self.check(c.REVIEW)
                stage.rename(p)
                if i+1<len(self.items):self.check(c.REVIEW)
            self.check(c.INSTALLED)
            self.check(c.NONE,'B')
            self.register(True)
            self.check(c.COMMITTED)
            for p in self.files:p.write_text('later')
            self.check(c.COMMITTED)
            self.marker.unlink()
            self.check(c.REVIEW)
            self.check(c.NONE,'B')

    def test_precommit_external_or_mixed(self):
        for multi in (False,True):
            self.fixture(multi)
            self.install()
            self.files[0].write_text('later')
            self.check(c.REVIEW)

    def test_legacy_and_downgrade(self):
        self.fixture(True)
        self.install(True)
        for p in self.files:p.write_text('later')
        for alias in c.aliases(self.g,self.items):
            alias.write_text('{}')
            self.check(c.REVIEW)
            alias.unlink()
            self.marker.rename(alias)
            self.check(c.REVIEW)
            alias.rename(self.marker)
        with self.db._connect() as conn:conn.execute('DELETE FROM recovery_v2')
        self.check(c.REVIEW)
        self.marker.write_text('{"token":"1111111111111111","present":[true,true]}')
        self.marker.rename(app.journal([(Path(row['path']),row['kind']) for row in self.g['locations']]))
        self.check(c.REVIEW)

    def test_old_sqlite_without_marker(self):
        self.fixture()
        alias=app.restore_marker(self.home/'save')
        self.db.marker_evidence(app._marker_key(alias),prepare='experiment')
        self.check(c.REVIEW)
        self.check(c.NONE,'B')

    def test_wrong_evidence(self):
        for change in ("phase='committed'", "seal='bad'", "record='{}'", "operation='wrong'"):
            self.fixture()
            self.install()
            with self.db._connect() as conn:conn.execute('UPDATE recovery_v2 SET '+change)
            self.check(c.REVIEW)

    def test_lost_db(self):
        self.fixture()
        self.install()
        self.db.path.rename(self.home/'lost')
        self.check(c.REVIEW)
        self.assertFalse(self.db.path.exists())

    def test_changes(self):
        for which in ('account','profile','source','previous','notice','replacement','link','missing'):
            with self.subTest(which=which):
                self.fixture()
                self.install(True)
                if which=='account':self.db.remember_account('other')
                if which=='profile':
                    games=self.db.load_games()
                    games['A']['save']=str(self.home/'changed')
                    self.db.save_games(games)
                if which=='source':(self.home/'cache'/self.version).write_bytes(b'bad')
                if which=='previous':(self.old[0]/'slot').write_text('later')
                if which=='notice':self.marker.write_bytes(b'bad')
                if which=='replacement':
                    new=self.home/'new'
                    new.write_bytes(self.marker.read_bytes())
                    new.replace(self.marker)
                if which=='link':(self.home/'link').hardlink_to(self.marker)
                if which=='missing':self.files[0].parent.rename(self.home/'moved')
                self.check(c.REVIEW)

    def test_conflicting_notice_and_late_alias(self):
        from unittest.mock import patch
        self.fixture(True)
        self.install()
        other=c.paths([self.items[1]])[0]
        other.write_bytes(self.marker.read_bytes())
        self.check(c.REVIEW)
        other.unlink()
        alias=app.journal(self.items)
        original=c.source
        def during(*args):
            result=original(*args)
            alias.write_text('{}')
            return result
        with patch.object(c,'source',during):
            self.assertEqual(c.classify(self.db,'A'),c.REVIEW)
        self.assertTrue(alias.exists())

    def test_phase_is_not_a_commit(self):
        self.fixture()
        self.install()
        prior=self.db.load_games()
        self.register(True)
        self.db.save_games(prior)
        self.check(c.REVIEW)

    def test_orphan_previous_and_legacy_only(self):
        self.fixture()
        alias=app.restore_marker(self.home/'save')
        alias.write_text('{}')
        self.check(c.REVIEW)
        alias.unlink()
        self.old[0].mkdir()
        self.check(c.REVIEW)
        self.check(c.NONE,'B')

    def test_reserved_overlap_before_read(self):
        from unittest.mock import patch
        for committed in (False, True):
            self.fixture(True)
            self.install(committed)
            games=self.db.load_games()
            tmp=tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            games['C']=dict(save=str(Path(tmp.name)/'independent'),cloud=str(Path(tmp.name)/'third'))
            for key,path in [('save',self.old[0]), ('save',self.marker),
                             ('cloud',self.old[1]/'nested'), ('mirror',self.old[1]),
                             ('save',app.journal(self.items)), ('cloud',self.home),
                             ('external',self.old[1])]:
                with self.subTest(key=key,path=path,committed=committed):
                    games['B']=dict(save=str(self.home/'other'),cloud=str(self.home/'other-cache'))
                    games['B'][key]={} if key=='external' else str(path)
                    self.db.save_games(games)
                    with patch('intercambio.external_folder',return_value=path), \
                         patch.object(app,'hash_file',side_effect=AssertionError) as hashed, \
                         patch.object(c,'check_notice',side_effect=AssertionError) as opened:
                        self.check(c.REVIEW)
                        self.check(c.REVIEW,'B')
                        self.check(c.NONE,'C')
                        hashed.assert_not_called()
                        opened.assert_not_called()

    def test_renamed_parent_alias(self):
        self.fixture()
        self.install()
        games=self.db.load_games()
        games['New']=games.pop('A')
        games['New']['save']=str(self.home/'cache'/'..'/'save')
        self.db.save_games(games)
        self.check(c.REVIEW,'New')
        self.check(c.NONE,'B')

    def test_parent_link_and_physical_alias(self):
        from unittest.mock import patch
        self.fixture(True)
        self.install()
        games=self.db.load_games()
        link=self.home/'linked'
        link.symlink_to(self.home,target_is_directory=True)
        games['B']['save']=str(link/self.old[1].name)
        self.db.save_games(games)
        with patch.object(app,'hash_file') as hashed:
            self.check(c.REVIEW)
            self.check(c.REVIEW,'B')
            hashed.assert_not_called()
        same=self.home/'same'
        same.hardlink_to(self.old[0])
        games['B']['save']=str(same)
        self.db.save_games(games)
        self.check(c.REVIEW)
        self.check(c.REVIEW,'B')

    def test_own_reserved_and_order(self):
        self.fixture(True)
        self.assertEqual(c.paths(self.items)[0],c.paths(self.items[::-1])[0])
        self.assertEqual(c.keys(self.owner,self.items),c.keys(self.owner,self.items[::-1]))
        games=self.db.load_games()
        games['A']['mirror']=str(self.old[1]/'missing')
        self.db.save_games(games)
        self.check(c.REVIEW)
        self.check(c.NONE,'B')

    def test_orphan_namespace(self):
        from unittest.mock import patch
        for committed in (False, True):
            self.fixture()
            self.install(committed)
            original = self.db.load_games()
            previous = self.old[0]
            (self.home/'.SavePhoenix-V2-Future').mkdir()
            for deleted in (False, True):
                games = {'C': dict(save=str(self.home/'third'), cloud=str(self.home/'third-cache'))}
                if not deleted:
                    games['A'] = dict(original['A'], save=str(self.home/'moved'))
                for key, path in [('save', previous), ('save', self.marker),
                                  ('save', previous/'child'), ('cloud', previous),
                                  ('mirror', self.marker), ('external', previous),
                                  ('locations', previous/'slot'),
                                  ('save', self.home/'.SavePhoenix-V2-Future'/'nested')]:
                    with self.subTest(committed=committed, deleted=deleted, key=key, path=path):
                        b = games['B'] = original['B'].copy()
                        if key == 'locations':
                            b[key] = [dict(path=b['save'], kind='folder'),
                                      dict(path=str(path), kind='file')]
                        else:
                            b[key] = {} if key == 'external' else str(path)
                        self.db.save_games(games)
                        with patch('intercambio.external_folder', return_value=path), \
                             patch.object(app, 'hash_file', side_effect=AssertionError) as hashed, \
                             patch.object(c, 'check_notice', side_effect=AssertionError) as opened:
                            self.check(c.NONE, 'C')
                            if not deleted:
                                self.check(c.REVIEW, 'A')
                            self.check(c.REVIEW, 'B')
                            hashed.assert_not_called()
                            opened.assert_not_called()
