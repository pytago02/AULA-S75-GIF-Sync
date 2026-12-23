@echo off
setlocal
cd /d "%~dp0"
title AULA S75 GIF Sync

rem ---- da co moi truong ao: mo app luon (app tu cai thu vien con thieu) ----
if exist ".venv\Scripts\pythonw.exe" goto :launch

rem ---- tim Python 3.10+ ----
set "PY="
for %%C in (py python) do (
  if not defined PY (
    %%C -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PY=%%C"
  )
)
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"

if not defined PY (
  echo Chua co Python. Dang tu cai Python 3.12 bang winget...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
  ) else (
    echo Khong cai duoc Python tu dong. Hay cai Python 3.12 tu https://www.python.org roi mo lai.
    pause
    exit /b 1
  )
)

echo Dang tao moi truong ao...
"%PY%" -m venv .venv 2>nul || %PY% -m venv .venv
if not exist ".venv\Scripts\pythonw.exe" (
  echo Tao moi truong ao that bai.
  pause
  exit /b 1
)

:launch
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0
