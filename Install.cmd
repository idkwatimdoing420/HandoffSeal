@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>nul || goto missing
py -3 -c "import sys, tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if not errorlevel 1 (
  py -3 install.py %*
  goto finish
)
python -c "import sys, tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 goto missing
python install.py %*
:finish
if errorlevel 1 pause
exit /b
:missing
echo Install Git for Windows and Python 3.10 or newer with Tk, then try again.
pause
exit /b 1
