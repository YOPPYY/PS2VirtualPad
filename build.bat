@echo off
chcp 65001 >nul
cd /d %~dp0

rem 使う Python を決める(py ランチャー優先)
set PY=
where py >nul 2>nul && set PY=py
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (
  echo Python が見つかりません。python.org からインストールしてください。
  pause & exit /b 1
)
echo 使用する Python:
%PY% -c "import sys;print(sys.executable)"

echo [1/3] vgamepad / pyinstaller をインストール...
%PY% -m pip install --upgrade vgamepad pyinstaller
if errorlevel 1 goto err

echo [2/3] vgamepad の読み込み確認...
%PY% -c "import vgamepad;print('vgamepad OK')"
if errorlevel 1 (
  echo vgamepad を読み込めません。ViGEmBus ドライバーのインストールを確認してください。
  goto err
)

echo [3/3] exe を作成...
%PY% -m PyInstaller --onefile --noconsole --collect-all vgamepad --name PS2VirtualPad ps2_virtual_pad.py
if errorlevel 1 goto err
echo.
echo 完了: dist\PS2VirtualPad.exe
pause
exit /b 0
:err
echo エラーが発生しました。上のメッセージを確認してください。
pause
exit /b 1
