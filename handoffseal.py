"""Local, read-only Git checkpoints for AI development handoffs."""
import argparse
import sqlite3
from audit import audit
from actions import inspect_run, parse
from http.client import HTTPException
from urllib.error import HTTPError
import hashlib
import json
import subprocess
import sys
from pathlib import Path

VERSION = 1

def git(repo, *args):
    try:
        return subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args], check=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=15).stdout
    except subprocess.TimeoutExpired as exc:
        raise OSError('Git is taking too long; check the checkout and retry') from exc

def git_state(repo):
    # Capture only committed identity and a coarse dirty flag, not file names or content.
    head = git(repo, 'rev-parse', '--verify', 'HEAD').decode().strip()
    branch = git(repo, 'rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
    dirty = bool(git(repo, 'status', '--porcelain=v1', '-z', '--untracked-files=normal', '--ignore-submodules=none'))
    return {'head': head, 'branch': branch, 'dirty': dirty}

def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=False).encode('utf-8')).hexdigest()

def checkpoint(repo, next_step):
    payload = {'version': VERSION, 'git': git_state(repo), 'next_step': next_step}
    return {'payload': payload, 'sha256': digest(payload)}

def validate(record):
    if not isinstance(record, dict) or set(record) != {'payload', 'sha256'}:
        raise ValueError('invalid checkpoint envelope')
    p = record['payload']
    if not isinstance(p, dict) or set(p) != {'version', 'git', 'next_step'}:
        raise ValueError('invalid checkpoint payload')
    g = p['git']
    if (type(p['version']) is not int or p['version'] != VERSION or
            not isinstance(p['next_step'], str) or not isinstance(g, dict) or
            set(g) != {'head', 'branch', 'dirty'} or
            not isinstance(g['head'], str) or len(g['head']) not in (40, 64) or
            any(c not in '0123456789abcdef' for c in g['head']) or
            not isinstance(g['branch'], str) or not g['branch'] or
            type(g['dirty']) is not bool):
        raise ValueError('invalid checkpoint fields')
    if record['sha256'] != digest(p):
        raise ValueError('checkpoint checksum mismatch')
    return p

def compare(record, repo):
    p = validate(record)
    current = git_state(repo)
    # A dirty tree cannot be verified from a committed SHA alone.
    mismatches = [key for key in ('head', 'branch', 'dirty') if p['git'][key] != current[key]]
    if p['git']['dirty'] or current['dirty']:
        mismatches.append('uncommitted state not verifiable')
    return mismatches

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    make = sub.add_parser('capture', help='Write a new local checkpoint')
    make.add_argument('--repo', default='.')
    make.add_argument('--next-step', required=True, help='Non-sensitive handoff note')
    make.add_argument('--output', required=True, type=Path)
    check = sub.add_parser('verify', help='Check checksum and compare Git state')
    check.add_argument('checkpoint', type=Path)
    check.add_argument('--repo', default='.')
    review = sub.add_parser('audit', help='Compare reported checks to a clean checkout')
    review.add_argument('evidence', type=Path)
    review.add_argument('--repo', default='.')
    live = sub.add_parser('actions', help='Read a public GitHub Actions push run')
    live.add_argument('policy', type=Path)
    live.add_argument('run_id', type=int)
    live.add_argument('--repo', default='.')
    import desk
    desk.commands(sub)
    import automation, integrations, performance, projects, privacy_access
    for extension in (automation, integrations, performance, projects, privacy_access):
        extension.commands(sub)
    args = parser.parse_args(argv)
    try:
        if args.command in ('snapshot','coverage','watch','hook'):
            return automation.run(args)
        if args.command in ('mcp','mcp-config'):
            return integrations.run(args)
        if args.command=='compare':
            return performance.run(args)
        if args.command=='projects':
            return projects.run(args)
        if args.command=='privacy':
            return privacy_access.run(args)
        if args.command not in ('capture','verify','audit','actions'):
            return desk.run(args)
        if args.command == 'actions':
            policy = parse(args.policy.read_text(encoding='utf-8-sig'))
            state = git_state(args.repo)
            report = inspect_run(policy, args.run_id, state['head'])
            if state['dirty']:
                report['issues'].append('DIRTY')
            if git_state(args.repo) != state:
                report['issues'].append('CHECKOUT_CHANGED')
            report['blocked'] = bool(report['issues'])
            print(json.dumps(report, indent=2))
            return int(report['blocked'])
        if args.command == 'audit':
            state = git_state(args.repo)
            report = audit(parse(args.evidence.read_text(encoding='utf-8-sig')), state['head'])
            blocked = state['dirty'] or git_state(args.repo) != state or set(report.values()) != {'PASS'}
            print(json.dumps({'git': state, 'reported': report, 'blocked': blocked}, indent=2))
            return int(blocked)
        if args.command == 'capture':
            record = checkpoint(args.repo, args.next_step)
            with args.output.open('x', encoding='utf-8') as f:
                json.dump(record, f, indent=2, ensure_ascii=False)
                f.write('\n')
            print('Checkpoint saved. Review before sharing.')
            return 0
        record = parse(args.checkpoint.read_text(encoding='utf-8'))
        mismatches = compare(record, args.repo)
        if mismatches:
            print('NOT VERIFIED: ' + ', '.join(mismatches), file=sys.stderr)
            return 1
        print('Verified: checksum and clean Git state match.')
        print('Next step: ' + json.dumps(record['payload']['next_step'], ensure_ascii=True))
        return 0
    except HTTPError as exc:
        print(f'GitHub HTTP {exc.code}. Check public access, run ID and rate limits.', file=sys.stderr)
        return 2
    except (sqlite3.Error, HTTPException, RecursionError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('HandoffSeal failed: ' + str(exc) if isinstance(exc, ValueError) else type(exc).__name__, file=sys.stderr)
        return 2

if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    sys.exit(main())
