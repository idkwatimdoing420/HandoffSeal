"""Local owner-side controls, separate from journal text and public release approval."""
from datetime import datetime, timezone
import json
import secrets
from pathlib import Path

import projects
from continuity import require

PROVIDERS = ('claude','chatgpt','codex','gemini')
MODES = ('deny','read','read-write')


def _project(repo):
    path = projects.registered_path(repo)
    return path, projects._key(path), projects._identity(path)


def _table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ai_sharing (
        canonical TEXT NOT NULL, identity TEXT NOT NULL, provider TEXT NOT NULL,
        mode TEXT NOT NULL, generation TEXT NOT NULL, changed TEXT NOT NULL,
        PRIMARY KEY(canonical, provider))""")


def status(repo):
    """Denied by default, including unregistered projects. No grant details leave the local UI."""
    result = dict(ai_sharing={p:'deny' for p in PROVIDERS},
                  public_publication='disabled', local_export='private')
    try:
        _, key, identity = _project(repo)
    except (ValueError, OSError):
        return result
    with projects._registry(None) as db:
        _table(db)
        for row in db.execute('SELECT provider,mode FROM ai_sharing WHERE canonical=? AND identity=?',(key,identity)):
            if row['provider'] in PROVIDERS and row['mode'] in MODES:
                result['ai_sharing'][row['provider']] = row['mode']
    return result


def set_access(repo, provider, mode):
    """Only local dashboard/CLI call this function; there is deliberately no MCP grant tool."""
    require(provider in PROVIDERS and mode in MODES, 'Unknown AI profile or sharing mode')
    _, key, identity = _project(repo)
    with projects._registry(None) as db:
        _table(db)
        db.execute('BEGIN IMMEDIATE')
        current=db.execute('SELECT identity FROM projects WHERE canonical=?',(key,)).fetchone()
        require(current is not None and current['identity']==identity,'Register the original trusted project')
        db.execute('INSERT OR REPLACE INTO ai_sharing VALUES (?,?,?,?,?,?)',
                   (key,identity,provider,mode,secrets.token_hex(32),datetime.now(timezone.utc).isoformat()))
    return status(repo)


def authorized(repo, provider, *, write=False):
    """Per-request authorization. Revocation rotates the generation and invalidates prior tokens."""
    require(provider in PROVIDERS,'Unknown AI profile')
    try:
        _,key,identity = _project(repo)
    except (ValueError,OSError) as exc:
        raise ValueError('AI sharing is denied. Register and approve the original project locally.') from exc
    with projects._registry(None) as db:
        _table(db)
        row = db.execute('SELECT mode,generation FROM ai_sharing WHERE canonical=? AND identity=? AND provider=?',
                         (key,identity,provider)).fetchone()
    require(row is not None and row['mode'] in (('read-write',) if write else ('read','read-write')),
            'AI sharing is denied for this operation. Review local Connections settings.')
    return row['generation']


def commands(sub):
    p=sub.add_parser('privacy',help='Review or change local per-project AI sharing; public publication stays disabled')
    p.add_argument('--repo',required=True,type=Path)
    p.add_argument('action',choices=('status','grant','revoke'))
    p.add_argument('--provider',choices=PROVIDERS)
    p.add_argument('--mode',choices=('read','read-write'))
    p.add_argument('--confirm-owner',action='store_true',help='Explicitly confirm the local sharing decision')


def run(args):
    if args.action=='status':
        require(not args.provider and not args.mode and not args.confirm_owner,'Status does not change sharing')
        result=status(args.repo)
    else:
        require(args.confirm_owner and args.provider,'A local owner confirmation and exact provider are required')
        require((args.action=='grant' and args.mode) or (args.action=='revoke' and not args.mode),
                'Grant requires an explicit mode; revoke does not')
        result=set_access(args.repo,args.provider,args.mode if args.action=='grant' else 'deny')
    print(json.dumps(result,indent=2))
    return 0
