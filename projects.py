"""Trusted checkout registry. Opening a picker never scans for repositories."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess

from continuity import database, require, transact
from handoffseal import git


def _home():
    return Path(os.environ.get('HANDOFFSEAL_HOME', Path.home()/'.handoffseal')).resolve()


@contextmanager
def _registry(home):
    folder = Path(home).resolve() if home is not None else _home()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder/'projects.sqlite3'
    require(not path.is_symlink(), 'Invalid project registry')
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('''CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY, canonical TEXT UNIQUE, path TEXT,
            identity TEXT, opened TEXT)''')
        yield db


def _key(path):
    # Forget must work even if a checkout is gone or has been replaced by a link.
    return os.path.normcase(os.path.abspath(os.path.expanduser(str(path))))


def _identity(path):
    marker = path/'.git'
    require(not marker.is_symlink(), 'Select the trusted original checkout')
    marker_stat = marker.stat()
    return f'{marker_stat.st_dev}/{marker_stat.st_ino}'


def _root(path):
    root = Path(git(path,'rev-parse','--show-toplevel').decode().rstrip('\r\n')).resolve()
    require(_key(root) == _key(path), 'Select the root of the Git checkout')
    return root


def register(repo, home=None):
    """Add an explicitly trusted checkout, or move it to the top of the list."""
    selected = Path(repo).expanduser()
    with _registry(home) as db:
        known = db.execute('SELECT 1 FROM projects WHERE canonical=?', (_key(selected),)).fetchone()
    path = registered_path(selected,home) if known else _root(selected.resolve())
    identity = _identity(path)
    require(not database(path).is_symlink(), 'Invalid project journal')
    transact(path)
    opened = datetime.now(timezone.utc).isoformat()
    with _registry(home) as db:
        db.execute('INSERT OR REPLACE INTO projects(canonical,path,identity,opened) VALUES (?,?,?,?)',
                   (_key(path),str(path),identity,opened))
    return str(path)


def list_projects(home=None):
    with _registry(home) as db:
        return [dict(r) for r in db.execute('SELECT path,opened FROM projects ORDER BY id DESC')]


def forget(repo, home=None):
    with _registry(home) as db:
        key = _key(repo)
        # Forgetting a checkout revokes every provider grant atomically with removal.
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_sharing'").fetchone():
            db.execute('DELETE FROM ai_sharing WHERE canonical=?',(key,))
        return db.execute('DELETE FROM projects WHERE canonical=?', (key,)).rowcount == 1


def registered_path(repo, home=None):
    with _registry(home) as db:
        row = db.execute('SELECT path,identity FROM projects WHERE canonical=?', (_key(repo),)).fetchone()
    require(row is not None, 'Project is not registered')
    path = Path(row['path'])
    require(path.resolve() == path and _identity(path) == row['identity'],
            'Project location changed. Check the folder and journal before adding it again.')
    _root(path)
    journal = database(path)
    require(journal.is_file() and not journal.is_symlink(), 'Project journal unavailable. Check your backup.')
    return path


def status(home=None, repo=None):
    rows = list_projects(home)
    if repo is not None:
        rows = [r for r in rows if _key(r['path']) == _key(repo)]
        require(rows, 'Project is not registered')
    for row in rows:
        try:
            view = transact(registered_path(row['path'], home))
            row.update(available=True, blocked=view['blocked'], pending=view['pending'],
                       blockers=view['blockers'], git=view['git'], seal=view['seal'])
        except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
            row.update(available=False, blocked=True,
                       error=str(exc) if isinstance(exc, ValueError) else 'Check folder and journal')
    return rows


def commands(sub):
    parser = sub.add_parser('projects', help='Manage trusted Git checkouts')
    actions = parser.add_subparsers(dest='operation', required=True)
    actions.add_parser('list', help='Show recent projects without opening them')
    actions.add_parser('add', help='Register a trusted Git root').add_argument('path')
    actions.add_parser('remove', help='Forget a root and preserve its journal').add_argument('path')
    actions.add_parser('status', help='Check one or all trusted projects').add_argument('path', nargs='?')


def run(args):
    if args.operation == 'list':
        result = list_projects()
    elif args.operation == 'add':
        result = dict(registered=register(args.path))
    elif args.operation == 'remove':
        require(forget(args.path), 'Project is not registered')
        result = dict(removed=args.path)
    else:
        result = status(repo=args.path)
    print(json.dumps(result, indent=2))
    return int(args.operation == 'status' and any(row['blocked'] for row in result))
