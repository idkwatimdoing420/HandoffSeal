"""Per-user installer and trusted project picker."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FILES = ('actions.py','audit.py','handoffseal.py','desk.py','continuity.py','benchmark.py',
         'cases.json','desk.html','desk.js','desk.css','install.py','LICENSE','README.md')
HERE = Path(__file__).resolve().parent


def install(home, desktop=None):
    if sys.version_info < (3,10) or not shutil.which('git'):
        raise RuntimeError('Install Python 3.10+ and Git, then reopen this installer.')
    home.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix='app-',dir=home))
    for name in FILES:
        shutil.copyfile(HERE/name,target/name)
    subprocess.run([sys.executable, str(target/'handoffseal.py'), 'benchmark'],
                   stdout=subprocess.DEVNULL, check=True)
    if os.name == 'nt':
        if desktop is None:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as key:
                desktop = Path(os.path.expandvars(winreg.QueryValueEx(key,'Desktop')[0]))
                desktop.mkdir(parents=True, exist_ok=True)
        script = '@echo off\n"{}" "{}" --launch\nif errorlevel 1 pause\n'.format(
            sys.executable.replace('%','%%'),str(target/'install.py').replace('%','%%'))
        (desktop/'HandoffSeal.cmd').write_text(script,encoding='mbcs')
    else:
        import shlex
        launcher = home/'HandoffSeal'
        launcher.write_text('#!/bin/sh\nexec '+shlex.join([sys.executable,str(target/'install.py'),'--launch'])+' "$@"\n')
        launcher.chmod(0o700)
    print('Installed in',target,flush=True)
    return target


def sample(home):
    from continuity import bundle, git_state, transact
    from datetime import datetime, timezone
    state_time = datetime.now(timezone.utc).isoformat()
    home.mkdir(parents=True,exist_ok=True)
    repo = Path(tempfile.mkdtemp(prefix='sample-',dir=home))
    for args in [('init','-q'),('-c','user.name=Demo','-c','user.email=demo@example.invalid',
                 '-c','commit.gpgsign=false','commit','--allow-empty','-qm','Synthetic example')]:
        subprocess.run(['git','-C',str(repo),*args],check=True)
    state = git_state(repo)
    events = []
    for kind,key,agent,value,note in [
        ('require','linux','owner','permanent','Run the Linux suite'),
        ('require','windows','owner','permanent','Check Windows compatibility'),
        ('claim','linux','atlas','pass','Synthetic run A'),
        ('review','linux','owner','pass','Synthetic log A confirms success'),
        ('claim','windows','atlas','pass','Synthetic summary B says green'),
        ('claim','windows','nova','fail','Synthetic log B shows one failure'),
        ('task','inspect','nova','start','Review Windows log B'),
        ('permission','publish','owner','deny','Example only'),
        ('checkpoint','next','nova','resume','Review windows as owner with fail, then finish task inspect.')]:
        events.append(dict(kind=kind,key=key,agent=agent,value=value,note=note,
                           git=state,time=state_time))
    transact(repo,incoming=bundle(events))
    return repo


def pick(home):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.title('HandoffSeal')
    root.resizable(False, False)
    chosen = []
    def select(demo=False):
        path = 'demo' if demo else filedialog.askdirectory(title='Choose a trusted Git project')
        if path:
            chosen.append(path)
            root.destroy()
    tk.Label(root,text='HandoffSeal',font=('Arial',20,'bold')).pack(padx=60,pady=15)
    tk.Button(root,text='Open trusted Git project',width=32,command=select).pack(pady=6)
    tk.Button(root,text='Try a new sample',width=32,command=lambda:select(True)).pack(pady=6)
    tk.Label(root,text='Keep the terminal open while using the dashboard.').pack(padx=24,pady=16)
    root.mainloop()
    if not chosen:
        return None
    return sample(home) if chosen[0]=='demo' else chosen[0]


if __name__ == '__main__':
    home = Path(os.environ.get('HANDOFFSEAL_HOME',Path.home()/'.handoffseal'))
    if '--help' in sys.argv:
        print('install.py [--no-launch] or install.py --launch [REPO]')
        sys.exit()
    if '--launch' in sys.argv:
        repo = sys.argv[2] if len(sys.argv)>2 else pick(home)
        if repo:
            sys.exit(subprocess.call([sys.executable,str(HERE/'handoffseal.py'),'dashboard','--repo',repo]))
    else:
        path = install(home)
        if '--no-launch' not in sys.argv:
            sys.exit(subprocess.call([sys.executable,str(path/'install.py'),'--launch']))
