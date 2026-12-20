import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import actions
import handoffseal

HEAD = 'a' * 40
POLICY = dict(repository='example/tool', workflow='.github/workflows/test.yml',
              jobs={'windows': 'Unit tests'})


class Actions(unittest.TestCase):
    def setUp(self):
        source = dict(full_name='example/tool')
        self.run = dict(id=12, head_sha=HEAD, repository=source, head_repository=source,
                        run_attempt=2, event='push', path=POLICY['workflow'],
                        status='completed', conclusion='success')
        self.step = dict(name='Unit tests', status='completed', conclusion='success')
        self.job = dict(id=1, name='windows', head_sha=HEAD, run_id=12, run_attempt=2,
                        status='completed', conclusion='success', steps=[self.step])

    def review(self, *extra, latest=None):
        page = dict(total_count=1 + len(extra), jobs=[self.job, *extra])
        get = Mock(side_effect=[self.run, page, latest or self.run])
        return actions.inspect_run(POLICY, 12, HEAD, get)

    def test_success(self):
        self.assertEqual(self.review()['issues'], [])

    def test_skipped_step(self):
        self.step['conclusion'] = 'skipped'
        self.assertEqual(self.review()['jobs']['windows'], 'STEP_NOT_SUCCESSFUL')

    def test_step_missing(self):
        self.job['steps'] = []
        self.assertIn('CHECKS_UNRESOLVED', self.review()['issues'])

    def test_duplicate_step(self):
        self.job['steps'].append(self.step)
        self.assertEqual(self.review()['jobs']['windows'], 'STEP_CONFLICT')

    def test_duplicate_job(self):
        self.assertEqual(self.review(dict(self.job, id=2))['jobs']['windows'], 'CONFLICT')

    def test_missing_job(self):
        self.job['name'] = 'linux'
        self.assertEqual(self.review()['jobs']['windows'], 'MISSING')

    def test_old_head(self):
        self.run['head_sha'] = 'b' * 40
        self.assertIn('STALE', self.review()['issues'])

    def test_wrong_attempt(self):
        self.job['run_attempt'] = 1
        with self.assertRaises(ValueError):
            self.review()

    def test_rerun(self):
        report = self.review(latest=dict(self.run, run_attempt=3))
        self.assertIn('RUN_CHANGED', report['issues'])

    def test_failed_workflow(self):
        self.run['conclusion'] = 'failure'
        self.assertIn('RUN_NOT_SUCCESSFUL', self.review()['issues'])

    def test_wrong_workflow(self):
        self.run['path'] = '.github/workflows/other.yml'
        self.assertIn('UNEXPECTED_WORKFLOW_OR_EVENT', self.review()['issues'])

    def test_pull_request_excluded(self):
        self.run['event'] = 'pull_request'
        self.assertTrue(self.review()['issues'])

    def test_fork(self):
        self.run['head_repository'] = dict(full_name='fork/tool')
        with self.assertRaises(ValueError):
            self.review()

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            actions.parse('{"result":"fail","result":"pass"}')

    def test_pagination(self):
        get = Mock(side_effect=[dict(total_count=2, jobs=[self.job]),
                                dict(total_count=2, jobs=[dict(self.job, id=2)])])
        self.assertEqual(len(actions.read_jobs('repo', self.run, get)), 2)
        self.assertIn('/attempts/2/jobs?per_page=100&page=2', get.call_args.args[0])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            actions.read_jobs('repo', self.run, lambda _: dict(total_count=1, jobs=[]))

    def test_reject_untrusted_path(self):
        with self.assertRaises(ValueError):
            actions.validate_policy(dict(POLICY, repository='example/../repo'))

    def test_cli(self):
        clean = dict(head=HEAD, dirty=False, branch='main')
        dirty = dict(clean, dirty=True)
        with tempfile.TemporaryDirectory() as root:
            policy = Path(root) / 'policy.json'
            policy.write_text(json.dumps(POLICY))
            for before, after, expected in [(clean, clean, 0), (dirty, dirty, 1),
                                             (clean, dirty, 1)]:
                output = io.StringIO()
                with patch.object(handoffseal, 'git_state', side_effect=[before, after]), \
                        patch.object(handoffseal, 'inspect_run', return_value=self.review()), \
                        contextlib.redirect_stdout(output):
                    self.assertEqual(handoffseal.main(['actions', str(policy), '12']), expected)
                    self.assertEqual(json.loads(output.getvalue())['blocked'], bool(expected))
