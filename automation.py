"""Local handoff snapshots, coverage checks and client lifecycle events."""
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timezone

from continuity import brief, database, require, transact
from handoffseal import digest


def coverage(view, draft=None):
    checkpoint = view['checkpoint']
    if draft is None:
        draft = checkpoint['note'] if checkpoint else ''
    mentions = set(re.findall('[a-z0-9][a-z0-9_.-]*', draft.lower()))
    mentions.update(word.rstrip('.') for word in list(mentions))
    rules = view['requirements']
    omitted = sorted(set(rules) - mentions)
    outstanding = {k:r['status'] for k,r in rules.items() if r['status'] != 'PASS'}
    return dict(omitted=omitted, outstanding=outstanding, count=len(rules))


def guidance(view):
    result = coverage(view)
    summary = []
    if not result['count']:
        summary.append('Register the permanent requirements before proceeding.')
    if view['git']['dirty']:
        summary.append('Inspect uncommitted changes before relying on evidence.')
    if result['outstanding']:
        summary.append('Check outstanding evidence for ' + ', '.join(result['outstanding']) + '.')
    if view['pending']:
        summary.append('Resume existing tasks ' + ', '.join(view['pending']) + '.')
    if result['omitted']:
        summary.append('IDs absent from the latest checkpoint note and included below — ' +
                       ', '.join(result['omitted']) + '.')
    return ' '.join(summary) or ('Review blockers before proceeding.' if view['blocked']
                                 else 'Verify permissions before starting new work.')


def save(db, view, trigger):
    # Under the journal's immediate transaction. Never advance the review or checkpoint.
    db.execute('''CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY, time TEXT, reason TEXT, token TEXT, body TEXT, checksum TEXT)''')
    last = db.execute('SELECT token FROM snapshots ORDER BY id DESC LIMIT 1').fetchone()
    if last == (view['token'],) and trigger is None:
        return
    body = brief(view)
    stamp = datetime.now(timezone.utc).isoformat()
    row = [stamp, trigger or ('checkout' if last else 'opened'), view['token'], body]
    db.execute('INSERT INTO snapshots(time, reason, token, body, checksum) VALUES(?,?,?,?,?)',
               (*row, digest(row)))
    db.execute('DELETE FROM snapshots WHERE id <= (SELECT max(id)-12 FROM snapshots)')


def snapshots(repo):
    path = database(repo)
    require(path.is_file(), 'No saved handoff at this location')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        rows = db.execute('SELECT time,reason,token,body,checksum FROM snapshots ORDER BY id DESC').fetchall()
    require(all(digest(row[:-1]) == row[-1] for row in rows), 'Damaged automatic handoff')
    return [dict(time=t,reason=r,token=k,body=b) for t,r,k,b,_ in rows]


def event_reason(payload, threshold=80, budget=None):
    require(isinstance(payload,dict), 'Expected an event object')
    event = payload.get('hook_event_name')
    if event in ('PreCompact','PreCompress','SessionEnd','Stop','StopFailure','AfterAgent'):
        return event
    used = payload.get('used_percent')
    if used is None and isinstance(payload.get('context_window'),dict):
        used = payload['context_window'].get('used_percentage')
    if used is None and budget:
        meta = (payload.get('llm_response') or {})
        require(isinstance(meta,dict), 'Invalid model response')
        counts = meta.get('usageMetadata') or {}
        require(isinstance(counts,dict), 'Invalid usage metadata')
        tokens = counts.get('totalTokenCount')
        if type(tokens) in (float,int) and tokens>=0:
            used = min(100,100*tokens/budget)
    if used is not None:
        require(type(used) in (float,int) and 0<=used<=100,'Invalid usage percentage')
        if used >= threshold:
            return 'usage-threshold'
    return None


def commands(sub):
    for name in ('snapshot','coverage','watch','hook'):
        p = sub.add_parser(name)
        p.add_argument('--repo',default='.')
        if name=='snapshot':
            p.add_argument('--previous',type=int,default=0)
        if name=='watch':
            p.add_argument('--seconds',type=int,default=60)
        if name=='hook':
            p.add_argument('--threshold',type=int,default=80)
            p.add_argument('--budget',type=int)


def run(args):
    if args.command=='snapshot':
        rows=snapshots(args.repo)
        require(0<=args.previous<len(rows),'No snapshot at that position')
        row=rows[args.previous]
        print('Historical copy',row['time'],row['reason'],'• verify current checkout before use')
        print(row['body'])
        return 0
    if args.command=='hook':
        require(0<args.threshold<=100 and (args.budget is None or args.budget>0),'Invalid threshold or budget')
        reason=event_reason(json.load(sys.stdin),args.threshold,args.budget)
        if reason:
            transact(args.repo, trigger=reason)
        print('{}')
        return 0
    if args.command=='coverage':
        result=coverage(transact(args.repo),sys.stdin.read())
        print(json.dumps(result,indent=2))
        return int(not result['count'] or bool(result['omitted'] or result['outstanding']))
    require(args.seconds>=5,'Minimum watch interval is five seconds')
    try:
        while True:
            transact(args.repo)
            time.sleep(args.seconds)
    except KeyboardInterrupt:
        return 0
