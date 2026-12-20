import http.client
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from benchmark import benchmark
from continuity import brief, bundle, database, transact
from desk import server
from install import install, sample, pick


class Continuity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='seal tests ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HANDOFFSEAL_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.repo = sample(self.home)

    def update(self, kind='review', value='fail', agent='owner', key='windows', **kwargs):
        return transact(self.repo, dict(kind=kind, value=value, agent=agent, key=key, note='Log B'), **kwargs)

    def test_score_and_resolution(self):
        self.assertIsNone(transact(self.repo)['scores']['nova']['agreement'])
        result = self.update()
        self.assertEqual(result['scores']['atlas']['agreement'], 50)
        self.assertEqual(result['scores']['nova']['agreement'], 100)
        self.assertEqual(result['conflicts'][0]['resolution']['value'], 'fail')
        self.update(value='pass')
        self.assertFalse(self.update('task','done',key='inspect')['blocked'])

    def test_late_contradiction_reopens_review(self):
        result = self.update('claim','fail','nova','linux')
        self.assertEqual(result['requirements']['linux']['status'],'CONFLICT')
        self.assertIsNone(result['scores']['atlas']['agreement'])
        self.assertEqual(self.update(key='linux')['scores']['nova']['agreement'],100)

    def test_stale_writer(self):
        before = transact(self.repo)
        self.update()
        with self.assertRaises(ValueError):
            self.update(expected=before['token'])

    def test_dirty(self):
        (self.repo/'dirty').touch()
        with self.assertRaises(ValueError):
            self.update()
        self.assertTrue(transact(self.repo)['blocked'])

    def test_restore_and_rollback(self):
        initial = bundle(transact(self.repo)['history'])
        updated = self.update()
        with self.assertRaises(ValueError):
            transact(self.repo, incoming=initial)
        dest = self.home/'clone'
        subprocess.run(['git','clone','-q',str(self.repo),str(dest)],check=True)
        transact(dest, incoming=initial)
        copy = transact(dest, incoming=bundle(updated['history']))
        self.assertEqual(copy,updated)
        self.assertIn('Check Windows compatibility',brief(copy))
        initial['events'][0]['note']='edited'
        with self.assertRaises(ValueError):
            transact(dest,incoming=initial)

    def test_damaged_journal(self):
        db = sqlite3.connect(database(self.repo))
        db.execute('UPDATE journal SET seal=? WHERE id=2',('invalid',))
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            transact(self.repo)

    def test_crash(self):
        before = transact(self.repo)
        code = """import sqlite3,os,sys
db=sqlite3.connect(sys.argv[1])
db.execute("INSERT INTO journal(entry,seal) VALUES ('partial','broken')")
os._exit(7)"""
        proc = subprocess.run([sys.executable,'-c',code,str(database(self.repo))])
        self.assertEqual(proc.returncode,7)
        self.assertEqual(before,transact(self.repo))
        self.assertEqual(before['pending'],['inspect'])

    def test_benchmarks(self):
        suite = benchmark()
        self.assertGreaterEqual(len(suite['cases']),20)
        self.assertTrue(suite['passed'],suite)

    @unittest.skipUnless(os.name == 'nt', 'Windows project picker')
    def test_windows_picker(self):
        import tkinter as tk

        def click_sample(root):
            for widget in root.winfo_children():
                if isinstance(widget, tk.Button) and widget.cget('text') == 'Try a new sample':
                    widget.invoke()
                    return
            self.fail('Missing sample button')

        with patch.object(tk.Tk,'mainloop',click_sample):
            chosen = pick(self.home)
        self.assertEqual(transact(chosen)['pending'],['inspect'])

    def test_installed_cli(self):
        app = install(self.home, desktop=self.home)
        cmd = [sys.executable,str(app/'handoffseal.py')]
        def run(*args, status=0):
            proc = subprocess.run(cmd+list(args),cwd=self.repo,capture_output=True)
            self.assertEqual(proc.returncode,status,proc.stderr)
            return proc.stdout
        run('record','task','inspect','nova','progress','Found log')
        self.assertIn(b'Found log',run('resume','--brief',status=1))
        file = str(self.home/'backup.json')
        run('export',file)
        run('restore',file)
        run('export',file,status=2)
        if os.name=='nt':
            self.assertTrue((self.home/'HandoffSeal.cmd').exists())

    def test_dashboard(self):
        with server(self.repo) as app:
            thread = threading.Thread(target=app.serve_forever,daemon=True)
            thread.start()
            try:
                def call(op, secret=app.url.split('#')[1], origin='http://'+app.host, **extra):
                    conn = http.client.HTTPConnection(app.host, timeout=10)
                    conn.request('POST','/api',json.dumps(dict(op=op,**extra)),
                                 {'Origin':origin,'X-Session':secret})
                    response = conn.getresponse()
                    data = json.loads(response.read())
                    conn.close()
                    return response.status,data
                self.assertEqual(call('read',secret='bad')[0],403)
                self.assertEqual(call('read',origin='https://example.invalid')[0],403)
                status, data = call('read')
                self.assertEqual(status,200)
                change = dict(kind='review',key='windows',value='fail',agent='owner',note='Log B')
                status, view = call('record',entry=change,token=data['token'])
                self.assertEqual(status,200)
                self.assertEqual(view['scores']['nova']['agreement'],100)
                self.assertEqual(call('record',entry=change,token=data['token'])[0],400)
                self.assertTrue(call('benchmark')[1]['passed'])
            finally:
                app.shutdown()
                thread.join()
