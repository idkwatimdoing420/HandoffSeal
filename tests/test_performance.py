import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from continuity import project
import performance


HEAD = dict(branch='main', head='a'*40, dirty=False)


def event(kind, value, month=1, agent='owner', branch='main', time=None):
    return dict(kind=kind, value=value, agent=agent, git=dict(HEAD, branch=branch),
                key='suite', note='Evidence', time=time or f'2026-{month:02d}-01T00:00:00+00:00')


def view(*events):
    return project([event('require', 'permanent'), *events], HEAD)


class Performance(unittest.TestCase):
    def setUp(self):
        self.view = view(
            event('claim', 'pass', agent='atlas', time='2026-02-01T00:30:00+01:00'),
            event('review', 'fail', 2),
            event('claim', 'pass', 2, 'atlas', 'release'),
            event('claim', 'fail', 2, 'nova', 'release'),
            event('review', 'fail', 2, branch='release'),
            event('review', 'pass', 3, branch='release'),
            event('claim', 'skip', 4, 'nova', 'test'),
            event('review', 'skip', 4, branch='test'))

    def test_monthly_scores_and_weighted_totals(self):
        report = performance.trends(self.view)
        self.assertEqual(report['months'], ['2026-01', '2026-02', '2026-04'])
        for agent, total in self.view['scores'].items():
            self.assertEqual(report['agents'][agent]['total'], dict(total, delta=None))
        atlas = report['agents']['atlas']['periods']
        self.assertEqual(atlas['2026-01']['agreement'], 0)
        self.assertEqual(atlas['2026-02']['delta'], 100)
        self.assertEqual(atlas['2026-02']['conflicts'], 1)
        self.assertEqual(atlas['2026-04']['claims'], 0)
        self.assertIsNone(atlas['2026-04']['delta'])
        nova = report['agents']['nova']['periods']
        self.assertIsNone(nova['2026-02']['delta'])
        self.assertEqual(nova['2026-04']['delta'], 100)

    def test_later_claim_invalidates_review_outside_range(self):
        data = view(event('claim', 'pass', 1, 'a'), event('review', 'pass', 1),
                    event('claim', 'fail', 3, 'b'))
        total = performance.trends(data, end='2026-01')['agents']['a']['total']
        self.assertEqual(total['reviewed'], 0)
        self.assertEqual(total['conflicts'], 1)
        self.assertIsNone(total['agreement'])

    def test_filtered_claims_use_latest_review(self):
        report = performance.trends(self.view, '2026-02', '2026-02')
        self.assertEqual(report['months'], ['2026-02'])
        self.assertEqual(report['agents']['atlas']['total']['agreement'], 100)
        self.assertIsNone(report['agents']['atlas']['periods']['2026-02']['delta'])
        self.assertEqual(performance.trends(view()), dict(agents={}, months=[]))

    def test_missing_middle_month_does_not_bridge_agent_gap(self):
        data = view(event('claim', 'pass', 1, 'a'), event('review', 'pass'),
                    event('claim', 'fail', 2, 'b', 'v2'),
                    event('claim', 'fail', 3, 'a', 'v3'), event('review', 'pass', 3, branch='v3'))
        self.assertIsNone(performance.trends(data)['agents']['a']['periods']['2026-03']['delta'])

    def test_totals_use_review_counts_across_commits(self):
        rows = []
        for month, head, outcome in [(1, 'a', 'pass'), (2, 'b', 'fail'), (2, 'c', 'fail')]:
            claim = event('claim', 'pass', month, 'agent')
            review = event('review', outcome, month)
            claim['git']['head'] = review['git']['head'] = head * 40
            rows.extend([claim, review])
        data = view(*rows)
        result = performance.trends(data)['agents']['agent']
        self.assertEqual(result['total']['agreement'], 33.3)
        self.assertEqual(result['periods']['2026-02']['delta'], -100)
        self.assertEqual(result['total'], dict(data['scores']['agent'], delta=None))

    def test_bad_range(self):
        for bounds in [('2026-03','2026-02'), ('2026-13',None), (None,'2026-2'), ('',None)]:
            with self.assertRaises(ValueError):
                performance.trends(self.view, *bounds)

    def test_compare_cli(self):
        parser = argparse.ArgumentParser()
        performance.commands(parser.add_subparsers())
        with patch.object(performance,'transact',return_value=self.view) as load:
            buf = StringIO()
            with redirect_stdout(buf):
                args = parser.parse_args(['compare','--repo','repo','--from','2026-02','--json'])
                self.assertEqual(performance.run(args), 0)
            load.assert_called_once_with('repo')
            self.assertEqual(json.loads(buf.getvalue())['months'], ['2026-02','2026-04'])
            buf = StringIO()
            with redirect_stdout(buf):
                performance.run(parser.parse_args(['compare']))
            self.assertIn('+100.0', buf.getvalue())
            self.assertIn('Unrated', buf.getvalue())
