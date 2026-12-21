"""Local desktop helpers. No network access unless the owner checks for updates."""
from contextlib import contextmanager
import json
import http.client
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import time
from urllib.request import Request, urlopen
import webbrowser

APP_VERSION = '0.3.4'
RELEASES = 'https://github.com/idkwatimdoing420/HandoffSeal/releases/latest'
RELEASE_API = 'https://api.github.com/repos/idkwatimdoing420/HandoffSeal/releases/latest'


@contextmanager
def desktop_lock(home):
    """A separate OS-backed SQLite lock; crashes release it without deleting a lock file."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / 'desktop-instance.sqlite3'
    if path.is_symlink():
        raise ValueError('Invalid desktop lock location')
    db = sqlite3.connect(path, timeout=0)
    try:
        try:
            db.execute('BEGIN EXCLUSIVE')
        except sqlite3.OperationalError as exc:
            code = getattr(exc, 'sqlite_errorcode', None)
            if code not in (getattr(sqlite3,'SQLITE_BUSY',5), getattr(sqlite3,'SQLITE_LOCKED',6)) and not (code is None and 'locked' in str(exc).lower()):
                raise
            yield False
        else:
            yield True
    finally:
        db.close()


def check_update():
    """Read only fixed public release metadata; never trust a returned download URL."""
    request = Request(RELEASE_API, headers={'Accept':'application/vnd.github+json',
                                           'User-Agent':'HandoffSeal/'+APP_VERSION})
    with urlopen(request, timeout=8) as response:
        payload = response.read(65537)
    if len(payload) > 65536:
        raise ValueError('Release metadata too large')
    metadata = json.loads(payload)
    tag = metadata.get('tag_name') if isinstance(metadata, dict) else None
    if not isinstance(tag,str) or not re.fullmatch(r'v\d{1,4}\.\d{1,4}\.\d{1,4}', tag):
        raise ValueError('Unexpected release version')
    if metadata.get('draft') or metadata.get('prerelease'):
        raise ValueError('Unexpected unpublished release')
    installed = tuple(map(int, APP_VERSION.split('.')))
    latest = tuple(map(int, tag[1:].split('.')))
    return {'version':tag[1:], 'available':latest > installed}


def open_desk(url, *, app_window=True):
    """Use a dedicated Edge app window on Windows where present; keep browser fallback."""
    if app_window and os.name == 'nt':
        for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
            folder = os.environ.get(key)
            if folder:
                edge = Path(folder)/'Microsoft'/'Edge'/'Application'/'msedge.exe'
                if edge.is_file():
                    try:
                        subprocess.Popen([str(edge), '--app='+url],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL,
                                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                        return True
                    except OSError:
                        continue
    return webbrowser.open(url)


class DeskSession:
    """Own one project-bound desk. Recovery never creates a new project or replays a write."""

    def __init__(self, repo, home=None):
        self.repo = Path(repo).resolve()
        self.home = home
        self.app = self.thread = None
        self._lock = threading.RLock()
        self.closed = False

    def healthy(self):
        with self._lock:
            if self.closed or not self.thread or not self.thread.is_alive():
                return False
            conn = http.client.HTTPConnection(self.app.host, timeout=0.75)
            try:
                conn.request('GET','/health')
                with conn.getresponse() as response:
                    return response.status == 200 and response.read(16) == b'OK'
            except (OSError, http.client.HTTPException):
                return False
            finally:
                conn.close()

    @property
    def url(self):
        with self._lock:
            return self.app.url if self.app is not None else None

    def _stop(self):
        app, thread = self.app, self.thread
        self.app = self.thread = None
        if app:
            if thread and thread.is_alive():
                app.shutdown()
                thread.join()
            app.server_close()

    def recover(self):
        from desk import server
        from continuity import transact
        from projects import registered_path
        with self._lock:
            if self.closed:
                raise ValueError('Desktop session is closed')
            self._stop()
            # Recheck the original checkout and its existing journal before a restart.
            # Never replace a missing or relocated checkout with a new database.
            trusted = registered_path(self.repo,self.home)
            if trusted != self.repo:
                raise ValueError('Project location changed')
            transact(trusted, existing_only=True)
            app = server(trusted)
            self.app = app
            self.thread = threading.Thread(target=app.serve_forever,daemon=True)
            try:
                self.thread.start()
                until = time.monotonic()+3
                while time.monotonic() < until:
                    if self.healthy():
                        return app.url
                    if not self.thread.is_alive():
                        break
                    time.sleep(0.05)
                raise OSError('Local dashboard did not become ready')
            except BaseException:
                self._stop()
                raise

    def close(self):
        with self._lock:
            self.closed = True
            self._stop()
