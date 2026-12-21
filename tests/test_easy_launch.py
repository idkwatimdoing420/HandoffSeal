import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from continuity import database, transact
from install import preferred_project, sample
import projects


class EasyLaunch(unittest.TestCase):
    def test_continue_uses_last_registered_project_without_changing_journal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HANDOFFSEAL_HOME=tmp):
            home = Path(tmp).resolve()
            first, second = sample(home), sample(home)
            projects.register(first, home)
            projects.register(second, home)
            before = database(second).read_bytes()
            self.assertEqual(preferred_project(home), second)
            self.assertEqual(database(second).read_bytes(), before)
            projects.register(first, home)
            self.assertEqual(preferred_project(home), first)

    def test_unavailable_recent_never_recreates_its_journal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HANDOFFSEAL_HOME=tmp):
            home = Path(tmp).resolve()
            first, second = sample(home), sample(home)
            projects.register(first, home)
            projects.register(second, home)
            missing = database(second)
            missing.unlink()
            self.assertEqual(preferred_project(home), first)
            self.assertFalse(missing.exists())

    def test_saved_sample_can_continue_without_new_sample(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HANDOFFSEAL_HOME=tmp):
            home = Path(tmp).resolve()
            project = sample(home)
            before = transact(project)
            self.assertEqual(preferred_project(home), project)
            self.assertEqual(transact(project), before)
            self.assertEqual(list(home.glob('sample-*')), [project])

    def test_empty_home_does_not_create_project(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HANDOFFSEAL_HOME=tmp):
            home = Path(tmp).resolve()
            self.assertIsNone(preferred_project(home))
            self.assertEqual(list(home.glob('sample-*')), [])

    @unittest.skipUnless(os.name == 'nt', 'Windows native launcher')
    def test_primary_button_opens_existing_project(self):
        import tkinter as tk
        from install import pick
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HANDOFFSEAL_HOME=tmp):
            home = Path(tmp).resolve()
            project = sample(home)
            before = transact(project)
            def click(root):
                button = next(w for w in root.winfo_children() if isinstance(w, tk.Button)
                              and w.cget('text') == 'Open HandoffSeal')
                button.invoke()
            with patch.object(tk.Tk, 'mainloop', click):
                self.assertEqual(Path(pick(home)), project)
            self.assertEqual(transact(project), before)
            self.assertEqual(len(list(home.glob('sample-*'))), 1)
