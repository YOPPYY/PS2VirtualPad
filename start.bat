@echo off
chcp 65001 >nul
cd /d %~dp0
set PY=
where py >nul 2>nul && set PY=py
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo Python が見つかりません。python.org からインストールしてください。
  pause & exit /b 1
)
%PY% -c "import vgamepad" >nul 2>nul
if errorlevel 1 (
  echo vgamepad をインストールします...
  %PY% -m pip install vgamepad
)
start "" %PY%w ps2_virtual_pad.py 2>nul || %PY% ps2_virtual_pad.py
