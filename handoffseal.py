"""Local, read-only Git checkpoints for AI development handoffs."""
import argparse
from audit import audit
import hashlib
import json
import subprocess
import sys
from pathlib import Path

VERSION = 1

def git(repo, *args):
    return subprocess.run(['git', '--no-optional-locks', '-C', str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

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
    args = parser.parse_args(argv)
    try:
        if args.command == 'audit':
            state = git_state(args.repo)
            report = audit(json.loads(args.evidence.read_text(encoding='utf-8-sig')), state['head'])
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
        record = json.loads(args.checkpoint.read_text(encoding='utf-8'))
        mismatches = compare(record, args.repo)
        if mismatches:
            print('NOT VERIFIED: ' + ', '.join(mismatches), file=sys.stderr)
            return 1
        print('Verified: checksum and clean Git state match.')
        print('Next step: ' + json.dumps(record['payload']['next_step'], ensure_ascii=True))
        return 0
    except (RecursionError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('HandoffSeal failed: ' + type(exc).__name__, file=sys.stderr)
        return 2

if __name__ == '__main__':
    sys.exit(main())
