"""Per-user installer and trusted project picker."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from desktop_support import APP_VERSION, desktop_lock, check_update, open_desk, RELEASES, DeskSession

FILES = ('automation.py','integrations.py','performance.py','projects.py','privacy_access.py','INTEGRATIONS.md','CODE_SIGNING.md','PRIVACY.md',
         'desktop_support.py','wintray.py','actions.py','audit.py','handoffseal.py','desk.py','continuity.py','benchmark.py',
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
                   stdout=subprocess.DEVNULL, check=True, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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
    # Use the canonical root from the start (macOS temporary folders may be aliases).
    repo = Path(tempfile.mkdtemp(prefix='sample-',dir=home)).resolve()
    for args in [('init','-q'),('-c','user.name=Demo','-c','user.email=demo@example.invalid',
                 '-c','commit.gpgsign=false','commit','--allow-empty','-qm','Synthetic example')]:
        subprocess.run(['git','-C',str(repo),*args],check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0), timeout=15)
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


def saved_samples(home):
    """Preview local journal IDs without opening projects or creating databases."""
    import sqlite3
    from contextlib import closing
    from handoffseal import digest
    home=home.resolve()
    rows = []
    for path in home.glob('sample-*'):
        if path.is_symlink() or path.resolve() != home.resolve()/path.name or not (path/'.git').is_dir():
            continue
        db = home / (digest(os.path.normcase(str(path.resolve()))) + '.sqlite3')
        count, modified, detail = -1, 0, 'Journal unavailable'
        if db.is_file() and not db.is_symlink():
            try:
                with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=0.2)) as conn:
                    last = conn.execute('SELECT id, seal FROM journal ORDER BY id DESC LIMIT 1').fetchone()
                if last and isinstance(last[0],int) and isinstance(last[1],str):
                    count, modified = last[0], db.stat().st_mtime_ns
                    detail = f'{count} entries  |  {last[1][:14]}'
            except (OSError, sqlite3.Error):
                pass
        rows.append((count,modified,path,f'{path.name}  |  {detail}'))
    return [(p,label) for _,_,p,label in sorted(rows,reverse=True)]


def preferred_project(home):
    """Offer a usable saved project without creating a journal or opening it."""
    import projects
    import sqlite3
    for row in projects.list_projects(home):
        try:
            return projects.registered_path(row['path'], home)
        except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
            continue
    for path, label in saved_samples(home):
        if not label.endswith('Journal unavailable'):
            return path
    return None


def pick(home):
    # Tk callbacks can form reference cycles. Dispose of closed picker objects on
    # their owning thread before the dashboard starts its background workers.
    import gc
    try:
        return _pick(home)
    finally:
        gc.collect()


def _pick(home):
    import projects
    import sqlite3
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root = tk.Tk()
    root.title(f'HandoffSeal {APP_VERSION}')
    root.resizable(False, False)
    chosen = []
    def open_project(path):
        if not path:
            return
        try:
            trusted = projects.register(path,home)
        except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
            hint = str(exc) if isinstance(exc,ValueError) else 'Choose a Git project root with a commit. Check folder and journal access.'
            messagebox.showerror('Cannot open project',hint,parent=root)
            return
        chosen.append(trusted)
        root.destroy()
    def select(demo=False):
        if demo:
            chosen.append('demo')
            root.destroy()
        else:
            open_project(filedialog.askdirectory(title='Choose a trusted Git project',parent=root))
    tk.Label(root,text='HandoffSeal',font=('Arial',20,'bold')).pack(padx=60,pady=(15,3))
    tk.Label(root,text=f'Version {APP_VERSION} • Ready to open').pack(pady=(0,8))
    preferred = preferred_project(home)
    if preferred:
        continue_button = tk.Button(root,text='Open HandoffSeal',font=('Arial',12,'bold'),width=32,
                                    command=lambda:open_project(preferred),default='active')
        continue_button.pack(pady=6)
        tk.Label(root,text=f'Continue: {preferred.name}',wraplength=420).pack()
        tk.Label(root,text=str(preferred),wraplength=420,fg='#555555').pack(padx=18,pady=(0,8))
    else:
        tk.Label(root,text='Choose your project below, or try a sample first.',wraplength=420).pack(padx=18,pady=6)
    tk.Button(root,text='Add your project…',width=32,command=select).pack(pady=6)
    recent = projects.list_projects(home)
    if recent:
        group = tk.LabelFrame(root,text='Recent projects',padx=8,pady=6)
        group.pack(padx=16,pady=5,fill='x')
        paths = tk.Listbox(group,width=58,height=min(5,len(recent)),exportselection=False)
        vertical = tk.Scrollbar(group,command=paths.yview)
        horizontal = tk.Scrollbar(group,orient='horizontal',command=paths.xview)
        paths.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        paths.grid(row=0,column=0,columnspan=2,sticky='ew')
        vertical.grid(row=0,column=2,sticky='ns')
        horizontal.grid(row=1,column=0,columnspan=2,sticky='ew')
        for row in recent:
            paths.insert('end',row['path'])
        paths.selection_set(0)
        def resume_recent(event=None):
            if paths.curselection():
                try:
                    path = projects.registered_path(paths.get(paths.curselection()[0]), home)
                except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
                    messagebox.showerror('Cannot resume','Check the journal and project location before opening again.',parent=root)
                    return
                open_project(path)
        def forget_recent():
            if not paths.curselection():
                return
            index = paths.curselection()[0]
            path = paths.get(index)
            if messagebox.askyesno('Forget project',f'Remove {path} from recent projects? Your files and journal will stay intact.',parent=root):
                projects.forget(path,home)
                if preferred and Path(path) == preferred:
                    continue_button.configure(state='disabled',text='Choose another project below')
                paths.delete(index)
                if paths.size():
                    paths.selection_set(min(index,paths.size()-1))
                else:
                    group.destroy()
        paths.bind('<Double-Button-1>',resume_recent)
        paths.bind('<Return>',resume_recent)
        tk.Button(group,text='Open selected project',command=resume_recent).grid(row=2,column=0,pady=4)
        tk.Button(group,text='Forget project',command=forget_recent).grid(row=2,column=1,pady=4)
    previous = saved_samples(home)
    if previous:
        tk.Label(root,text='Saved samples  •  Select a journal to resume').pack(pady=5)
        frame = tk.Frame(root)
        frame.pack(padx=18,fill='x')
        scroll = tk.Scrollbar(frame)
        scroll.pack(side='right',fill='y')
        items = tk.Listbox(frame,width=58,height=min(7,len(previous)),exportselection=False,
                           yscrollcommand=scroll.set,activestyle='dotbox')
        items.pack(side='left',fill='both',expand=True)
        scroll.config(command=items.yview)
        for path, label in previous:
            items.insert('end',label)
        items.selection_set(0)
        def resume(event=None):
            if items.curselection():
                path, label = previous[items.curselection()[0]]
                if label.endswith('Journal unavailable'):
                    messagebox.showerror('HandoffSeal', 'Journal unavailable. Check the local journal or a trusted backup before resuming.')
                    return
                open_project(path)
        items.bind('<Double-Button-1>',resume)
        items.bind('<Return>',resume)
        tk.Button(root,text='Resume selected sample',width=32,command=resume).pack(pady=6)
    tk.Button(root,text='Try a new sample',width=32,command=lambda:select(True)).pack(pady=6)
    tk.Label(root,text='Next time, open HandoffSeal Desktop from your desktop or Start menu.\nYou only need the installer when installing or updating.',wraplength=440).pack(padx=24,pady=16)
    root.mainloop()
    if not chosen:
        return None
    return projects.register(sample(home),home) if chosen[0]=='demo' else chosen[0]


def _dashboard(repo):
    import tkinter as tk
    from tkinter import messagebox
    import queue
    import threading
    import webbrowser
    import sqlite3
    switch = False
    session = DeskSession(repo)
    try:
        started = False
        try:
            session.recover()
            started = True
        except (ValueError,OSError,sqlite3.Error,subprocess.SubprocessError):
            pass  # Leave the desktop controls available for an explicit repair.
        root = tk.Tk()
        root.title(f'HandoffSeal {APP_VERSION} — {Path(repo).name}')
        tk.Label(root,text='HandoffSeal is open',font=('Arial',16,'bold')).pack(padx=48,pady=12)
        health_status = tk.Label(root,text=f'Version {APP_VERSION} • '+('Local dashboard ready' if started else 'Startup blocked. Use Repair local dashboard.'),wraplength=420)
        health_status.pack(pady=(0,8))
        tk.Label(root,text=str(repo),wraplength=380).pack()
        tk.Label(root,text='Keep HandoffSeal running to keep the desk available. Reopen the desk here if the window closes.',wraplength=420).pack(padx=18,pady=10)

        def reveal():
            root.deiconify()
            root.lift()

        def show(app_window=True):
            if repair_running:
                return
            if not session.url or not session.thread or not session.thread.is_alive():
                repair()
                return
            try:
                opened = open_desk(session.url, app_window=app_window)
            except (OSError, webbrowser.Error):
                opened = False
            if not opened:
                messagebox.showerror('HandoffSeal','Set a default web browser and try again.',parent=root)

        def stop():
            if messagebox.askyesno('HandoffSeal','Stop this dashboard? Open desk windows will disconnect.',parent=root):
                root.destroy()

        def change():
            nonlocal switch
            if messagebox.askyesno('Switch project','Disconnect this dashboard and return to the project picker? Save any unfinished form first.',parent=root):
                switch = True
                root.destroy()

        tray = None
        if os.name == 'nt':
            try:
                from wintray import Tray
                tray = Tray(root,reveal)
            except (OSError, AttributeError, RuntimeError):
                pass

        def minimize():
            if tray is not None and tray.active:
                root.withdraw()
            else:
                root.iconify()

        recovery_results = queue.Queue()
        repair_running = False
        auto_attempted = False
        repair_btn = tk.Button(root,text='Repair local dashboard',width=28)

        def repair(automatic=False):
            nonlocal repair_running
            if repair_running:
                return
            if not automatic and not messagebox.askyesno(
                    'Repair local dashboard',
                    'Restart this local desk using the existing project and journal? Old desk windows will disconnect. Check History before repeating any unconfirmed save.',
                    parent=root):
                return
            repair_running = True
            repair_btn.configure(state='disabled')
            health_status.configure(text='Checking the existing journal and restarting the local desk…')

            def recover():
                try:
                    recovery_results.put(('recovered',session.recover()))
                except (ValueError,OSError,sqlite3.Error,subprocess.SubprocessError):
                    recovery_results.put(('failed',None))

            threading.Thread(target=recover,daemon=True).start()
            root.after(120,poll_recovery)

        def poll_recovery():
            nonlocal repair_running
            try:
                result,_ = recovery_results.get_nowait()
            except queue.Empty:
                root.after(120,poll_recovery)
                return
            repair_running = False
            repair_btn.configure(state='normal')
            if result == 'recovered':
                health_status.configure(text='Local desk recovered. Use the new window; check History before repeating a save.')
                show()
            else:
                health_status.configure(text='Recovery blocked. Check the trusted project, journal and Git before trying Repair again.')

        def monitor():
            nonlocal auto_attempted
            # Automatically recover a stopped accept loop once. A live but busy
            # process is not forcibly restarted, so in-flight writes are not replayed.
            if not repair_running and session.thread and not session.thread.is_alive() and not auto_attempted:
                auto_attempted = True
                repair(automatic=True)
            root.after(2000,monitor)

        repair_btn.configure(command=repair)
        update_results = queue.Queue()
        update_btn = tk.Button(root,text='Check for updates',width=28)
        update_status = tk.Label(root,text='',wraplength=390)

        def fetch_release():
            try:
                update_results.put(check_update())
            except (OSError, ValueError, TimeoutError):
                update_results.put(None)

        def poll_release():
            try:
                result = update_results.get_nowait()
            except queue.Empty:
                root.after(120,poll_release)
                return
            update_btn.configure(state='normal')
            if result is None:
                update_status.configure(text='Update check unavailable. Try again later.')
            elif result['available']:
                update_status.configure(text=f"Version {result['version']} is available.")
                if messagebox.askyesno('Update available','Open the official release page? Nothing will be downloaded or installed automatically.',parent=root):
                    webbrowser.open(RELEASES)
            else:
                update_status.configure(text='You are up to date.')

        def updates():
            update_btn.configure(state='disabled')
            update_status.configure(text='Checking public release metadata…')
            threading.Thread(target=fetch_release,daemon=True).start()
            root.after(120,poll_release)

        update_btn.configure(command=updates)
        root.protocol('WM_DELETE_WINDOW',stop)
        tk.Button(root,text='Open HandoffSeal',font=('Arial',12,'bold'),command=show,width=28).pack(pady=6)
        tk.Button(root,text='Open in default browser',command=lambda:show(False),width=28).pack(pady=4)
        tk.Button(root,text='Minimize to tray' if tray and tray.active else 'Minimize to taskbar',
                  command=minimize,width=28).pack(pady=4)
        tk.Button(root,text='Switch project',command=change,width=28).pack(pady=4)
        repair_btn.pack(pady=4)
        update_btn.pack(pady=4)
        update_status.pack()
        tk.Button(root,text='Exit HandoffSeal',command=stop,width=28).pack(pady=10)
        try:
            if started:
                root.after(150,show)
            root.after(2000,monitor)
            root.mainloop()
        finally:
            if tray:
                tray.close()
    finally:
        session.close()
    return switch


def window(home):
    try:
        with desktop_lock(home) as acquired:
            if not acquired:
                from tkinter import messagebox
                messagebox.showinfo('HandoffSeal','HandoffSeal is already running. Open its taskbar window or notification-area icon.')
                return
            while True:
                repo = pick(home)
                if not repo or not _dashboard(repo):
                    return
    except Exception as exc:
        from tkinter import messagebox
        messagebox.showerror('HandoffSeal',str(exc))


if __name__ == '__main__':
    home = Path(os.environ.get('HANDOFFSEAL_HOME',Path.home()/'.handoffseal'))
    if '--help' in sys.argv:
        print('install.py [--no-launch] or install.py --launch [REPO]')
        sys.exit()
    if '--window' in sys.argv or (os.name != 'nt' and sys.argv[1:] == ['--launch']):
        window(home)
    elif os.name == 'nt' and sys.argv[1:] == ['--launch']:
        subprocess.Popen([sys.executable,str(HERE/'install.py'),'--window'],
                         creationflags=subprocess.CREATE_NO_WINDOW)
    elif '--launch' in sys.argv:
        repo = sys.argv[2] if len(sys.argv)>2 else pick(home)
        if repo:
            sys.exit(subprocess.call([sys.executable,str(HERE/'handoffseal.py'),'dashboard','--repo',repo]))
    else:
        path = install(home)
        if '--no-launch' not in sys.argv:
            sys.exit(subprocess.call([sys.executable,str(path/'install.py'),'--launch']))
