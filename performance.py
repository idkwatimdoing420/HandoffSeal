"""Compare claims by UTC month against the latest valid evidence reviews."""
from collections import defaultdict
from datetime import datetime, timezone
import json

from continuity import require, scope, transact


def _month(timestamp):
    try:
        utc = datetime.fromisoformat(timestamp).astimezone(timezone.utc)
    except OverflowError as exc:
        raise ValueError('Claim time is outside the UTC calendar') from exc
    return utc.date().isoformat()[:7]


def _score():
    return dict(claims=0, reviewed=0, correct=0, conflicts=0, agreement=None, delta=None)


def _finish(score, previous=None):
    if score['reviewed']:
        score['agreement'] = round(100 * score['correct'] / score['reviewed'], 1)
        if previous is not None:
            score['delta'] = round(score['agreement'] - previous, 1)


def trends(view, start=None, end=None):
    """Group validated history by claim month. Date filters never hide later reviews."""
    for bound in (start, end):
        if bound is not None:
            try:
                valid = datetime.fromisoformat(bound + '-01').date().isoformat()[:7] == bound
            except ValueError:
                valid = False
            require(valid, 'Choose a calendar month in YYYY-MM format')
    require(not (start and end and start > end), 'Start month must precede or equal end month')

    # Replay the full journal in append order. A late claim invalidates the
    # review for its requirement and revision, even outside the selected range.
    outcomes, reviews = defaultdict(set), {}
    selected = []
    for row in view['history']:
        ref = scope(row['git']), row['key']
        if row['kind'] == 'review':
            reviews[ref] = row['value']
        elif row['kind'] == 'claim':
            reviews.pop(ref, None)
            outcomes[ref].add(row['value'])
            month = _month(row['time'])
            if (not start or month >= start) and (not end or month <= end):
                selected.append((month, row['agent'], ref, row['value']))

    months = sorted({entry[0] for entry in selected})
    agents = {}
    for agent in sorted({entry[1] for entry in selected}):
        agents[agent] = dict(total=_score(), periods={month: _score() for month in months})
    for month, agent, ref, value in selected:
        for score in (agents[agent]['total'], agents[agent]['periods'][month]):
            score['claims'] += 1
            score['conflicts'] += int(len(outcomes[ref]) > 1)
            if ref in reviews:
                score['reviewed'] += 1
                score['correct'] += int(reviews[ref] == value)

    for result in agents.values():
        _finish(result['total'])
        previous = None
        for score in result['periods'].values():
            _finish(score, previous)
            previous = score['agreement']
    return dict(months=months, agents=agents)


def commands(sub):
    parser = sub.add_parser('compare', help='Compare agent agreement by UTC claim month')
    parser.add_argument('--repo', default='.')
    parser.add_argument('--from', dest='start', metavar='YYYY-MM', help='First claim month, inclusive')
    parser.add_argument('--to', dest='end', metavar='YYYY-MM', help='Last claim month, inclusive')
    parser.add_argument('--json', action='store_true')


def run(args):
    report = trends(transact(args.repo), args.start, args.end)
    if args.json:
        print(json.dumps(report, indent=2))
    elif not report['agents']:
        print('No claims in the selected months.')
    else:
        print('UTC claim months scored against the latest valid reviews.')
        print('Agent\tPeriod\tClaims\tReviewed\tCorrect\tDisputed\tAgreement\tChange (pp)')
        for agent, result in report['agents'].items():
            for month, score in [*result['periods'].items(), ('Total', result['total'])]:
                rate = 'Unrated' if score['agreement'] is None else f"{score['agreement']:.1f}%"
                delta = '-' if score['delta'] is None else f"{score['delta']:+.1f}"
                print(agent, month, score['claims'], score['reviewed'], score['correct'],
                      score['conflicts'], rate, delta, sep='\t')
    return 0
