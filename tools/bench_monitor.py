"""Linux + Tk benchmark. Run from the repository root with a window manager."""
import argparse
from collections import Counter
from contextlib import ExitStack
from functools import wraps
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def measure(home, count):
    import tkinter as tk
    import zipfile
    import Partidas as app
    import drive_folders
    import intercambio
    import nube
    import vigilancia
    from perfil_db import ProfileDB
    from test_drive_folders import Drive

    db = ProfileDB()
    drive = Drive()
    session = drive, dict(permissionId='Demo')
    profiles = {}
    for i in range(count):
        exe = home / f'game{i}.exe'
        exe.touch()
        saves, cache = home / f'save{i}', home / f'cache{i}'
        saves.mkdir()
        cache.mkdir()
        (saves / 'slot.sav').write_bytes(b'A' * 65536)
        key = app.digest(str(i).encode())
        g = dict(exe=str(exe), save=str(saves), cloud=str(cache), game_key=key,
                 mode='manual', observe=True, on_exit=True)
        if not i:
            g.update(account='Demo', key=key, game_id=key, game_name='Demo')
            folder, child = drive_folders.prepare_game(session, dict(g, pending_default=True), lambda: None)
            g.update(drive_root=folder['id'], drive_folder=child['id'])
            db.save_root('Demo', folder['id'], folder['name'])
            db.remember_account('Demo')
            db.library_seen('Demo', mark=True)
        profiles[str(i)] = g
    db.save_games(profiles)
    target = str(home / 'game0.exe')
    phase = 'startup'
    events = Counter()
    ticks, closed, writes, rows, errors = [], [], [], [], []
    phases = [('idle', 7000), ('minimized', 7000)]
    if count:
        phases += [('active', 7000), ('unknown', 7000), ('closed', 12000)]

    def snapshot(paths):
        events['snapshot'] += 1
        image = {'active': target, 'unknown': None}
        processes = [('game0.exe', image[phase])] if phase in image else []
        return vigilancia._match(paths, processes)

    update = vigilancia.Watcher.update

    def tick(self, states, now=None):
        ticks.append(time.monotonic())
        events['poll'] += 1
        require(len(states) == count, 'incomplete poll')
        if count:
            expected = {'active': True, 'unknown': None}.get(phase, False)
            require(states[target] is expected, 'unexpected process state')
            if phase == 'closed':
                closed.append(ticks[-1])
        return update(self, states, now)

    def instrument(obj, name, kind):
        original = getattr(obj, name)

        @wraps(original)
        def counted(*args, **kwargs):
            events[kind] += 1
            if kind == 'write':
                writes.append(time.monotonic())
            return original(*args, **kwargs)
        stack.enter_context(patch.object(obj, name, counted))

    def offline(event, args):
        if event in ('socket.connect', 'socket.getaddrinfo'):
            events['network'] += 1
            raise RuntimeError('network forbidden')

    sys.addaudithook(offline)
    with ExitStack() as stack:
        stack.enter_context(patch.object(app, 'monitor_supported', lambda: True))
        stack.enter_context(patch.object(vigilancia, 'snapshot', snapshot))
        stack.enter_context(patch.object(vigilancia.Watcher, 'update', tick))
        stack.enter_context(patch.object(nube, 'credentials_path', lambda: home / 'absent'))
        stack.enter_context(patch.object(nube, 'connect', lambda *a, **kw: session))
        for obj, name, kind in [(app, 'write_snapshot', 'write'), (app, 'backup', 'backup'),
                                (zipfile.ZipFile, '__init__', 'zip'), (intercambio, 'exchange', 'exchange'),
                                (intercambio, 'copy_missing', 'copy'), (nube, 'connect', 'login'),
                                (drive, 'get', 'get'), (drive, 'post', 'post')]:
            instrument(obj, name, kind)

        class Window(tk.Tk):
            def report_callback_exception(self, *args):
                errors.append(args[0].__name__)
                self.destroy()

            def advance(self):
                nonlocal phase, start, cpu
                end, used = time.monotonic(), time.process_time()
                rows.append(dict(phase=phase, start=start, end=end, cpu=used-cpu,
                                 state=self.state(), events=dict(events)))
                events.clear()
                if not phases:
                    self.destroy()
                    return
                phase, delay = phases.pop(0)
                start, cpu = end, used
                if phase == 'minimized':
                    self.iconify()
                elif phase == 'active':
                    (home / 'save0/slot.sav').write_bytes(b'B' * 65536)
                self.after(delay, self.advance)

            def mainloop(self, *args):
                self.after_idle(self.advance)
                super().mainloop(*args)

        stack.enter_context(patch.object(tk, 'Tk', Window))
        start, cpu = time.monotonic(), time.process_time()
        with patch('first_use.pending', return_value=(False, False)):
            app.main()

    require(not errors and not phases, str(errors))
    for row in rows:
        name, ops = row['phase'], row['events']
        if name not in ('startup', 'idle'):
            require(row['state'] == 'iconic', 'requires a window manager')
        if name != 'startup':
            require(ops.get('poll', 0) >= 2, 'missing polls')
        if name != 'closed':
            require(not set(ops).difference({'snapshot', 'poll'}), str(row))
        require(not ops.get('network'), 'attempted network access')
    if count:
        require(len(writes) == 1 and len(closed) >= 4 and writes[0]-closed[0] >= 7, 'unsafe close')
        saved = db.load_games()['0']
        archive, = home.glob('cache*/PG-*.zip')
        require(saved['synced_id'] == archive.name and not saved.get('pending_upload'), 'pending sync')
        require(list(drive.payloads.values()) == [archive.read_bytes()], 'remote mismatch')
        with zipfile.ZipFile(archive) as z:
            require(z.testzip() is None and any(z.read(n) == b'B'*65536 for n in z.namelist()), 'bad ZIP')
    db.close()
    print(json.dumps(dict(profiles=count, rows=rows, gaps=[b-a for a,b in zip(ticks,ticks[1:])],
                          quiet=writes[0]-closed[0] if count else None)))


def run(count):
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, LOCALAPPDATA=home, USERPROFILE=home)
        with subprocess.Popen([sys.executable, '-X', 'faulthandler', __file__, '--child', str(count)],
                              env=env, stdout=subprocess.PIPE, text=True) as child:
            samples = []
            status = Path(f'/proc/{child.pid}/statm')
            while child.poll() is None:
                try:
                    rss = int(status.read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 2**20
                    samples.append((time.monotonic(), rss))
                except (FileNotFoundError, ProcessLookupError, IndexError):
                    break
                time.sleep(.05)
            output, _ = child.communicate(timeout=5)
            require(child.returncode == 0, 'benchmark failed')
    data = json.loads(output)
    for row in data['rows']:
        start, end = row.pop('start'), row.pop('end')
        values = sorted(r for t,r in samples if start <= t < end)
        row.update(wall=end-start, samples=len(values), rss50=median(values) if values else None,
                   rss95=values[math.ceil(.95*len(values))-1] if values else None)
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--child', type=int, choices=(0,1,10), help=argparse.SUPPRESS)
    parser.add_argument('--repeat', type=int, default=2)
    args = parser.parse_args()
    if args.child is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        with tempfile.TemporaryDirectory() as folder:
            os.environ.update(HOME=folder, LOCALAPPDATA=folder, USERPROFILE=folder)
            measure(Path(folder), args.child)
    else:
        for repeat in range(args.repeat):
            for count in (0,1,10):
                print(json.dumps(dict(run(count), repeat=repeat+1)), flush=True)
