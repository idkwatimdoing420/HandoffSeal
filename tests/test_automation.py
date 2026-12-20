import json
import tempfile
import unittest
import subprocess
import sys
import os
from pathlib import Path
from unittest.mock import patch
from automation import coverage, snapshots, event_reason
from continuity import transact
from install import sample

class Automation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,HANDOFFSEAL_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.repo=sample(Path(tmp.name))

    def test_forgotten_id(self):
        v=transact(self.repo)
        self.assertEqual(coverage(v)['omitted'],['linux'])
        self.assertEqual(coverage(v,'linux-build and WINDOWS.')['omitted'],['linux'])
        self.assertEqual(coverage(v,'linux and windows')['outstanding'],{'windows':'CONFLICT'})
        self.assertIn('Run the Linux suite',snapshots(self.repo)[0]['body'])

    def test_atomic(self):
        v=transact(self.repo)
        with patch('automation.save',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                transact(self.repo,dict(kind='task',value='done',key='inspect',agent='a',note='checked'))
        self.assertEqual(v,transact(self.repo))
        self.assertEqual(len(snapshots(self.repo)),1)

    def test_threshold(self):
        self.assertIsNone(event_reason({'used_percent':79}))
        self.assertEqual(event_reason({'context_window':{'used_percentage':80}}),'usage-threshold')
        self.assertEqual(event_reason({'llm_response':{'usageMetadata':{'totalTokenCount':900}}},80,1000),'usage-threshold')
        for name in ('PreCompact','PreCompress','Stop'):
            self.assertEqual(event_reason({'hook_event_name':name}),name)
        old=transact(self.repo)
        response=subprocess.check_output([sys.executable,'handoffseal.py','hook','--repo',self.repo],
            input=b'{"used_percent":95,"transcript_path":"redacted-input"}')
        self.assertEqual(json.loads(response),{})
        self.assertEqual(old,transact(self.repo))
        row=snapshots(self.repo)[0]
        self.assertNotIn('redacted-input',str(row))
        self.assertEqual(row['reason'],'usage-threshold')

    def test_bounded_and_dirty(self):
        for i in range(13):
            transact(self.repo,trigger='Stop')
        (self.repo/'changed').touch()
        v=transact(self.repo)
        rows=snapshots(self.repo)
        self.assertEqual(len(rows),12)
        self.assertEqual(rows[0]['token'],v['token'])
        self.assertIn('DIRTY',rows[0]['body'])
