@echo off
setlocal
where py >nul 2>nul
if not errorlevel 1 (
  py -3 "%~dp0delngator.py" %*
  exit /b
)
where python >nul 2>nul
if not errorlevel 1 (
  python "%~dp0delngator.py" %*
  exit /b
)
echo DelnGator requires Python 3.11 or newer. Install it from python.org, then retry. 1>&2
exit /b 1
