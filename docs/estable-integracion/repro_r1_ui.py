"""Negative controls for 3603fd4 only. Run with a Tk display and Python 3.11+."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import Partidas as app
from test_main_window import descendants, wait_history
from test_restore_commit import RestoreCommitTest


def reproduce(multi,case):
    t=RestoreCommitTest()
    try:
        t.fixture(multi)
        t.interrupted('committed' if case=='alias' else 'before_commit')
        marker=next(iter(app.recovery_records(t.g)))
        if case!='selected':t.write('advanced')
        if case in ('alias','lost'):
            data=json.loads(marker.read_text())
            del data['r1'],data['format']
            marker.write_text(json.dumps(data))
            if case=='alias':
                alias=app.journal([(Path(r['path']),r['kind']) for r in app.location_rows(t.g)])
                assert alias!=marker
                marker=marker.rename(alias)
            else:
                with sqlite3.connect(t.db.path) as db:
                    db.execute("DELETE FROM meta WHERE key LIKE 'restore-marker/%'")
        before=[f.read_bytes() for f in t.files]
        root=tk.Tk()
        try:
            with (patch.dict(os.environ,t.env),patch('idiomas.current','es'),
                  patch('tkinter.Tk',return_value=root),patch.object(root,'mainloop'),
                  patch('first_use.pending',return_value=(False,False)),
                  patch('nube.credentials_path',return_value=t.home/'absent'),
                  patch('tkinter.messagebox.showerror') as error,
                  patch('tkinter.messagebox.askyesno',return_value=False) as confirm):
                app.main()
                wait_history(root)
                button=next(w for w in descendants(root) if isinstance(w,ttk.Button)
                            and w['text']=='Recuperar operación interrumpida')
                assert button.winfo_viewable()
                button.invoke()
                assert confirm.call_args.kwargs['default']=='no' and marker.exists()
                assert before==[f.read_bytes() for f in t.files]
                wait_history(root)
                confirm.return_value=True
                button.invoke()
                wait_history(root)
                error.assert_not_called()
                assert not marker.exists()
                fresh=t.db.load_games()['A']
                active=[f.read_text() for f in t.files]
                t.write('next')
                app.backup(fresh)
                parent=app.info(t.archive.parent/fresh['id'])['parent']
                print(len(t.files),case,active,'parent', 'latest' if parent==t.original['id'] else 'first')
                assert parent==(t.archive.name if case=='alias' else t.original['id'])
                assert all(p.read_bytes()==v for p,v in t.zips.items())
        finally:
            for timer in root.tk.call('after','info'):root.after_cancel(timer)
            root.destroy()
    finally:t.doCleanups()


if __name__=='__main__':
    for multi in (False,True):
        for case in ('selected','advanced','lost'):reproduce(multi,case)
    reproduce(True,'alias')
