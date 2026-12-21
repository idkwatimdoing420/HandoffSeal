import json
from io import BytesIO,StringIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import integrations as m
from install import sample
from continuity import transact
import projects
import privacy_access

class Connections(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='Connection test ')
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,HANDOFFSEAL_HOME=tmp.name,HANDOFFSEAL_LOCAL_CHECK='0')
        env.start()
        self.addCleanup(env.stop)
        self.repo=sample(Path(tmp.name))

    def test_check_is_not_read_evidence(self):
        v=transact(self.repo)
        self.assertTrue(m.check_bridge(self.repo,'claude')['ok'])
        self.assertIsNone(m.connections(self.repo)['profiles']['claude']['read'])
        self.assertEqual(v,transact(self.repo))
        with self.assertRaises(ValueError):
            m.check_bridge(self.repo,'invalid')

    def test_read_is_bound_to_journal_and_profile(self):
        def request(args):
            packets=[dict(id=1,method='initialize'),dict(id=2,method='tools/call',
                params=dict(name='handoff_read',arguments=args))]
            data=''.join(json.dumps(dict(jsonrpc='2.0',**v))+'\n' for v in packets)
            m.serve(self.repo,'codex',BytesIO(data.encode()),StringIO())
        projects.register(self.repo)
        privacy_access.set_access(self.repo,'codex','read')
        request({'invalid':'no'})
        self.assertIsNone(m.connections(self.repo)['profiles']['codex']['read'])
        request({})
        observed=m.connections(self.repo)['profiles']
        self.assertEqual(observed['codex']['read']['seal'],transact(self.repo)['seal'])
        self.assertIsNone(observed['claude']['read'])
        self.assertIsNone(m.connections(sample(self.repo.parent))['profiles']['codex']['read'])

    def test_detect_without_launch(self):
        command=self.repo/('codex.exe' if os.name=='nt' else 'codex')
        command.write_text('not executable code')
        command.chmod(0o700)
        with patch.dict(os.environ,PATH=str(self.repo)),patch('subprocess.run') as run:
            self.assertEqual(m.detect('codex'),str(command))
            self.assertIsNone(m.detect('nonexistent-handoffseal-123'))
            run.assert_not_called()
