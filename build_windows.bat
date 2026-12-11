@echo off
REM TV Downloader - sestaveni .exe a instalatoru pro Windows
REM Potreba: Python 3, internet (stahne yt-dlp a ffmpeg), NSIS (winget install NSIS.NSIS)
setlocal enabledelayedexpansion
cd /d "%~dp0"

set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
    echo Python neni nainstalovany. https://www.python.org/
    if not defined CI pause
    exit /b 1
)

for /f "tokens=2 delims==" %%v in ('findstr /b "APP_VERSION" tv_downloader.py') do set VERSION=%%~v
set VERSION=%VERSION: =%
set VERSION=%VERSION:"=%
echo == TV Downloader %VERSION% ==

echo.
echo [1/5] Instaluji PyInstaller a PyQt6...
%PY% -m pip install -q -U pyinstaller PyQt6 || goto :err

echo [2/5] Stahuji yt-dlp.exe...
if not exist build\bin mkdir build\bin
curl -L --fail -o build\bin\yt-dlp.exe https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe || goto :err

echo [3/5] Stahuji ffmpeg...
if not exist build\bin\ffmpeg.exe (
    curl -L --fail -o build\ffmpeg.zip https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip || goto :err
    powershell -NoProfile -Command "Expand-Archive -Force 'build\ffmpeg.zip' 'build\ffmpeg'" || goto :err
    for /r build\ffmpeg %%f in (ffmpeg.exe ffprobe.exe) do if exist "%%f" copy /y "%%f" build\bin\ >nul
)
if not exist build\bin\ffmpeg.exe (
    echo ffmpeg.exe se nepodarilo ziskat.
    goto :err
)

echo [4/5] Sestavuji aplikaci (PyInstaller)...
if exist "dist\TV Downloader" rmdir /s /q "dist\TV Downloader"
%PY% -m PyInstaller --noconfirm --clean --windowed --name "TV Downloader" ^
    --icon "%CD%\packaging\icon.ico" --add-data "%CD%\weby.json;." ^
    --exclude-module yt_dlp --distpath dist --workpath build\pyi --specpath build ^
    tv_downloader.py || goto :err
copy /y build\bin\yt-dlp.exe  "dist\TV Downloader\" >nul
copy /y build\bin\ffmpeg.exe  "dist\TV Downloader\" >nul
if exist build\bin\ffprobe.exe copy /y build\bin\ffprobe.exe "dist\TV Downloader\" >nul

REM prenosna verze (zip)
powershell -NoProfile -Command "Compress-Archive -Force 'dist\TV Downloader' 'dist\TV-Downloader-%VERSION%-portable.zip'"

echo [5/5] Vytvarim instalator (NSIS)...
set MAKENSIS=
where makensis >nul 2>nul && set MAKENSIS=makensis
if not defined MAKENSIS if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set MAKENSIS="%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%ProgramFiles%\NSIS\makensis.exe" set MAKENSIS="%ProgramFiles%\NSIS\makensis.exe"
if not defined MAKENSIS (
    echo NSIS nenalezen - instalator se nevytvori. Nainstalujte: winget install NSIS.NSIS
    echo Prenosna verze je hotova: dist\TV-Downloader-%VERSION%-portable.zip
    if defined CI exit /b 1
    pause
    exit /b 0
)
%MAKENSIS% /V2 /DVERSION=%VERSION% packaging\installer.nsi || goto :err

echo.
echo Hotovo:
echo   dist\TV-Downloader-Setup-%VERSION%.exe
echo   dist\TV-Downloader-%VERSION%-portable.zip
if not defined CI pause
exit /b 0

:err
echo.
echo *** Sestaveni selhalo ***
if not defined CI pause
exit /b 1
