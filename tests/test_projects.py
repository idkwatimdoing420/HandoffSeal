import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import call, patch

import projects
from continuity import database, transact
from install import sample, pick, window


class Projects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='seal projects ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        env = patch.dict(os.environ, HANDOFFSEAL_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.first = sample(self.home)
        self.second = sample(self.home)

    def cli(self, *argv, code=0):
        parser = argparse.ArgumentParser()
        projects.commands(parser.add_subparsers())
        args = parser.parse_args(['projects', *map(str, argv)])
        stream = io.StringIO()
        with redirect_stdout(stream):
            self.assertEqual(projects.run(args), code)
        return json.loads(stream.getvalue())

    def test_recent_order_and_forget(self):
        self.assertEqual(self.cli('list'), [])
        self.cli('add', self.first)
        self.cli('add', self.second)
        self.cli('add', self.first)
        self.assertEqual([r['path'] for r in self.cli('list')], list(map(str,[self.first,self.second])))
        old = transact(self.first)
        result = self.cli('status',self.first,code=1)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['seal'],old['seal'])
        self.cli('remove', self.first)
        self.assertEqual(transact(self.first),old)
        self.assertEqual(len(self.cli('list')),1)
        self.cli('add', self.first)
        self.assertEqual(transact(self.first),old)

    def test_unavailable_journal_is_not_reset(self):
        projects.register(self.first)
        projects.register(self.second)
        db = database(self.first)
        db.rename(db.with_suffix('.backup'))
        health = self.cli('status',code=1)
        self.assertEqual([r['available'] for r in health],[True,False])
        with self.assertRaisesRegex(ValueError,'journal unavailable'):
            projects.register(self.first)
        self.assertFalse(db.exists())

    def test_replaced_location_requires_new_trust(self):
        projects.register(self.first)
        self.first.rename(self.home/'previous')
        self.second.rename(self.first)
        with self.assertRaisesRegex(ValueError,'location changed'):
            projects.register(self.first)
        self.first.rename(self.second)
        self.assertTrue(projects.forget(self.first))

    def test_switch_returns_to_picker(self):
        with patch('install.pick',side_effect=[self.first,self.second]), \
             patch('install._dashboard',side_effect=[True,False]) as dashboard:
            window(self.home)
        self.assertEqual(dashboard.call_args_list,[call(self.first),call(self.second)])

    @unittest.skipUnless(os.name=='nt','Windows recent projects picker')
    def test_native_picker(self):
        import tkinter as tk
        projects.register(self.first)
        projects.register(self.second)
        def choose(root):
            group = next(c for c in root.winfo_children() if isinstance(c,tk.LabelFrame))
            buttons = {c.cget('text'):c for c in group.winfo_children() if isinstance(c,tk.Button)}
            buttons['Forget project'].invoke()
            buttons['Open selected project'].invoke()
        with patch.object(tk.Tk,'mainloop',choose), patch('tkinter.messagebox.askyesno',return_value=True):
            self.assertEqual(Path(pick(self.home)),self.first)
        self.assertEqual(len(projects.list_projects()),1)
        self.assertEqual(transact(self.second)['pending'],['inspect'])
