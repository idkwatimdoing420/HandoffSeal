"""Frozen entry point, shared by the graphical launcher and the console client."""
from pathlib import Path
import os
import shutil
import sys


def launch():
    if Path(sys.executable).stem.lower() == 'handoffseal-cli':
        from handoffseal import main
        # MCP uses UTF-8 over a pipe even on non-UTF-8 Windows installations.
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8')
        return main()

    import tkinter as tk
    from tkinter import messagebox
    from install import window
    if sys.argv[1:] == ['--check-gui']:
        root = tk.Tk()
        root.withdraw()
        root.update()
        root.destroy()
        return 0
    if not shutil.which('git'):
        messagebox.showerror('HandoffSeal', 'Install Git for Windows from https://git-scm.com/download/win and reopen HandoffSeal. Your journals are preserved.')
        return 1
    window(Path(os.environ.get('HANDOFFSEAL_HOME', Path.home()/'.handoffseal')))
    return 0


if __name__ == '__main__':
    sys.exit(launch())
