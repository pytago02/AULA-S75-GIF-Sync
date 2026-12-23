@echo off
rem Dong goi AULA S75 GIF Sync thanh file exe (thu muc dist\AulaGifSync) va file zip de phat hanh.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  python -m venv .venv || exit /b 1
)
.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller || exit /b 1
.venv\Scripts\python tools\make_icon.py || exit /b 1

for /f %%v in ('.venv\Scripts\python -c "import aula_gif; print(aula_gif.__version__)"') do set VER=%%v

.venv\Scripts\pyinstaller --noconfirm --clean --windowed ^
  --name AulaGifSync ^
  --icon assets\icon.ico ^
  --add-data "assets\icon.ico;assets" ^
  --collect-data sv_ttk ^
  --collect-all imageio_ffmpeg ^
  --collect-all playwright ^
  --collect-submodules yt_dlp ^
  --hidden-import hid ^
  main.py || exit /b 1

if exist "dist\AulaGifSync-v%VER%-win64.zip" del "dist\AulaGifSync-v%VER%-win64.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\AulaGifSync' -DestinationPath 'dist\AulaGifSync-v%VER%-win64.zip'" || exit /b 1
echo.
echo Xong: dist\AulaGifSync\AulaGifSync.exe
echo       dist\AulaGifSync-v%VER%-win64.zip
