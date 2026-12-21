"""MCP transport and journal admission tests on disposable clones."""
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from continuity import bundle, transact
from install import sample
from integrations import AGENTS, client_config, invoke, serve
import projects
import privacy_access


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='MCP project ')
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, HANDOFFSEAL_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.repo = sample(Path(tmp.name))
        projects.register(self.repo)
        for agent in AGENTS: privacy_access.set_access(self.repo,agent,"read-write")

    def test_four_client_processes(self):
        packets = [
            dict(id=0, method='initialize', params=dict(protocolVersion='2025-06-18')),
            dict(method='notifications/initialized'),
            dict(id=1, method='tools/list'),
            dict(id=2, method='tools/call', params=dict(name='handoff_read')),
        ]
        data = ''.join(json.dumps(dict(jsonrpc='2.0', **p))+'\n' for p in packets).encode()
        for agent in AGENTS:
            with self.subTest(agent=agent):
                config = client_config(self.repo, agent)
                out = subprocess.check_output([config['command'], *config['args']], input=data,
                                              timeout=20, cwd=self.repo)
                init, tools, read = [json.loads(line)['result'] for line in out.splitlines()]
                self.assertEqual(init['protocolVersion'], '2025-06-18')
                self.assertEqual(len(tools['tools']), 4)
                result = json.loads(read['content'][0]['text'])
                self.assertEqual(result['agent'], agent)
                self.assertIn('Check Windows compatibility', result['handoff'])

    def test_stale_token_replay_and_scope(self):
        old = transact(self.repo)
        other = self.repo.parent/'another clone'
        subprocess.run(['git','clone','-q',str(self.repo),str(other)],check=True)
        transact(other, incoming=bundle(old['history']))
        projects.register(other)
        privacy_access.set_access(other,'claude','read-write')
        token = invoke(self.repo, 'claude', 'handoff_read', {})['token']
        args = dict(key='inspect', note='Checked log A', token=token)
        for project, agent in ((self.repo, 'codex'), (other, 'claude')):
            with self.assertRaisesRegex(ValueError, 'Stale'):
                invoke(project, agent, 'handoff_progress', args)
        update = invoke(self.repo, 'claude', 'handoff_progress', args)
        self.assertTrue(update['saved'])
        with self.assertRaisesRegex(ValueError, 'Stale'):
            invoke(self.repo, 'claude', 'handoff_progress', args)
        result = invoke(self.repo, 'claude', 'handoff_checkpoint', dict(note='Check log B', token=update['token']))
        invoke(self.repo, 'claude', 'handoff_claim', dict(note='Log B', token=result['token'],
                                                         key='windows', value='fail'))
        final = transact(self.repo)
        self.assertEqual(final['tasks']['inspect']['value'], 'progress')
        self.assertEqual(final['checkpoint']['note'], 'Check log B')
        self.assertEqual(final['history'][-1]['agent'], 'claude')
        self.assertEqual(final['requirements']['windows']['status'], 'CONFLICT')

    def test_forbidden_edits_and_notifications(self):
        old = transact(self.repo)
        args = dict(note='Check log B',token=invoke(self.repo,'codex','handoff_read',{})['token'])
        for name, fields in [('handoff_review',args), ('handoff_permission',args),
                             ('handoff_checkpoint',dict(args,agent='owner')),
                             ('handoff_checkpoint',dict(args,repo='/tmp'))]:
            with self.assertRaises(ValueError):
                invoke(self.repo,'codex',name,fields)
        raw = [dict(id=1,method='initialize'),dict(method='tools/call',
               params=dict(name='handoff_checkpoint',arguments=args)),dict(id=2,method='ping')]
        source = BytesIO(b'invalid\n'+b''.join(json.dumps(dict(jsonrpc='2.0',**p)).encode()+b'\n' for p in raw))
        sink = StringIO()
        serve(self.repo,'codex',source,sink)
        responses = [json.loads(line) for line in sink.getvalue().splitlines()]
        self.assertEqual([r['id'] for r in responses],[None,1,2])
        self.assertEqual(old,transact(self.repo))

    def test_frozen_program(self):
        with patch.object(sys,'frozen',True,create=True):
            config = client_config(self.repo,'chatgpt')
            self.assertEqual(Path(config['command']).name,'HandoffSeal-CLI.exe')
            self.assertEqual(config['args'][0],'mcp')
