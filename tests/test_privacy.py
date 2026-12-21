"""Synthetic privacy controls and release-gate tests, with no actual private project data."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import privacy_access as access
import privacy_gate as gate
import projects
from continuity import transact
from install import sample
from integrations import invoke


class LocalPrivacy(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        env=patch.dict(os.environ,HANDOFFSEAL_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.repo=sample(self.home)
        projects.register(self.repo)

    def test_default_denied_and_no_implicit_public_permission(self):
        original=transact(self.repo)
        self.assertEqual(set(access.status(self.repo)['ai_sharing'].values()),{'deny'})
        with self.assertRaisesRegex(ValueError,'denied'):
            invoke(self.repo,'claude','handoff_read',{})
        self.assertEqual(access.status(self.repo)['public_publication'],'disabled')
        self.assertEqual(transact(self.repo),original)

    def test_read_only_and_revocation_rotate_write_tokens(self):
        access.set_access(self.repo,'claude','read')
        token=invoke(self.repo,'claude','handoff_read',{})['token']
        with self.assertRaisesRegex(ValueError,'denied'):
            invoke(self.repo,'claude','handoff_checkpoint',{'token':token,'note':'Synthetic note'})
        with self.assertRaisesRegex(ValueError,'denied'):
            invoke(self.repo,'codex','handoff_read',{})
        access.set_access(self.repo,'claude','read-write')
        token=invoke(self.repo,'claude','handoff_read',{})['token']
        access.set_access(self.repo,'claude','deny')
        with self.assertRaisesRegex(ValueError,'denied'):
            invoke(self.repo,'claude','handoff_read',{})
        access.set_access(self.repo,'claude','read-write')
        with self.assertRaisesRegex(ValueError,'Stale'):
            invoke(self.repo,'claude','handoff_checkpoint',{'token':token,'note':'Synthetic note'})
        self.assertEqual(access.status(self.repo)['public_publication'],'disabled')
        access.set_access(self.repo,'claude','deny')

    def test_project_isolation_and_forget(self):
        access.set_access(self.repo,'gemini','read')
        other=sample(self.home)
        projects.register(other)
        self.assertEqual(access.status(other)['ai_sharing']['gemini'],'deny')
        self.assertTrue(projects.forget(self.repo))
        projects.register(self.repo)
        self.assertEqual(access.status(self.repo)['ai_sharing']['gemini'],'deny')

    @unittest.skipIf(os.name=='nt','Directory symlink requires privileges on some Windows systems')
    def test_sample_under_parent_alias_returns_trusted_canonical_root(self):
        original=self.home/'canonical-parent'
        original.mkdir()
        alias=self.home/'sample-parent-alias'
        alias.symlink_to(original,target_is_directory=True)
        repo=sample(alias)
        self.assertEqual(repo.parent,original.resolve())
        projects.register(repo)
        access.set_access(repo,'claude','read')
        self.assertIn('handoff',invoke(repo,'claude','handoff_read',{}))

    def test_journal_permission_cannot_grant_sharing(self):
        transact(self.repo,dict(kind='permission',key='ai-share',agent='owner',value='allow',note='Synthetic journal text'))
        with self.assertRaisesRegex(ValueError,'denied'):
            invoke(self.repo,'chatgpt','handoff_read',{})
        with self.assertRaises(ValueError):
            invoke(self.repo,'chatgpt','privacy_grant',{})


class GateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.repo=self.root/'public'
        self.repo.mkdir()
        self.run_git('init','-q')
        (self.repo/'README.md').write_text('Fictional public project')
        self.commit('Initial clean commit')

    def run_git(self,*args):
        return subprocess.check_output(['git','-C',str(self.repo),*args],stderr=subprocess.PIPE)

    def commit(self,msg):
        self.run_git('add','-A')
        self.run_git('-c','user.name=Example','-c','user.email=example@example.invalid','-c','commit.gpgsign=false','commit','-qm',msg)

    def run_gate(self,*args,policy=None):
        env=dict(os.environ)
        env.pop(gate.POLICY_ENV,None)
        if policy is not None:
            env[gate.POLICY_ENV]=json.dumps(policy)
        buffer=io.StringIO()
        with patch.dict(os.environ,env,clear=True),contextlib.redirect_stdout(buffer):
            code=gate.main(['--repo',str(self.repo),*map(str,args)])
        return code,json.loads(buffer.getvalue()),buffer.getvalue()

    def test_history_retains_deleted_private_marker_without_disclosing(self):
        marker='fictional-'+'sensitive-canary'
        (self.repo/'temporary.txt').write_text(marker)
        self.commit('Synthetic accidental addition')
        (self.repo/'temporary.txt').unlink()
        self.commit('Synthetic deletion')
        code,report,output=self.run_gate('--history',policy=[marker])
        self.assertEqual(code,1)
        self.assertNotIn(marker,output)
        self.assertNotIn('temporary.txt',output)
        self.assertEqual(report['status'],'BLOCKED')
        self.assertEqual(self.run_gate(policy=[marker])[0],0)

    def test_zip_member_and_credential_detection(self):
        artifact=self.root/'candidate.zip'
        synthetic='gh'+'p_'+'x'*36
        with zipfile.ZipFile(artifact,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('nested/fixture.txt',synthetic)
        code,report,output=self.run_gate('--artifact',artifact)
        self.assertEqual(code,1)
        self.assertNotIn(synthetic,output)
        self.assertTrue(any(f['rule']=='github-token' for f in report['findings']))

    def test_binary_credential_scan_preserves_token_boundaries_and_utf16(self):
        scanner=gate.Scanner()
        scanner.data('synthetic.bin',('task-'+'x'*40).encode())
        self.assertEqual(scanner.report()['finding_count'],0)
        key='s'+'k-'+'x'*40
        scanner.data('utf16.bin',b'X'+key.encode('utf-16le'))
        self.assertTrue(any(f['rule']=='provider-key' for f in scanner.report()['findings']))
        scanner=gate.Scanner()
        scanner.data('prefix.bin',('note'+'s'+'k-proj-'+'x'*40).encode())
        self.assertTrue(any(f['rule']=='provider-key' for f in scanner.report()['findings']))

    def test_release_fails_without_policy_and_exact_approval(self):
        artifact=self.root/'candidate.exe'
        artifact.write_bytes(b'synthetic artifact')
        unpacked=self.root/'installed'
        unpacked.mkdir()
        (unpacked/'program.txt').write_text('synthetic unpacked source')
        receipt=self.root/'review.json'
        args=('--history','--artifact',artifact,'--artifact-dir',unpacked)
        marker='fictional-'+'denied-marker'
        self.assertEqual(self.run_gate(*args,'--release','--approval',receipt)[0],2)
        code,report,_=self.run_gate(*args,policy=[marker])
        self.assertEqual(code,0)
        self.assertFalse(report['release_eligible'])
        receipt.write_text(json.dumps(dict(decision='allow-publication',scope='public-release',commit=report['commit'],review_scope=report['review_scope'])))
        code,report,_=self.run_gate(*args,'--release','--approval',receipt,policy=[marker])
        self.assertEqual(code,0)
        self.assertTrue(report['release_eligible'])
        self.assertEqual(self.run_gate(*args,'--release','--approval',receipt,policy=[marker+'-extra'])[0],2)
        artifact.write_bytes(b'changed after review')
        self.assertEqual(self.run_gate(*args,'--release','--approval',receipt,policy=[marker])[0],2)

    def test_public_source_admission_requires_private_policy_history_clean_checkout(self):
        marker='fictional-'+'private-source'
        self.assertEqual(self.run_gate('--public-source','--history')[0],2)
        self.assertEqual(self.run_gate('--public-source',policy=[marker])[0],2)
        code,report,_=self.run_gate('--public-source','--history',policy=[marker])
        self.assertEqual(code,0)
        self.assertTrue(report['public_source_eligible'])
        (self.repo/'README.md').write_text('Uncommitted synthetic update')
        self.assertEqual(self.run_gate('--public-source','--history',policy=[marker])[0],2)

    def test_private_file_blocked_even_without_private_policy(self):
        (self.repo/'fixture.sqlite3').write_bytes(b'fictional local database')
        self.commit('Synthetic private file')
        self.assertEqual(self.run_gate()[0],1)
