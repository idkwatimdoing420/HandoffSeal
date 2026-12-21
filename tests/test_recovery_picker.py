import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from install import sample, saved_samples, install, pick, preferred_project
from continuity import transact, database

class RecoveryPicker(unittest.TestCase):
    def test_older_review_survives_reinstall_and_new_sample(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HANDOFFSEAL_HOME=tmp):
            home=Path(tmp).resolve()
            old=sample(home)
            saved=transact(old,dict(kind='review',key='windows',agent='owner',value='fail',note='Synthetic log B shows one failure'))
            new=sample(home)
            install(home,desktop=home)
            missing=home/'sample-empty'
            (missing/'.git').mkdir(parents=True)
            before=set(home.glob('*.sqlite3'))
            rows=saved_samples(home)
            self.assertEqual(before,set(home.glob('*.sqlite3')))
            self.assertEqual([p for p,_ in rows],[old,new,missing])
            self.assertIn(saved['seal'][:14],rows[0][1])
            recovered=transact(rows[0][0])
            self.assertEqual(saved,recovered)
            self.assertEqual(recovered['scores']['atlas']['agreement'],50)
            self.assertEqual(recovered['scores']['nova']['agreement'],100)
            self.assertEqual(recovered['pending'],['inspect'])

    def test_clone_with_same_name_has_separate_history(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HANDOFFSEAL_HOME=tmp):
            home = Path(tmp)
            original = sample(home)
            clone = home/'other'/original.name
            subprocess.run(['git','clone','-q',str(original),str(clone)],check=True)
            saved = transact(original)
            blank = transact(clone)
            self.assertEqual(saved['git'],blank['git'])
            self.assertNotEqual(database(original),database(clone))
            self.assertEqual(blank['history'],[])
            self.assertTrue(blank['blocked'])
            transact(clone,dict(kind='task',key='clone',agent='tester',value='start',note='Only in clone'))
            self.assertEqual(transact(original),saved)

    @unittest.skipUnless(os.name == 'nt','Windows native sample picker')
    def test_resume_second_row(self):
        import tkinter as tk
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,HANDOFFSEAL_HOME=tmp):
            home = Path(tmp)
            first = sample(home)
            transact(first,dict(kind='review',key='windows',agent='owner',value='fail',note='Log B'))
            second = sample(home)
            def choose(root):
                frame = next(w for w in root.winfo_children() if isinstance(w,tk.Frame))
                box = next(w for w in frame.winfo_children() if isinstance(w,tk.Listbox))
                self.assertIn(second.name,box.get(1))
                box.selection_clear(0,tk.END)
                box.selection_set(1)
                next(w for w in root.winfo_children() if isinstance(w,tk.Button)
                     and w.cget('text')=='Resume selected sample').invoke()
            with patch.object(tk.Tk,'mainloop',choose):
                self.assertEqual(Path(pick(home)).resolve(),second.resolve())
            self.assertEqual(preferred_project(home),second.resolve())
