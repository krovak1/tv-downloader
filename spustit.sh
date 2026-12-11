#!/usr/bin/env bash
# TV Downloader – spouštěč pro Linux
cd "$(dirname "$(readlink -f "$0")")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
    echo "Chybí python3."; exit 1
fi

pip_install() {
    python3 -m pip install --user -U "$@" 2>/dev/null \
      || python3 -m pip install --user --break-system-packages -U "$@"
}

if ! python3 -c "import PyQt6.QtWidgets" 2>/dev/null; then
    echo "Instaluji PyQt6..."
    if command -v dnf >/dev/null 2>&1; then
        sudo dnf install -y python3-pyqt6 || pip_install PyQt6
    elif command -v apt >/dev/null 2>&1; then
        sudo apt install -y python3-pyqt6 || pip_install PyQt6
    elif command -v pacman >/dev/null 2>&1; then
        sudo pacman -S --needed --noconfirm python-pyqt6 || pip_install PyQt6
    else
        pip_install PyQt6
    fi
fi

if ! command -v yt-dlp >/dev/null 2>&1 && ! python3 -c "import yt_dlp" 2>/dev/null; then
    echo "Instaluji yt-dlp..."
    pip_install yt-dlp
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "Upozornění: chybí ffmpeg (Fedora: sudo dnf install ffmpeg | Debian/Ubuntu: sudo apt install ffmpeg)"
fi

exec python3 tv_downloader.py "$@"
