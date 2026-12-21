"""CLI integration and single-project loopback dashboard."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import sqlite3
import subprocess
import webbrowser
import time
import threading
import automation
import performance
import integrations
import privacy_access

from actions import parse
from continuity import OPTIONS, brief, bundle, transact, require


def commands(sub):
    for name in ('record','resume','export','restore','dashboard','benchmark'):
        p = sub.add_parser(name)
        if name != 'benchmark':
            p.add_argument('--repo', default='.')
        if name == 'record':
            p.add_argument('kind', choices=OPTIONS)
            for field in ('key','agent','value','note'):
                p.add_argument(field)
        if name in ('export','restore'):
            p.add_argument('file', type=Path)
        if name == 'resume':
            p.add_argument('--brief', action='store_true')
        if name == 'dashboard':
            p.add_argument('--no-browser', action='store_true')


def run(args):
    cmd = args.command
    if cmd == 'benchmark':
        from benchmark import benchmark
        results = benchmark()
        print(json.dumps(results, indent=2))
        return int(not results['passed'])
    if cmd == 'dashboard':
        transact(args.repo)
        with server(args.repo) as app:
            print(app.url, flush=True)
            if not args.no_browser:
                webbrowser.open(app.url)
            try:
                app.serve_forever()
            except KeyboardInterrupt:
                pass
        return 0
    change = incoming = None
    if cmd == 'record':
        change = {k: vars(args)[k] for k in ('kind','key','agent','value','note')}
    if cmd == 'restore':
        incoming = parse(args.file.read_text(encoding='utf-8-sig'))
    view = transact(args.repo, change, incoming)
    if cmd == 'export':
        with args.file.open('x', encoding='utf-8') as stream:
            json.dump(bundle(view['history']), stream, indent=2)
    if cmd == 'resume':
        print(brief(view) if args.brief else json.dumps(view, indent=2))
        return int(view['blocked'])
    print('History seal', view['seal'])
    return 0


def server(repo):
    secret = secrets.token_hex(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, data, mime='application/json'):
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(code)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                # A disconnected browser may have already received a committed update.
                # Never replay or try sending a second response.
                pass

        def do_GET(self):
            if self.path == '/health' and self.headers.get('Host') == app.host:
                return self.send(200,b'OK','text/plain')
            files = {'/': ('desk.html','text/html; charset=utf-8'),
                     '/desk.css': ('desk.css','text/css'), '/desk.js': ('desk.js','text/javascript')}
            if self.path not in files or self.headers.get('Host') != app.host:
                return self.send(404, {})
            path, mime = files[self.path]
            self.send(200, Path(__file__).with_name(path).read_bytes(), mime)

        def do_POST(self):
            if (self.headers.get('Host') != app.host or self.headers.get('Origin') != 'http://' + app.host
                    or self.headers.get('X-Session') != secret or self.path != '/api'):
                return self.send(403, {'error':'Open the link printed by HandoffSeal'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                require(0 < size <= 16_000_000, 'Invalid size. For large bundles use CLI restore')
                data = parse(self.rfile.read(size))
                require(isinstance(data, dict), 'Expected object')
                op = data.get('op')
                if op == 'privacy-change':
                    require(set(data)=={'op','provider','mode','confirm'} and data['confirm'] is True,
                            'Confirm this specific local sharing decision')
                    return self.send(200, privacy_access.set_access(repo,data['provider'],data['mode']))
                if op == 'connections':
                    return self.send(200, integrations.connections(repo))
                if op == 'check-bridge':
                    return self.send(200, integrations.check_bridge(repo,data.get('agent')))
                if op == 'snapshots':
                    return self.send(200, automation.snapshots(repo))
                if op == 'benchmark':
                    from benchmark import benchmark
                    return self.send(200, benchmark())
                require(op in ('read','record','restore'), 'Unknown operation')
                if op != 'read':
                    field = 'entry' if op == 'record' else 'bundle'
                    require(isinstance(data.get(field), dict), 'Missing entry or bundle')
                token = data.get('token')
                require(op == 'read' or isinstance(token,str), 'Refresh before saving')
                view = transact(repo, data.get('entry') if op == 'record' else None,
                                data.get('bundle') if op == 'restore' else None, token, existing_only=True)
                configs = {key: integrations.client_config(repo,key) for key in integrations.AGENTS}
                self.send(200, dict(view, brief=brief(view), name=Path(repo).resolve().name,
                                    coverage=automation.coverage(view), trends=performance.trends(view),
                                    clients=configs, guidance=automation.guidance(view)))
            except (ValueError, OSError, RecursionError, sqlite3.Error, subprocess.CalledProcessError) as exc:
                self.send(400, {'error':str(exc) if isinstance(exc,ValueError) else 'Check the repository and journal'})

    class Dashboard(ThreadingHTTPServer):
        def __init__(self, *args):
            super().__init__(*args)
            self.next_check = time.monotonic() + 60
            self.maintenance = None

        def _snapshot(self):
            try:
                transact(repo, existing_only=True)
            except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError):
                # A transient Git lock must not stop the server. Reads still report errors.
                pass

        def service_actions(self):
            if time.monotonic() >= self.next_check:
                self.next_check = time.monotonic() + 60
                if self.maintenance is None or not self.maintenance.is_alive():
                    # Keep Git and SQLite off the HTTP accept loop. At most one periodic
                    # check per dashboard; the journal still serializes transactions.
                    self.maintenance = threading.Thread(target=self._snapshot, daemon=True)
                    self.maintenance.start()

    app = Dashboard(('127.0.0.1',0), Handler)
    app.host = '127.0.0.1:' + str(app.server_port)
    app.url = 'http://' + app.host + '/#' + secret
    return app
