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
import release_approval as approval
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

    def run_gate(self,*args,policy=None,owner_key=None):
        env=dict(os.environ)
        env.pop(gate.POLICY_ENV,None)
        env.pop(approval.OWNER_KEY_ENV,None)
        if owner_key is not None:
            env[approval.OWNER_KEY_ENV]=str(owner_key)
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

    def test_private_markers_in_utf16_and_unicode_aliases(self):
        marker='fictional-'+'sensitive'
        for encoding in ('utf-16le','utf-16be'):
            for offset in (b'',b'X'):
                scanner=gate.Scanner(gate.load_policy(json.dumps([marker])))
                scanner.data('synthetic.bin',offset+marker.upper().encode(encoding))
                self.assertTrue(scanner.findings)
        scanner=gate.Scanner(gate.load_policy(json.dumps([marker])))
        scanner.data('test.txt',marker.translate(str.maketrans(
            {chr(c):chr(c+0xfee0) for c in range(ord('a'),ord('z')+1)})).encode())
        self.assertTrue(scanner.findings)

    def test_zip_appended_to_executable_and_unsafe_members(self):
        artifact=self.root/'candidate.exe'
        artifact.write_bytes(b'MZ fictional executable')
        marker='fictional-'+'hidden-member'
        with zipfile.ZipFile(artifact,'a',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('nested/data.txt',marker)
        self.assertEqual(self.run_gate('--artifact',artifact,policy=[marker])[0],1)
        for names in [('C:/unsafe.txt',),('Fiction.txt','fiction.txt'),('../outside.txt',)]:
            with self.subTest(names=names):
                with zipfile.ZipFile(artifact,'w') as z:
                    for name in names:
                        z.writestr(name,'synthetic text')
                self.assertEqual(self.run_gate('--artifact',artifact)[0],2)
        with zipfile.ZipFile(artifact,'w') as z:
            info=zipfile.ZipInfo('link')
            info.create_system=3
            info.external_attr=(0o120777<<16)
            z.writestr(info,'fictional target')
        self.assertEqual(self.run_gate('--artifact',artifact)[0],2)

    def test_archive_alias_and_opaque_magic_fail_closed(self):
        artifact=self.root/'data.bin'
        artifact.write_bytes(bytes.fromhex('1f8b')+b'fictional opaque archive')
        self.assertEqual(self.run_gate('--artifact',artifact)[0],2)
        # Scanning the same blob as a plain file must not skip its archive alias.
        (self.repo/'a.txt').write_text('fictional text')
        (self.repo/'z.zip').write_text('fictional text')
        self.commit('Synthetic invalid archive alias')
        self.assertEqual(self.run_gate('--history')[0],2)

    def release_fixture(self):
        artifact=self.root/'candidate.exe'
        artifact.write_bytes(b'synthetic artifact')
        unpacked=self.root/'installed'
        unpacked.mkdir()
        (unpacked/'program.txt').write_text('synthetic unpacked source')
        receipt=self.root/'review.json'
        signature=receipt.with_suffix('.json.sig')
        target='github.com/example/project@v1.2.3'
        args=('--history','--artifact',artifact,'--artifact-dir',unpacked,'--target',target)
        policy=['fictional-'+'denied-marker']
        return artifact,unpacked,receipt,signature,target,args,policy

    def synthetic_key(self,name):
        key=self.root/name
        subprocess.run(['ssh-keygen','-q','-t','ed25519','-N','','-f',str(key)],
                       check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        return key,key.with_suffix('.pub')

    def sign(self,receipt,key):
        # Sign only disposable fictional fixtures. Production owner keys are never used by tests.
        signature=receipt.with_suffix('.json.sig')
        if signature.exists():
            signature.unlink()
        subprocess.run(['ssh-keygen','-Y','sign','-f',str(key),'-n',approval.NAMESPACE,str(receipt)],
                       check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)

    def test_release_fails_without_policy_and_authentic_approval(self):
        artifact,unpacked,receipt,signature,target,args,policy=self.release_fixture()
        release=('--release','--approval',receipt,'--signature',signature)
        self.assertEqual(self.run_gate(*args,*release)[0],2)
        self.assertEqual(self.run_gate(*args,'--prepare-approval',receipt)[0],2)
        code,report,_=self.run_gate(*args,'--prepare-approval',receipt,policy=policy)
        self.assertEqual(code,0)
        self.assertTrue(report['approval_prepared'])
        self.assertFalse(report['release_eligible'])
        self.assertFalse(report['publication_authorized'])
        self.assertEqual(self.run_gate(*args,'--prepare-approval',receipt,policy=policy)[0],2)
        self.assertEqual(self.run_gate(*args,'--release','--approval',receipt,policy=policy)[0],2)
        self.assertEqual(self.run_gate(*args,*release,policy=policy)[0],2)
        key,pub=self.synthetic_key('owner-review')
        self.sign(receipt,key)
        self.assertEqual(self.run_gate(*args,*release,policy=policy)[0],2)
        code,report,_=self.run_gate(*args,*release,policy=policy,owner_key=pub)
        self.assertEqual(code,0)
        self.assertTrue(report['privacy_release_eligible'])
        self.assertTrue(report['owner_approval_verified'])
        self.assertFalse(report['publication_authorized'])
        self.assertEqual(self.run_gate(*args,*release,policy=policy+['extra-marker'],owner_key=pub)[0],2)
        wrong_target=(*args[:-1],'github.com/example/project@v1.2.4')
        self.assertEqual(self.run_gate(*wrong_target,*release,policy=policy,owner_key=pub)[0],2)
        artifact.write_bytes(b'changed after review')
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)
        artifact.write_bytes(b'synthetic artifact')
        (unpacked/'program.txt').write_text('changed installed payload')
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)

    def test_forged_expired_tampered_and_in_checkout_owner_approval_rejected(self):
        artifact,unpacked,receipt,signature,target,args,policy=self.release_fixture()
        release=('--release','--approval',receipt,'--signature',signature)
        code,_,_=self.run_gate(*args,'--prepare-approval',receipt,policy=policy)
        self.assertEqual(code,0)
        key,pub=self.synthetic_key('owner-review')
        other,other_pub=self.synthetic_key('unrelated-reviewer')
        self.sign(receipt,other)
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)
        self.sign(receipt,key)
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=other_pub)[0],2)
        original=receipt.read_bytes()
        receipt.write_bytes(original+b' ')
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)
        receipt.write_bytes(original)
        inside=self.repo/'owner.pub'
        inside.write_bytes(pub.read_bytes())
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=inside)[0],2)
        inside.unlink()
        value=json.loads(original)
        value['expires_at']='2000-01-01T00:00:00+00:00'
        receipt.write_text(json.dumps(value))
        self.sign(receipt,key)
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)
        value['expires_at']='2099-01-01T00:00:00+00:00'
        receipt.write_text(json.dumps(value))
        self.sign(receipt,key)
        self.assertEqual(self.run_gate(*args,*release,policy=policy,owner_key=pub)[0],2)

    def test_private_findings_cannot_prepare_approval(self):
        artifact,unpacked,receipt,signature,target,args,policy=self.release_fixture()
        artifact.write_bytes(policy[0].encode())
        code,report,output=self.run_gate(*args,'--prepare-approval',receipt,policy=policy)
        self.assertEqual(code,1)
        self.assertFalse(report['approval_prepared'])
        self.assertFalse(receipt.exists())
        self.assertNotIn(policy[0],output)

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
