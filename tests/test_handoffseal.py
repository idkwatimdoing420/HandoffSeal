import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import handoffseal as a

class Checkpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        (self.repo/'hello.txt').write_text('hello')
        self.git('add', '.')
        self.git('commit', '-qm', 'first')
    def git(self, *args):
        subprocess.run(['git','-C',str(self.repo),*args],check=True, capture_output=True)
    def test_clean_match(self):
        r=a.checkpoint(self.repo,'next')
        self.assertEqual(a.compare(r,self.repo),[])
    def test_note_tamper(self):
        r=a.checkpoint(self.repo,'next'); r['payload']['next_step']='different'
        with self.assertRaises(ValueError): a.validate(r)
    def test_commit_drift(self):
        r=a.checkpoint(self.repo,'next'); self.git('commit','--allow-empty','-qm','second')
        self.assertIn('head',a.compare(r,self.repo))
    def test_branch_drift(self):
        r=a.checkpoint(self.repo,'next'); self.git('checkout','-qb','other')
        self.assertIn('branch',a.compare(r,self.repo))
    def test_dirty_tree_fails_closed(self):
        (self.repo/'secret-name').write_text('private content')
        r=a.checkpoint(self.repo,'next')
        self.assertNotIn('secret-name',json.dumps(r)); self.assertNotIn('private content',json.dumps(r))
        self.assertIn('uncommitted state not verifiable',a.compare(r,self.repo))
    def test_clean_to_dirty(self):
        r=a.checkpoint(self.repo,'next'); (self.repo/'hello.txt').write_text('changed')
        self.assertIn('dirty',a.compare(r,self.repo))
    def test_invalid_schema(self):
        with self.assertRaises(ValueError): a.validate({'payload':None,'sha256':''})
    def test_capture_no_overwrite(self):
        out=Path(self.tmp.name)/'checkpoint.json'
        args=['capture','--repo',str(self.repo),'--next-step','next','--output',str(out)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(a.main(args),0)
            old=out.read_bytes(); self.assertEqual(a.main(args),2)
            self.assertEqual(out.read_bytes(),old)
            self.assertEqual(a.main(['verify',str(out),'--repo',str(self.repo)]),0)

if __name__=='__main__': unittest.main()
