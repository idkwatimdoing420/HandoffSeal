import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import desktop_support as desktop
from desk import server
from handoffseal import git
from install import sample
from continuity import transact, database
import projects


class Reliability(unittest.TestCase):
    def test_quiet_git_and_bounded_timeout(self):
        with patch('handoffseal.subprocess.run') as run, patch.object(subprocess,'CREATE_NO_WINDOW',0x08000000,create=True):
            run.return_value.stdout=b'example'
            self.assertEqual(git('.', 'status'),b'example')
            self.assertEqual(run.call_args.kwargs['creationflags'],0x08000000)
            self.assertEqual(run.call_args.kwargs['stdin'],subprocess.DEVNULL)
            self.assertEqual(run.call_args.kwargs['timeout'],15)
            run.side_effect=subprocess.TimeoutExpired('git',15)
            with self.assertRaises(OSError):
                git('.', 'status')

    def test_duplicate_instance_lock_and_reopen(self):
        with tempfile.TemporaryDirectory() as temp:
            with desktop.desktop_lock(temp) as acquired:
                self.assertTrue(acquired)
                with desktop.desktop_lock(temp) as duplicate:
                    self.assertFalse(duplicate)
            with desktop.desktop_lock(temp) as acquired:
                self.assertTrue(acquired)

    def test_release_check_uses_fixed_endpoint_and_never_downloads(self):
        with patch('desktop_support.urlopen') as fetch:
            response=fetch.return_value.__enter__.return_value
            response.read.return_value=json.dumps({'tag_name':'v9.1.2','html_url':'https://invalid.example'}).encode()
            self.assertEqual(desktop.check_update(),{'version':'9.1.2','available':True})
            self.assertEqual(fetch.call_args.args[0].full_url,desktop.RELEASE_API)
            self.assertEqual(fetch.call_args.kwargs['timeout'],8)
            response.read.return_value=b'{"tag_name":"v0.0.1"}'
            self.assertFalse(desktop.check_update()['available'])
            response.read.return_value=b'{"tag_name":"v9.1.2","prerelease":true}'
            with self.assertRaises(ValueError):
                desktop.check_update()
            response.read.return_value=b'x'*65537
            with self.assertRaises(ValueError):
                desktop.check_update()

    def test_default_browser_fallback(self):
        with patch('desktop_support.webbrowser.open',return_value=True) as browser:
            self.assertTrue(desktop.open_desk('http://127.0.0.1:1234/#test',app_window=False))
            browser.assert_called_once_with('http://127.0.0.1:1234/#test')

    def test_periodic_git_work_does_not_block_http(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HANDOFFSEAL_HOME=temp):
            repo=sample(Path(temp))
            before=transact(repo)
            entered, release=threading.Event(),threading.Event()

            def long_check(*args, **kwargs):
                entered.set()
                release.wait(5)

            with server(repo) as app, patch('desk.transact',side_effect=long_check) as slow:
                thread=threading.Thread(target=app.serve_forever,daemon=True)
                app.next_check=0
                thread.start()
                try:
                    self.assertTrue(entered.wait(3))
                    app.next_check=0
                    conn=http.client.HTTPConnection(app.host,timeout=2)
                    conn.request('GET','/desk.js')
                    reply=conn.getresponse()
                    self.assertEqual(reply.status,200)
                    reply.read();conn.close()
                    self.assertEqual(slow.call_count,1)
                finally:
                    release.set()
                    app.shutdown()
                    thread.join()
                    if app.maintenance:
                        app.maintenance.join(2)
            self.assertEqual(transact(repo),before)

    def test_repair_replaces_stopped_session_and_preserves_journal(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HANDOFFSEAL_HOME=temp):
            repo=sample(Path(temp))
            projects.register(repo)
            before=transact(repo)
            session=desktop.DeskSession(repo)
            try:
                first=session.recover()
                self.assertTrue(session.healthy())
                conn=http.client.HTTPConnection(session.app.host,timeout=2)
                conn.request('GET','/health',headers={'Host':'untrusted.invalid'})
                with conn.getresponse() as res:
                    self.assertEqual(res.status,404)
                conn.close()
                session.app.shutdown()
                session.thread.join(2)
                self.assertFalse(session.healthy())
                second=session.recover()
                self.assertNotEqual(first,second)
                self.assertTrue(session.healthy())
                self.assertEqual(transact(repo),before)
            finally:
                session.close()
            self.assertFalse(session.healthy())
            with self.assertRaises(ValueError):
                session.recover()

    def test_repair_never_recreates_missing_journal(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HANDOFFSEAL_HOME=temp):
            repo=sample(Path(temp))
            projects.register(repo)
            path=database(repo)
            path.unlink()
            session=desktop.DeskSession(repo)
            try:
                with self.assertRaises(ValueError):
                    session.recover()
                self.assertFalse(path.exists())
            finally:
                session.close()

    def test_existing_only_refuses_empty_database(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,HANDOFFSEAL_HOME=temp):
            repo=sample(Path(temp))
            path=database(repo)
            path.unlink()
            path.touch()
            with self.assertRaises(ValueError):
                transact(repo,existing_only=True)
            self.assertEqual(path.stat().st_size,0)

    @unittest.skipUnless(os.name=='nt','Windows notification area')
    def test_native_tray_fallback_or_clean_close(self):
        import tkinter as tk
        from wintray import Tray
        import gc
        root=tk.Tk()
        tray=None
        try:
            try:
                tray=Tray(root,lambda:None)
            except OSError:
                return  # headless Windows runner may have no Explorer shell
            self.assertTrue(tray.active)
            tray.close()
            self.assertFalse(tray.active)
        finally:
            root.destroy()
            # ctypes WNDPROC closures retain Tk references until cyclic collection.
            del tray, root
            gc.collect()
