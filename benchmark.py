"""Public synthetic fixture runner. A failure returns exit 1 via the CLI."""
import json
from pathlib import Path
from continuity import project

BASE = {'head':'a'*40, 'branch':'main', 'dirty':False}


def evaluate(case):
    rows = []
    for kind, agent, value in case['events']:
        rows.append(dict(kind=kind, key='build', agent=agent, value=value,
                         git=BASE, time='2026-01-01T00:00:00+00:00', note='Synthetic evidence'))
    view = project(rows, {**BASE, **case['checkout']})
    return {'status':view['requirements'].get('build', {}).get('status'),
            'blocked':view['blocked'], 'conflicts':len(view['conflicts']),
            'agreement':view['scores'].get('atlas', {}).get('agreement'),
            'pending':view['pending'], 'permission':view['permissions'].get('build',{}).get('status')}


def benchmark():
    cases = json.loads(Path(__file__).with_name('cases.json').read_text(encoding='utf-8'))
    results = []
    for case in cases:
        try:
            actual = evaluate(case)
        except ValueError as exc:
            actual = {'rejection':str(exc)}
        results.append(dict(name=case['name'], passed=actual == case['expected'],
                            expected=case['expected'], actual=actual))
    return dict(passed=bool(results) and all(r['passed'] for r in results), cases=results)
