@echo off
REM TV Downloader - spoustec pro Windows
cd /d "%~dp0"

set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
    echo Python neni nainstalovany. Stahnete ho z https://www.python.org/
    echo Pri instalaci zaskrtnete "Add Python to PATH".
    pause
    exit /b 1
)

%PY% -c "import PyQt6.QtWidgets" >nul 2>nul
if errorlevel 1 (
    echo Instaluji PyQt6...
    %PY% -m pip install -U PyQt6
)

%PY% -c "import yt_dlp" >nul 2>nul
if errorlevel 1 (
    where yt-dlp >nul 2>nul
    if errorlevel 1 (
        echo Instaluji yt-dlp...
        %PY% -m pip install -U yt-dlp
    )
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo Upozorneni: chybi ffmpeg. Nainstalujte: winget install Gyan.FFmpeg
    timeout /t 4 >nul
)

start "" %PY%w tv_downloader.py
