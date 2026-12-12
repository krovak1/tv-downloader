#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Stahovač – univerzální stahovač (ve stylu JDownloaderu)
Videa z iPrima, ČT, STVR a 1800+ webů (yt-dlp), přímé soubory (aria2c), hostingy
(Webshare, Google Drive, Dropbox, OneDrive, pCloud, MediaFire, Mega), torrenty
a cloudová úložiště s přihlášením (rclone). PyQt6, tmavý/světlý motiv.
"""

import json
import os
import re
import shlex
import shutil
import sys
import time
import urllib.parse

from PyQt6.QtCore import (Qt, QProcess, QProcessEnvironment, QUrl, QSize, QRectF, QPointF, QTimer,
                          QThread, pyqtSignal, QEvent)
from PyQt6.QtGui import (QAction, QActionGroup, QIcon, QPixmap, QPainter, QColor, QPalette,
                         QDesktopServices, QKeySequence, QFont, QPainterPath, QPolygonF, QPen, QBrush,
                         QLinearGradient, QFontMetrics, QCursor)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QProgressBar, QPlainTextEdit, QSplitter, QFileDialog,
    QMessageBox, QDialog, QDialogButtonBox, QStackedWidget, QFrame, QScrollArea, QMenu,
    QSizePolicy, QStyleFactory, QSpinBox, QListWidget, QListWidgetItem, QStyledItemDelegate, QStyle,
    QToolButton, QButtonGroup, QSystemTrayIcon, QToolTip, QDoubleSpinBox)

import stahovani as S
from uloziste import StorageDialog
from schranka import ClipboardWatcher

APP_NAME = "Stahovač"
APP_VERSION = "3.3"

# ------------------------------------------------------------------ cesty

FROZEN = getattr(sys, "frozen", False)          # spuštěno jako .exe (PyInstaller)
EXE_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
RES_DIR = getattr(sys, "_MEIPASS", EXE_DIR)       # přibalená data (weby.json)
EXE_EXT = ".exe" if os.name == "nt" else ""


def bundled(name):
    """Program přibalený vedle aplikace (yt-dlp, ffmpeg), jinak None."""
    for d in (EXE_DIR, os.path.join(EXE_DIR, "bin")):
        p = os.path.join(d, name + EXE_EXT)
        if os.path.isfile(p):
            return p
    return None


def find_ffmpeg():
    return bundled("ffmpeg") or shutil.which("ffmpeg")


# ------------------------------------------------------------------ konfigurace

if os.name == "nt":
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "stahovac")
else:
    CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME",
                                             os.path.join(os.path.expanduser("~"), ".config")),
                              "stahovac")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
QUEUE_PATH = os.path.join(CONFIG_DIR, "fronta.json")
LEGACY_CONFIG = os.path.join(os.path.expanduser("~"), ".prima_downloader.json")


def migrate_old_config():
    """Převezme nastavení, frontu a přihlášení z dřívějšího „TV Downloaderu“."""
    old = os.path.join(os.path.dirname(CONFIG_DIR), "tv-downloader")
    if not os.path.exists(CONFIG_DIR) and os.path.isdir(old):
        try:
            shutil.copytree(old, CONFIG_DIR)
        except Exception:
            pass


def default_outdir():
    home = os.path.expanduser("~")
    for name in ("Stažené", "Downloads", "Videa", "Videos"):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            return p
    return home


MODES = ["Video", "Jen zvuk (mp3)", "Jen zvuk (m4a)"]
QUALITIES = ["Nejlepší", "2160p", "1440p", "1080p", "720p", "576p", "480p", "360p"]
AUDIOS = ["CZ/SK dabing (jinak původní)", "Pouze CZ/SK dabing", "Všechny zvukové stopy",
          "Výchozí stopa"]
CONTAINERS = ["mkv", "mp4"]
BROWSERS = ["firefox", "chrome", "chromium", "edge", "brave", "opera", "vivaldi"]
AUTH_MODES = [("none", "Bez přihlášení"), ("password", "Jméno a heslo"),
              ("browser", "Cookies z prohlížeče"), ("file", "Soubor cookies.txt")]

# Vestavěné služby: klíč, zobrazovaný název, domény, barva odznaku, poznámka
BUILTIN = [
    ("iprima", "iPrima", ["iprima.cz"], "#E8532F",
     "iPrima vyžaduje účet (i bezplatný). Zadejte e-mail a heslo z iprima.cz."),
    ("ct", "Česká televize", ["ceskatelevize.cz", "ct24.cz", "ctdecko.cz"], "#2F6FE8",
     "iVysílání je volně dostupné, přihlášení není potřeba. "
     "Některé pořady jsou dostupné jen z ČR."),
    ("stvr", "STVR", ["stvr.sk", "rtvs.sk"], "#D7263D",
     "Archív STVR (dříve RTVS) je volně dostupný, přihlášení není potřeba. "
     "Některé pořady jsou dostupné jen ze SR."),
    ("webshare", "Webshare.cz", ["webshare.cz"], "#f39c12",
     "Bez účtu stahuje Webshare pomalu a s omezením. Přihlášení (zvlášť VIP) zrychlí "
     "stahování. Zadejte uživatelské jméno nebo e-mail a heslo z webshare.cz."),
]
SHORT = {"iprima": "iPrima", "ct": "ČT", "stvr": "STVR", "webshare": "Webshare"}
SHORT_TV = ("iprima", "ct", "stvr")
METHODS = ["Automaticky", "Video (yt-dlp)", "Soubor (přímý odkaz)"]
OTHER_KEY = "_other"

DEFAULT_OPTS = {
    "outdir": default_outdir(), "template": "%(title)s.%(ext)s",
    "mode": "Video", "quality": "Nejlepší", "audio": AUDIOS[0], "container": "mkv",
    "subs": True, "thumb": False, "meta": True, "playlist": True, "rate": "", "extra": "",
    "method": "Automaticky", "aria2": True, "connections": 8, "extract": False,
    "extract_delete": False, "seed_private": True, "seed_public": False, "seed_ratio": 1.0,
    "seed_minutes": 120,
}


def blank_account(key, name, domains):
    return {"key": key, "name": name, "domains": domains, "mode": "none",
            "user": "", "password": "", "browser": "firefox", "cookiefile": ""}


def default_config():
    accounts = []
    for key, name, domains, _c, _n in BUILTIN:
        accounts.append(blank_account(key, name, domains))
    # výchozí přihlášení iPrima ze souboru vedle programu (není v gitu)
    try:
        with open(os.path.join(EXE_DIR, "prihlaseni.json"),
                  encoding="utf-8") as f:
            login = json.load(f).get("iprima", {})
        if login.get("user"):
            accounts[0].update(mode="password", user=login["user"],
                               password=login.get("password", ""))
    except Exception:
        pass
    return {
        "theme": "dark", "show_log": False, "opts": dict(DEFAULT_OPTS),
        "parallel": 3, "auto_start": False, "watch_clipboard": True, "clip_supported": True,
        "clip_v2": True,
        "accounts": accounts, "custom": [],
        "other": blank_account(OTHER_KEY, "Ostatní weby", []),
    }


def load_config():
    migrate_old_config()
    cfg = default_config()
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        cfg["theme"] = data.get("theme", cfg["theme"])
        cfg["show_log"] = data.get("show_log", False)
        for k in ("parallel", "auto_start", "watch_clipboard", "clip_supported", "notify"):
            if k in data:
                cfg[k] = data[k]
        if not data.get("clip_v2"):
            cfg["watch_clipboard"] = True      # od verze 3.3 je sledování schránky výchozí
        cfg["opts"].update({k: v for k, v in data.get("opts", {}).items() if k in DEFAULT_OPTS})
        saved = {a.get("key"): a for a in data.get("accounts", [])}
        for acc in cfg["accounts"]:
            if acc["key"] in saved:
                acc.update({k: v for k, v in saved[acc["key"]].items()
                            if k not in ("key", "name", "domains")})
        cfg["custom"] = [dict(blank_account("", "", []), **c) for c in data.get("custom", [])]
        cfg["other"].update({k: v for k, v in data.get("other", {}).items()
                             if k not in ("key", "name", "domains")})
    except FileNotFoundError:
        # převzetí nastavení ze staré verze (Tkinter)
        try:
            with open(LEGACY_CONFIG, encoding="utf-8") as f:
                old = json.load(f)
            if old.get("user"):
                cfg["accounts"][0].update(mode="password", user=old["user"],
                                          password=old.get("password", ""))
            for k in ("outdir", "template", "container", "subs", "thumb", "meta", "rate", "extra"):
                if k in old:
                    cfg["opts"][k] = old[k]
        except Exception:
            pass
    except Exception:
        pass
    o = cfg["opts"]
    for key, allowed in (("mode", MODES), ("quality", QUALITIES), ("audio", AUDIOS),
                         ("container", CONTAINERS), ("method", METHODS)):
        if o[key] not in allowed:
            o[key] = DEFAULT_OPTS[key]
    return cfg


def save_config(cfg):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        if os.name != "nt":
            os.chmod(CONFIG_PATH, 0o600)  # obsahuje hesla
    except Exception as e:
        print("Nelze uložit nastavení:", e, file=sys.stderr)


# ------------------------------------------------------------------ yt-dlp

CS_AUDIO = ["ba[language=cs]", "ba[language=cze]", "ba[language^=cs]",
            "ba[language=sk]", "ba[language=slo]", "ba[language^=sk]"]
PROG_TEMPLATE = ("download:PROG|%(progress._percent_str)s|%(progress._speed_str)s|"
                 "%(progress._eta_str)s|%(info.title)s|"
                 "%(progress._total_bytes_str,progress._total_bytes_estimate_str)s")


def host_of(url):
    h = url.split("://", 1)[-1].split("/", 1)[0].split("@")[-1].split(":")[0].lower()
    return h[4:] if h.startswith("www.") else h


def domain_match(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def ytdlp_base():
    exe = bundled("yt-dlp") or shutil.which("yt-dlp")
    if exe:
        return [exe]
    if FROZEN:
        return None
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        return None


def auth_args(acc):
    m = acc.get("mode", "none")
    if m == "password" and acc.get("user"):
        return ["--username", acc["user"], "--password", acc.get("password", "")]
    if m == "browser" and acc.get("browser"):
        return ["--cookies-from-browser", acc["browser"]]
    if m == "file" and acc.get("cookiefile"):
        return ["--cookies", acc["cookiefile"]]
    return []


def build_args(url, o, acc):
    """Sestaví argumenty yt-dlp pro jednu položku."""
    args = ["--newline", "--no-colors", "--encoding", "utf-8",
            "--progress-template", PROG_TEMPLATE,
            "-P", o["outdir"], "-o", o["template"] or DEFAULT_OPTS["template"]]
    args.append("--yes-playlist" if o.get("playlist", True) else "--no-playlist")
    ff = bundled("ffmpeg")
    if ff:
        args += ["--ffmpeg-location", os.path.dirname(ff)]
    args += auth_args(acc)

    audio = o["audio"]
    # ČT/STVR a cizí weby často nemají jazykový štítek → "Pouze dabing" by selhalo
    if audio == "Pouze CZ/SK dabing" and acc.get("key") != "iprima":
        audio = AUDIOS[0]

    if o["mode"].startswith("Jen zvuk"):
        if audio == "Pouze CZ/SK dabing":
            fmt = "/".join(CS_AUDIO)
        elif audio == "Výchozí stopa":
            fmt = "ba/b"
        else:
            fmt = "/".join(CS_AUDIO) + "/ba/b"
        args += ["-f", fmt, "-x", "--audio-format", "mp3" if "mp3" in o["mode"] else "m4a"]
    else:
        h = None if o["quality"] == "Nejlepší" else o["quality"].rstrip("p")
        v = f"bv*[height<={h}]" if h else "bv*"
        best = f"b[height<={h}]/b" if h else "b"
        if audio == "Všechny zvukové stopy":
            fmt = f"{v}+mergeall[vcodec=none]/{v}+ba/{best}"
            args += ["--audio-multistreams"]
        elif audio == "Pouze CZ/SK dabing":
            fmt = "/".join(f"{v}+{a}" for a in CS_AUDIO)
        elif audio == "Výchozí stopa":
            fmt = f"{v}+ba/{best}"
        else:
            fmt = "/".join(f"{v}+{a}" for a in CS_AUDIO) + f"/{v}+ba/{best}"
        args += ["-f", fmt, "--merge-output-format", o["container"]]
        if o["subs"]:
            args += ["--write-subs", "--sub-langs", "cs.*,cze,sk.*,slo", "--embed-subs"]

    if o["thumb"]:
        args.append("--embed-thumbnail")
    if o["meta"]:
        args.append("--embed-metadata")
    if o["rate"].strip():
        args += ["-r", o["rate"].strip()]
    if o["extra"].strip():
        args += shlex.split(o["extra"], posix=(os.name != "nt"))
    return args + ["--", url]


def masked(cmd):
    out, hide = [], False
    for a in cmd:
        out.append("*****" if hide else a)
        hide = a == "--password"
    return " ".join(shlex.quote(a) for a in out)


def summary(o):
    if o["mode"] != "Video":
        return f"{o['mode']} · {o['audio'].split(' (')[0]}"
    s = f"{o['quality']} · {o['container']} · {o['audio'].split(' (')[0]}"
    return s + (" · titulky" if o["subs"] else "")


# ------------------------------------------------------------------ vzhled

THEMES = {
    "dark": dict(bg="#0f1115", side="#13161b", panel="#171a20", card="#1a1e25", hover="#20252e",
                 border="#272c36", text="#e8eaf0", sub="#8a92a2", accent="#5b8cff", accent2="#7a5cff",
                 ok="#34c77b", err="#ff5d5d", warn="#f0b429", sel="#1f2a42", input="#12151a",
                 dark=True),
    "light": dict(bg="#f4f5f8", side="#eceef3", panel="#ffffff", card="#ffffff", hover="#f6f8fc",
                  border="#e0e3ea", text="#151821", sub="#646b78", accent="#3a6df0", accent2="#6a4df0",
                  ok="#1e9e5a", err="#d93636", warn="#b7791f", sel="#e6edff", input="#ffffff",
                  dark=False),
}


def stylesheet(t):
    return f"""
    QWidget {{ background: {t['bg']}; color: {t['text']}; font-size: 10pt; }}
    QMainWindow::separator {{ background: {t['border']}; }}
    QFrame#sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
    QFrame#sidebar QLabel {{ background: transparent; }}
    QPushButton#nav {{ background: transparent; border: none; border-radius: 10px; text-align: left;
                       padding: 9px 12px; color: {t['sub']}; font-weight: 600; }}
    QPushButton#nav:hover {{ background: {t['hover']}; color: {t['text']}; }}
    QPushButton#nav:checked {{ background: {t['sel']}; color: {t['accent']}; }}
    QLabel#brand {{ font-size: 15pt; font-weight: 800; background: transparent; }}
    QLabel#brandsub {{ color: {t['sub']}; font-size: 8.5pt; background: transparent; }}
    QLabel#pagetitle {{ font-size: 19pt; font-weight: 800; background: transparent; }}
    QLabel#pagesub {{ color: {t['sub']}; background: transparent; }}
    QMenuBar {{ background: {t['panel']}; border-bottom: 1px solid {t['border']}; padding: 2px; }}
    QMenuBar::item {{ padding: 5px 10px; border-radius: 5px; background: transparent; }}
    QMenuBar::item:selected {{ background: {t['card']}; }}
    QMenu {{ background: {t['panel']}; border: 1px solid {t['border']}; padding: 6px; border-radius: 10px; }}
    QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {t['sel']}; }}
    QMenu::item:disabled {{ color: {t['sub']}; font-weight: 700; font-size: 8.5pt; }}
    QMenu::separator {{ height: 1px; background: {t['border']}; margin: 5px 8px; }}
    QMenu::icon {{ padding-left: 8px; }}
    QMenu::indicator {{ width: 14px; height: 14px; margin-left: 6px; border-radius: 4px;
                        border: 1px solid {t['border']}; background: {t['input']}; }}
    QMenu::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
    QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px; }}
    QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
    QFrame#addbar {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 16px; }}
    QFrame#addbar QLabel {{ background: transparent; }}
    QFrame#footer {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 14px; }}
    QFrame#footer QLabel {{ background: transparent; }}
    QLabel#title {{ font-size: 17pt; font-weight: 700; background: transparent; }}
    QLabel#subtitle {{ color: {t['sub']}; background: transparent; }}
    QLabel#section {{ color: {t['sub']}; font-size: 8.5pt; font-weight: 700; letter-spacing: 1px;
                      background: transparent; }}
    QLabel#hint {{ color: {t['sub']}; font-size: 9pt; background: transparent; }}
    QLabel#badge {{ border-radius: 10px; padding: 4px 12px; font-weight: 700; color: white; }}
    QLabel#emptytitle {{ font-size: 15pt; font-weight: 700; background: transparent; }}
    QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
        background: {t['input']}; border: 1px solid {t['border']}; border-radius: 9px;
        padding: 7px 10px; selection-background-color: {t['accent']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {t['accent']}; }}
    QLineEdit#url {{ font-size: 11.5pt; padding: 10px 6px; border: none; background: transparent; }}
    QLineEdit#search {{ border-radius: 16px; padding: 6px 12px; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {t['panel']}; border: 1px solid {t['border']};
        selection-background-color: {t['sel']}; outline: 0; padding: 4px; }}
    QComboBox#chip {{ border-radius: 15px; padding: 5px 12px; background: {t['input']}; }}
    QComboBox:disabled, QLineEdit:disabled {{ color: {t['sub']}; }}
    QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 9px;
                   padding: 8px 15px; font-weight: 600; }}
    QPushButton:hover {{ border-color: {t['accent']}; }}
    QPushButton:pressed {{ background: {t['sel']}; }}
    QPushButton:disabled {{ color: {t['sub']}; border-color: {t['border']}; }}
    QPushButton#primary {{ border: none; color: white; font-weight: 700;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
    QPushButton#primary:hover {{ background: {t['accent']}; }}
    QPushButton#primary:disabled {{ background: {t['border']}; color: {t['sub']}; }}
    QPushButton#start {{ border: none; color: white; font-weight: 700; padding: 10px 20px; border-radius: 12px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
    QPushButton#start:hover {{ background: {t['accent']}; }}
    QPushButton#start:disabled {{ background: {t['card']}; color: {t['sub']}; border: 1px solid {t['border']}; }}
    QPushButton#stop {{ border: 1px solid {t['border']}; color: {t['err']}; font-weight: 700;
                        padding: 10px 18px; border-radius: 12px; background: {t['card']}; }}
    QPushButton#stop:hover {{ border-color: {t['err']}; }}
    QPushButton#stop:disabled {{ color: {t['sub']}; }}
    QPushButton#chip {{ border-radius: 15px; padding: 5px 12px; background: {t['input']}; font-weight: 500; }}
    QPushButton#pill {{ border-radius: 15px; padding: 6px 14px; background: transparent; border: 1px solid transparent;
                        color: {t['sub']}; }}
    QPushButton#pill:hover {{ color: {t['text']}; background: {t['hover']}; }}
    QPushButton#pill:checked {{ color: {t['text']}; background: {t['card']}; border: 1px solid {t['border']}; }}
    QPushButton#flat, QToolButton#flat {{ background: transparent; border: none; padding: 6px 10px;
                                          color: {t['sub']}; border-radius: 8px; }}
    QPushButton#flat:hover, QToolButton#flat:hover {{ color: {t['text']}; background: {t['hover']}; }}
    QToolButton#flat::menu-indicator {{ image: none; }}
    QPushButton#iconbtn {{ background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 8px; }}
    QPushButton#iconbtn:hover {{ background: {t['hover']}; border-color: {t['border']}; }}
    QCheckBox {{ spacing: 9px; background: transparent; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 1px solid {t['border']};
                            background: {t['input']}; }}
    QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
    QListWidget#queue {{ background: transparent; border: none; outline: 0; }}
    QListWidget#queue::item {{ border: none; background: transparent; }}
    QListWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 12px;
                   padding: 4px; outline: 0; }}
    QListWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
    QListWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
    QListWidget::indicator {{ width: 15px; height: 15px; border-radius: 4px;
                              border: 1px solid {t['border']}; background: {t['input']}; }}
    QListWidget::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
    QTableWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 12px;
                    gridline-color: transparent; selection-background-color: {t['sel']};
                    selection-color: {t['text']}; alternate-background-color: {t['panel']}; }}
    QTableWidget::item {{ padding: 4px 6px; border: none; }}
    QHeaderView::section {{ background: {t['panel']}; color: {t['sub']}; border: none;
                            border-bottom: 1px solid {t['border']}; padding: 7px 6px;
                            font-weight: 700; font-size: 9pt; }}
    QTableCornerButton::section {{ background: {t['panel']}; border: none; }}
    QProgressBar {{ background: {t['border']}; border: none; border-radius: 3px; height: 6px;
                    text-align: center; }}
    QProgressBar::chunk {{ border-radius: 3px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
    QPlainTextEdit#log {{ font-family: "JetBrains Mono", "Consolas", "DejaVu Sans Mono", monospace;
                          font-size: 8.5pt; color: {t['sub']}; border-radius: 12px; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {t['sub']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
    QStatusBar {{ background: {t['bg']}; color: {t['sub']}; }}
    QSplitter::handle {{ background: transparent; }}
    QToolTip {{ background: {t['panel']}; color: {t['text']}; border: 1px solid {t['border']};
                padding: 6px; border-radius: 6px; }}
    QDialog {{ background: {t['bg']}; }}
    """


# ------------------------------------------------------------------ ikony (kreslené SVG, barví se podle motivu)

ICONS = {
    "download": '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "play": '<path d="M8 5l11 7-11 7z" fill="{c}"/>',
    "pause": '<path d="M9 5v14M15 5v14" stroke-width="2.6"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="2" fill="{c}"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.9-4"/><path d="M4 3v4h4"/><path d="M4 13a8 8 0 0 0 14.9 4"/>'
               '<path d="M20 21v-4h-4"/>',
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2h7.5A2.5 2.5 0 0 1 21 9.5v7a2.5 2.5 0 0 1-2.5 2.5h-13'
              'A2.5 2.5 0 0 1 3 16.5z"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/>'
            '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "cloud": '<path d="M7 19a5 5 0 0 1-.6-9.96A6.5 6.5 0 0 1 19 9.5a4.5 4.5 0 0 1-1 9.5z"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "sliders": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/>'
               '<circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
           'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "more": '<circle cx="5" cy="12" r="1.4" fill="{c}"/><circle cx="12" cy="12" r="1.4" fill="{c}"/>'
            '<circle cx="19" cy="12" r="1.4" fill="{c}"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>',
    "clipboard": '<rect x="6" y="4.5" width="12" height="16.5" rx="2"/><path d="M9 4.5h6v3H9z"/>',
    "terminal": '<path d="M5 7l4 5-4 5M12 17h7"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "file": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2.5"/><path d="M16 10.5l5-3v9l-5-3z"/>',
    "magnet": '<path d="M6 4v7a6 6 0 0 0 12 0V4"/><path d="M6 8h4M14 8h4"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "key": '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M17 6l3 3"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01" stroke-width="2.2"/>',
    "box": '<path d="M3 7.5L12 3l9 4.5v9L12 21l-9-4.5z"/><path d="M3 7.5l9 4.5 9-4.5M12 12v9"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
}
_icon_cache = {}


def icon_pixmap(name, color, size=18, width=1.9):
    """Vykreslí ikonu do QPixmap (s cache). Bez QtSvg vrací prázdný obrázek."""
    key = (name, color, size, width)
    if key in _icon_cache:
        return _icon_cache[key]
    dpr = QApplication.instance().devicePixelRatio() if QApplication.instance() else 1.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    try:
        from PyQt6.QtSvg import QSvgRenderer
        body = ICONS.get(name, ICONS["info"]).replace("{c}", color)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
               f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
        r = QSvgRenderer(svg.encode())
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r.render(p)
        p.end()
    except Exception:
        pass
    pm.setDevicePixelRatio(dpr)
    _icon_cache[key] = pm
    return pm


def icon(name, color, size=18, disabled=None):
    ic = QIcon(icon_pixmap(name, color, size))
    if disabled:
        ic.addPixmap(icon_pixmap(name, disabled, size), QIcon.Mode.Disabled)
    return ic


def app_icon(size=256):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 128, size / 128)
    path = QPainterPath()
    path.addRoundedRect(QRectF(6, 14, 116, 86), 18, 18)
    p.fillPath(path, QColor("#4f8cff"))
    p.setBrush(QColor("white"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawPolygon(QPolygonF([QPointF(52, 36), QPointF(52, 78), QPointF(86, 57)]))
    p.setBrush(QColor("#3fb950"))
    p.drawEllipse(QRectF(78, 76, 46, 46))
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPointF(90, 95), QPointF(112, 95), QPointF(101, 108)]))
    p.drawRect(QRectF(97, 84, 8, 12))
    p.end()
    return QIcon(pm)


def card():
    f = QFrame()
    f.setObjectName("card")
    return f


def section(text):
    lb = QLabel(text.upper())
    lb.setObjectName("section")
    return lb


# ------------------------------------------------------------------ dialog přihlášení

class AccountDialog(QDialog):
    def __init__(self, parent, acc, note="", custom=False):
        super().__init__(parent)
        self.acc = dict(acc)
        self.custom = custom
        self.removed = False
        self.setWindowTitle(f"Přihlášení – {acc['name'] or 'nový web'}")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        head = QLabel(acc["name"] or "Nový web")
        head.setObjectName("title")
        lay.addWidget(head)
        if note:
            n = QLabel(note)
            n.setObjectName("hint")
            n.setWordWrap(True)
            lay.addWidget(n)

        form = QFormLayout()
        form.setSpacing(8)
        if custom:
            self.e_name = QLineEdit(acc["name"])
            self.e_name.setPlaceholderText("např. YouTube")
            self.e_domains = QLineEdit(", ".join(acc["domains"]))
            self.e_domains.setPlaceholderText("např. youtube.com, youtu.be")
            name_row = QHBoxLayout()
            name_row.addWidget(self.e_name, 1)
            pick = QPushButton("Vybrat ze seznamu…")
            pick.clicked.connect(self.pick_site)
            name_row.addWidget(pick)
            form.addRow("Název:", name_row)
            form.addRow("Domény:", self.e_domains)

        self.cb_mode = QComboBox()
        for key, label in AUTH_MODES:
            self.cb_mode.addItem(label, key)
        self.cb_mode.setCurrentIndex(max(0, [k for k, _ in AUTH_MODES].index(acc.get("mode", "none"))))
        form.addRow("Způsob:", self.cb_mode)
        lay.addLayout(form)

        self.stack = QStackedWidget()
        # none
        w0 = QLabel("Stahuje se bez přihlášení.")
        w0.setObjectName("hint")
        self.stack.addWidget(w0)
        # password
        w1 = QWidget()
        f1 = QFormLayout(w1)
        f1.setContentsMargins(0, 0, 0, 0)
        self.e_user = QLineEdit(acc.get("user", ""))
        self.e_pass = QLineEdit(acc.get("password", ""))
        self.e_pass.setEchoMode(QLineEdit.EchoMode.Password)
        show = QCheckBox("Zobrazit heslo")
        show.toggled.connect(lambda s: self.e_pass.setEchoMode(
            QLineEdit.EchoMode.Normal if s else QLineEdit.EchoMode.Password))
        f1.addRow("E-mail / jméno:", self.e_user)
        f1.addRow("Heslo:", self.e_pass)
        f1.addRow("", show)
        self.stack.addWidget(w1)
        # browser
        w2 = QWidget()
        f2 = QFormLayout(w2)
        f2.setContentsMargins(0, 0, 0, 0)
        self.cb_browser = QComboBox()
        self.cb_browser.addItems(BROWSERS)
        if acc.get("browser") in BROWSERS:
            self.cb_browser.setCurrentText(acc["browser"])
        f2.addRow("Prohlížeč:", self.cb_browser)
        h2 = QLabel("Použijí se cookies z prohlížeče, ve kterém jste na webu přihlášeni.")
        h2.setObjectName("hint")
        h2.setWordWrap(True)
        f2.addRow("", h2)
        self.stack.addWidget(w2)
        # file
        w3 = QWidget()
        f3 = QHBoxLayout(w3)
        f3.setContentsMargins(0, 0, 0, 0)
        self.e_file = QLineEdit(acc.get("cookiefile", ""))
        self.e_file.setPlaceholderText("cesta k cookies.txt (formát Netscape)")
        b3 = QPushButton("Vybrat…")
        b3.clicked.connect(self.pick_file)
        f3.addWidget(self.e_file)
        f3.addWidget(b3)
        self.stack.addWidget(w3)
        lay.addWidget(self.stack)
        self.cb_mode.currentIndexChanged.connect(self.stack.setCurrentIndex)
        self.stack.setCurrentIndex(self.cb_mode.currentIndex())

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText("Uložit")
        bb.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Zrušit")
        if custom and acc.get("key"):
            rm = bb.addButton("Odebrat web", QDialogButtonBox.ButtonRole.DestructiveRole)
            rm.clicked.connect(self.remove)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def pick_site(self):
        d = SitesDialog(self.parent(), picker=True)
        if d.exec() and d.chosen:
            s = d.chosen
            self.e_name.setText(s["name"])
            self.e_domains.setText(", ".join(s["domains"]))
            if self.cb_mode.currentData() == "none":
                self.cb_mode.setCurrentIndex(1 if s["login"] else 2)

    def pick_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Soubor cookies", "", "Cookies (*.txt);;Vše (*)")
        if f:
            self.e_file.setText(f)

    def remove(self):
        if QMessageBox.question(self, "Odebrat", f"Odebrat web „{self.acc['name']}“?") == \
                QMessageBox.StandardButton.Yes:
            self.removed = True
            self.accept()

    def save(self):
        if self.custom:
            name = self.e_name.text().strip()
            doms = [host_of(d.strip()) for d in self.e_domains.text().replace(";", ",").split(",")
                    if d.strip()]
            if not name or not doms:
                QMessageBox.warning(self, "Chyba", "Vyplňte název a alespoň jednu doménu.")
                return
            self.acc.update(name=name, domains=doms, key="c_" + doms[0])
        self.acc.update(mode=self.cb_mode.currentData(), user=self.e_user.text().strip(),
                        password=self.e_pass.text(), browser=self.cb_browser.currentText(),
                        cookiefile=self.e_file.text().strip())
        if self.acc["mode"] == "password" and not self.acc["user"]:
            QMessageBox.warning(self, "Chyba", "Zadejte přihlašovací jméno.")
            return
        self.accept()


# ------------------------------------------------------------------ seznam podporovaných webů

SITES_USER = os.path.join(CONFIG_DIR, "weby.json")
SITES_BUNDLED = os.path.join(RES_DIR, "weby.json")


def load_sites():
    """Načte seznam webů – přednostně aktualizovaný v konfiguraci, jinak přibalený."""
    for path in (SITES_USER, SITES_BUNDLED):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("sites", []), data.get("yt_dlp", "?")
        except Exception:
            continue
    return [], "?"


class SitesDialog(QDialog):
    """Vyhledávatelný seznam webů podporovaných yt-dlp. V režimu picker vrací vybraný web."""

    def __init__(self, main, picker=False):
        super().__init__(main)
        self.main = main
        self.picker = picker
        self.chosen = None
        self.setWindowTitle("Podporované weby (yt-dlp)")
        self.resize(820, 620)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        head = QLabel("Podporované weby")
        head.setObjectName("title")
        lay.addWidget(head)
        self.info = QLabel()
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        row = QHBoxLayout()
        self.e_search = QLineEdit()
        self.e_search.setPlaceholderText("Hledat web nebo doménu… (např. youtube, nova, vimeo)")
        self.e_search.setClearButtonEnabled(True)
        self.e_search.textChanged.connect(self.fill)
        row.addWidget(self.e_search, 1)
        self.ch_login = QCheckBox("Jen weby s přihlášením jménem a heslem")
        self.ch_login.toggled.connect(self.fill)
        row.addWidget(self.ch_login)
        lay.addLayout(row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Web", "Domény", "Přihlášení"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 200)
        self.table.setColumnWidth(2, 190)
        self.table.doubleClicked.connect(lambda _i: self.use())
        lay.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.btn_upd = QPushButton("↻ Aktualizovat seznam z yt-dlp")
        self.btn_upd.clicked.connect(self.update_list)
        row.addWidget(self.btn_upd)
        b = QPushButton("Otevřít web")
        b.clicked.connect(self.open_site)
        row.addWidget(b)
        row.addStretch()
        b = QPushButton("Zavřít")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        self.btn_use = QPushButton("Vybrat" if picker else "Nastavit přihlášení…")
        self.btn_use.setObjectName("primary")
        self.btn_use.clicked.connect(self.use)
        row.addWidget(self.btn_use)
        lay.addLayout(row)

        self.load()
        self.e_search.setFocus()

    def load(self):
        self.sites, self.ver = load_sites()
        self.fill()

    def configured(self, site):
        for acc in self.main.cfg["accounts"] + self.main.cfg["custom"]:
            if acc.get("mode", "none") != "none" and \
                    any(domain_match(d, acc["domains"]) for d in site["domains"]):
                return True
        return False

    def fill(self, *_):
        q = self.e_search.text().strip().lower()
        only = self.ch_login.isChecked()
        rows = [s for s in self.sites
                if (not only or s["login"]) and
                (not q or q in s["name"].lower() or any(q in d for d in s["domains"]))]
        t = self.main.theme()
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            n = QTableWidgetItem(s["name"])
            n.setData(Qt.ItemDataRole.UserRole, s)
            f = n.font()
            f.setBold(True)
            n.setFont(f)
            self.table.setItem(r, 0, n)
            d = QTableWidgetItem(", ".join(s["domains"]))
            d.setForeground(QColor(t["sub"]))
            d.setToolTip("\n".join(s["domains"]))
            self.table.setItem(r, 1, d)
            if self.configured(s):
                txt, col = "✔ nastaveno", t["ok"]
            elif s["login"]:
                txt, col = "jméno a heslo", t["accent"]
            else:
                txt, col = "jen cookies", t["sub"]
            li = QTableWidgetItem(txt)
            li.setForeground(QColor(col))
            self.table.setItem(r, 2, li)
        total = len(self.sites)
        nlogin = sum(s["login"] for s in self.sites)
        self.info.setText(
            f"{total} webů podporovaných yt-dlp {self.ver}, z toho {nlogin} umí přihlášení jménem "
            f"a heslem. U ostatních lze pro přihlášení použít cookies z prohlížeče. "
            f"Zobrazeno: {len(rows)}." if total else
            "Seznam webů není k dispozici. Zkuste „Aktualizovat seznam z yt-dlp“.")
        if rows:
            self.table.selectRow(0)

    def current(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def open_site(self):
        s = self.current()
        if s:
            QDesktopServices.openUrl(QUrl("https://" + s["domains"][0]))

    def use(self):
        s = self.current()
        if not s:
            return
        if self.picker:
            self.chosen = s
            self.accept()
        else:
            self.main.login_for_site(s)
            self.fill()

    def update_list(self):
        try:
            if FROZEN or not os.path.isfile(os.path.join(EXE_DIR, "seznam_webu.py")):
                raise ImportError
            import yt_dlp  # noqa: F401
        except ImportError:
            QMessageBox.information(
                self, "Aktualizace seznamu",
                "Aktualizace seznamu potřebuje Python modul yt-dlp "
                "(pip install -U yt-dlp), který tu není k dispozici.\n\n"
                "Používá se seznam přibalený k aplikaci – aktualizuje se s novou verzí programu.")
            return
        os.makedirs(CONFIG_DIR, exist_ok=True)
        self.btn_upd.setEnabled(False)
        self.btn_upd.setText("Generuji…")
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)

        def done(code, _s):
            self.btn_upd.setEnabled(True)
            self.btn_upd.setText("↻ Aktualizovat seznam z yt-dlp")
            out = bytes(p.readAll()).decode("utf-8", "replace").strip()
            if code == 0:
                self.load()
                self.main.statusBar().showMessage(out, 6000)
            else:
                QMessageBox.warning(self, "Chyba", "Seznam se nepodařilo vygenerovat:\n\n" + out[-800:])
        p.finished.connect(done)
        self._p = p
        p.start(sys.executable, [os.path.join(EXE_DIR, "seznam_webu.py"), SITES_USER])


# ------------------------------------------------------------------ hlavní okno

class FetchLinks(QThread):
    done = pyqtSignal(list, str)

    def __init__(self, url, opener):
        super().__init__()
        self.url, self.opener = url, opener

    def run(self):
        try:
            self.done.emit(S.extract_links(self.url, self.opener), "")
        except Exception as e:
            self.done.emit([], str(e))


class LinkGrabberDialog(QDialog):
    """Odkazy ze stránky – najde na webu odkazy a nechá vybrat, které stáhnout."""
    CATS = [("Vše", None),
            ("Videa a hudba", r"\.(mp4|mkv|avi|mov|webm|m4v|ts|mp3|flac|wav|ogg|opus|m4a|aac)(\?|$)"),
            ("Archivy", r"\.(zip|rar|7z|tar|gz|tgz|bz2|xz|iso|r\d\d|\d{3})(\?|$)"),
            ("Dokumenty", r"\.(pdf|epub|mobi|docx?|xlsx?|pptx?|odt|ods|txt|csv)(\?|$)"),
            ("Obrázky", r"\.(jpe?g|png|gif|webp|svg)(\?|$)"),
            ("Programy", r"\.(exe|msi|apk|deb|rpm|appimage|dmg)(\?|$)"),
            ("Hostingy a úložiště", "HOSTER"),
            ("Videa z podporovaných webů", "MEDIA"),
            ("Torrenty", r"(\.torrent(\?|$)|^magnet:)")]

    def __init__(self, main, url=""):
        super().__init__(main)
        self.main = main
        self.links = []
        self.chosen = []
        self.setWindowTitle("Odkazy ze stránky")
        self.resize(900, 620)
        lay = QVBoxLayout(self)
        t = QLabel("Odkazy ze stránky")
        t.setObjectName("title")
        lay.addWidget(t)
        h = QLabel("Zadejte adresu webové stránky – najdu na ní všechny odkazy na soubory, "
                   "hostingy, videa a torrenty a vy vyberete, co stáhnout.")
        h.setObjectName("hint")
        h.setWordWrap(True)
        lay.addWidget(h)
        row = QHBoxLayout()
        self.e_url = QLineEdit(url)
        self.e_url.setPlaceholderText("https://…")
        self.e_url.returnPressed.connect(self.search)
        row.addWidget(self.e_url, 1)
        self.btn_search = QPushButton("Hledat odkazy")
        self.btn_search.setObjectName("primary")
        self.btn_search.clicked.connect(self.search)
        row.addWidget(self.btn_search)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.cb_cat = QComboBox()
        for name, _p in self.CATS:
            self.cb_cat.addItem(name)
        self.cb_cat.currentIndexChanged.connect(self.fill)
        row.addWidget(QLabel("Zobrazit:"))
        row.addWidget(self.cb_cat)
        self.e_filter = QLineEdit()
        self.e_filter.setPlaceholderText("Filtr textu v odkazu…")
        self.e_filter.setClearButtonEnabled(True)
        self.e_filter.textChanged.connect(self.fill)
        row.addWidget(self.e_filter, 1)
        lay.addLayout(row)
        self.lst = QListWidget()
        self.lst.itemChanged.connect(self.count)
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        for text, state in (("Vybrat vše", True), ("Zrušit výběr", False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c, s=state: self.check_all(s))
            row.addWidget(b)
        self.lbl = QLabel("")
        self.lbl.setObjectName("hint")
        row.addWidget(self.lbl, 1)
        b = QPushButton("Zavřít")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        self.btn_add = QPushButton("⬇ Přidat vybrané")
        self.btn_add.setObjectName("primary")
        self.btn_add.clicked.connect(self.take)
        row.addWidget(self.btn_add)
        lay.addLayout(row)
        if url:
            self.search()

    def search(self):
        url = self.e_url.text().strip()
        if not url.startswith(("http://", "https://")):
            return
        self.btn_search.setEnabled(False)
        self.lbl.setText("Hledám…")
        self.lst.clear()
        self.th = FetchLinks(url, self.main.opener_for(url))
        self.th.done.connect(self.found)
        self.th.start()

    def found(self, links, err):
        self.btn_search.setEnabled(True)
        if err:
            self.lbl.setText(f"✖ {err}")
            return
        self.links = links
        # předvolba: když jsou na stránce soubory/hostingy, ukázat rovnou je
        self.fill()

    def match(self, url):
        _n, pat = self.CATS[self.cb_cat.currentIndex()]
        if pat is None:
            return True
        if pat == "HOSTER":
            return S.find_hoster(url) is not None
        if pat == "MEDIA":
            return domain_match(host_of(url), self.main.media_domains)
        return re.search(pat, url, re.I) is not None

    def fill(self, *_):
        q = self.e_filter.text().strip().lower()
        self.lst.blockSignals(True)
        self.lst.clear()
        for u in self.links:
            if self.match(u) and (not q or q in u.lower()):
                label, _c = self.main.classify(u)
                it = QListWidgetItem(f"[{label}]  {urllib.parse.unquote(u)}")
                it.setData(Qt.ItemDataRole.UserRole, u)
                it.setToolTip(u)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Unchecked)
                self.lst.addItem(it)
        self.lst.blockSignals(False)
        self.count()

    def check_all(self, state):
        self.lst.blockSignals(True)
        for i in range(self.lst.count()):
            self.lst.item(i).setCheckState(Qt.CheckState.Checked if state else Qt.CheckState.Unchecked)
        self.lst.blockSignals(False)
        self.count()

    def selected(self):
        return [self.lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.lst.count())
                if self.lst.item(i).checkState() == Qt.CheckState.Checked]

    def count(self, *_):
        n = len(self.selected())
        self.lbl.setText(f"Nalezeno {len(self.links)} odkazů · zobrazeno {self.lst.count()} · vybráno {n}")
        self.btn_add.setText(f"⬇ Přidat vybrané ({n})")

    def take(self):
        self.chosen = self.selected()
        if self.chosen:
            self.accept()


def parse_speed(s):
    m = re.match(r"\s*([\d.]+)\s*([KMGT]?)i?B/s", s or "")
    if not m:
        return 0.0
    return float(m.group(1)) * {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}[m.group(2)]


ACTIVE = ("Zjišťuji…", "Stahuje", "Zpracovává", "Rozbaluje", "Hledám peery…", "Seeduje")


INDETERMINATE = ("Zjišťuji…", "Zpracovává", "Rozbaluje", "Hledám peery…")


def kind_icon(url, it, classify_label):
    if url.startswith("rclone:"):
        return "cloud"
    if url.startswith("magnet:") or url.lower().split("?")[0].endswith(".torrent") or \
            "orrent" in (it.get("kind") or ""):
        return "magnet"
    if S.find_hoster(url):
        return "box"
    if it.get("kind") == "Video":
        return "video"
    if it.get("kind") in ("Soubor",) or classify_label == "Soubor":
        return "file"
    return "video" if classify_label not in ("Soubor",) else "file"


class SpeedGraph(QWidget):
    """Malý graf celkové rychlosti za poslední minutu."""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.samples = [0.0] * 60
        self.setMinimumSize(160, 36)
        self.setMaximumHeight(42)

    def push(self, v):
        self.samples = self.samples[1:] + [v]
        self.update()

    def paintEvent(self, _e):
        t = self.main.theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        mx = max(max(self.samples), 1.0)
        step = w / (len(self.samples) - 1)
        pts = [QPointF(i * step, h - 3 - (v / mx) * (h - 8)) for i, v in enumerate(self.samples)]
        line = QPainterPath(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        area = QPainterPath(line)
        area.lineTo(w, h)
        area.lineTo(0, h)
        area.closeSubpath()
        g = QLinearGradient(0, 0, 0, h)
        c1 = QColor(t["accent"])
        c1.setAlpha(90)
        c2 = QColor(t["accent"])
        c2.setAlpha(0)
        g.setColorAt(0, c1)
        g.setColorAt(1, c2)
        p.fillPath(area, QBrush(g))
        p.setPen(QPen(QColor(t["accent"]), 1.6))
        p.drawPath(line)


class QueueDelegate(QStyledItemDelegate):
    """Vykreslí položku fronty jako kartu s ikonou, průběhem a tlačítky."""
    H = 80

    def __init__(self, main):
        super().__init__(main)
        self.main = main

    def sizeHint(self, opt, idx):
        return QSize(100, self.H)

    def geometry(self, rect):
        r = QRectF(rect).adjusted(2, 4, -8, -4)
        tile = QRectF(r.left() + 14, r.center().y() - 21, 42, 42)
        btns = []
        x = r.right() - 14
        for _i in range(3):
            btns.append(QRectF(x - 32, r.center().y() - 16, 32, 32))
            x -= 38
        return r, tile, btns

    def actions(self, it):
        st = it["status"]
        if st == "Seeduje":
            prim = ("pause", "stop", "Ukončit sdílení (seedování)")
        elif st in ACTIVE or st == "Čeká":
            prim = ("pause", "pause", "Pozastavit")
        elif st in ("Chyba", "Hotovo"):
            prim = ("retry", "refresh", "Stáhnout znovu")
        else:
            prim = ("play", "play", "Pokračovat")
        return [("remove", "x", "Odebrat"), ("folder", "folder", "Otevřít složku"), prim]

    def status_text(self, it):
        st = it["status"]
        if st == "Stahuje":
            return "Stahuje"
        return st

    def paint(self, p, opt, idx):
        it = self.main.by_id.get(idx.data(Qt.ItemDataRole.UserRole))
        if not it:
            return
        t = self.main.theme()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, tile, btns = self.geometry(opt.rect)
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        sel = bool(opt.state & QStyle.StateFlag.State_Selected)
        st = it["status"]

        card_path = QPainterPath()
        card_path.addRoundedRect(r, 14, 14)
        p.fillPath(card_path, QColor(t["sel"] if sel else (t["hover"] if hover else t["card"])))
        p.setPen(QPen(QColor(t["accent"] if sel else t["border"]), 1))
        p.drawPath(card_path)

        label, color = self.main.classify(it["url"])
        if "orrent" in (it.get("kind") or ""):
            label, color = ("Privátní" if it["kind"].startswith("Priv") else "Torrent"), "#a259ff"
        tp = QPainterPath()
        tp.addRoundedRect(tile, 12, 12)
        tc = QColor(color)
        tc.setAlpha(55 if t["dark"] else 38)
        p.fillPath(tp, tc)
        glyph = "check" if st == "Hotovo" else ("alert" if st == "Chyba" else
                                               kind_icon(it["url"], it, label))
        gcol = t["ok"] if st == "Hotovo" else (t["err"] if st == "Chyba" else color)
        if glyph not in ("check", "alert") and t["dark"]:
            gcol = QColor(color).lighter(135).name()
        pm = icon_pixmap(glyph, gcol, 22, 2.0)
        p.drawPixmap(QPointF(tile.center().x() - 11, tile.center().y() - 11), pm)

        show_btns = hover or sel
        right = (btns[2].left() - 14) if show_btns else (r.right() - 86)
        tx = tile.right() + 14
        tw = max(40.0, right - tx)

        f = QFont(opt.font)
        f.setPointSizeF(f.pointSizeF() + 0.6)
        f.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(f)
        p.setFont(f)
        p.setPen(QColor(t["text"]))
        title = it["title"] or urllib.parse.unquote(it["url"])
        top = r.top() + 13
        p.drawText(QRectF(tx, top, tw, fm.height()), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   fm.elidedText(title, Qt.TextElideMode.ElideMiddle, int(tw)))

        f2 = QFont(opt.font)
        f2.setPointSizeF(max(7.5, f2.pointSizeF() - 0.6))
        fm2 = QFontMetrics(f2)
        p.setFont(f2)
        y2 = top + fm.height() + 5
        hh = fm2.height() + 4
        x = tx
        pw = fm2.horizontalAdvance(label) + 14
        pill = QRectF(x, y2, pw, hh)
        pp = QPainterPath()
        pp.addRoundedRect(pill, hh / 2, hh / 2)
        pc = QColor(color)
        pc.setAlpha(60 if t["dark"] else 36)
        p.fillPath(pp, pc)
        p.setPen(QColor(color).lighter(150) if t["dark"] else QColor(color).darker(125))
        p.drawText(pill, int(Qt.AlignmentFlag.AlignCenter), label)
        x += pw + 9
        stt = self.status_text(it)
        p.setPen(QColor(self.main.status_color(st)))
        sw = fm2.horizontalAdvance(stt)
        p.drawText(QRectF(x, y2, sw + 2, hh), int(Qt.AlignmentFlag.AlignVCenter), stt)
        x += sw + 9
        parts = []
        if it.get("size"):
            parts.append(it["size"])
        if st == "Stahuje" and it.get("speed"):
            parts.append(it["speed"])
        if st == "Stahuje" and it.get("eta"):
            e = it["eta"]
            parts.append(("zbývá " + e) if not e.startswith("spojení") else e)
        if st == "Seeduje":
            if it.get("speed"):
                parts.append("↑ " + it["speed"])
            if it.get("eta"):
                parts.append(it["eta"])
        if st == "Hledám peery…" and it.get("eta"):
            parts.append(it["eta"])
        if st == "Chyba" and it.get("msg"):
            parts.append(it["msg"])
        if parts and right - x > 30:
            p.setPen(QColor(t["sub"]))
            p.drawText(QRectF(x, y2, right - x, hh), int(Qt.AlignmentFlag.AlignVCenter),
                       fm2.elidedText("·  " + "  ·  ".join(parts), Qt.TextElideMode.ElideRight, int(right - x)))

        bar = QRectF(tx, r.bottom() - 15, tw, 5)
        track = QPainterPath()
        track.addRoundedRect(bar, 2.5, 2.5)
        p.fillPath(track, QColor(t["border"]))
        frac = max(0.0, min(1.0, it["pct"] / 100.0))
        if st == "Hotovo":
            frac = 1.0
        if st in INDETERMINATE and frac <= 0.001 or st in ("Zpracovává",):
            phase = (time.monotonic() * 0.7) % 1.0
            seg = QRectF(bar.left() + (bar.width() * 1.25) * phase - bar.width() * 0.25, bar.top(),
                         bar.width() * 0.25, bar.height()).intersected(bar)
            if seg.width() > 0:
                sp = QPainterPath()
                sp.addRoundedRect(seg, 2.5, 2.5)
                p.fillPath(sp, QColor(t["accent"]))
        elif frac > 0:
            fill = QRectF(bar.left(), bar.top(), max(5.0, bar.width() * frac), bar.height())
            fp = QPainterPath()
            fp.addRoundedRect(fill, 2.5, 2.5)
            if st == "Hotovo":
                p.fillPath(fp, QColor(t["ok"]))
            elif st == "Chyba":
                p.fillPath(fp, QColor(t["err"]))
            elif st in ("Pozastaveno", "Zastaveno"):
                p.fillPath(fp, QColor(t["warn"]))
            else:
                g = QLinearGradient(fill.topLeft(), fill.topRight())
                g.setColorAt(0, QColor(t["accent"]))
                g.setColorAt(1, QColor(t["accent2"]))
                p.fillPath(fp, QBrush(g))

        if show_btns:
            mouse = self.main.queue.viewport().mapFromGlobal(QCursor.pos())
            for (name, ic, _tip), br in zip(self.actions(it), btns):
                bp = QPainterPath()
                bp.addRoundedRect(br, 10, 10)
                over = br.contains(QPointF(mouse))
                p.fillPath(bp, QColor(t["input"] if not over else t["border"]))
                p.setPen(QPen(QColor(t["border"]), 1))
                p.drawPath(bp)
                col = t["err"] if (name == "remove" and over) else (t["accent"] if over else t["text"])
                p.drawPixmap(QPointF(br.center().x() - 8, br.center().y() - 8), icon_pixmap(ic, col, 16, 2.0))
        else:
            fbig = QFont(opt.font)
            fbig.setPointSizeF(fbig.pointSizeF() + 2)
            fbig.setWeight(QFont.Weight.Bold)
            p.setFont(fbig)
            if st == "Hotovo":
                txt, col = "✓", t["ok"]
            elif st == "Čeká":
                txt, col = "—", t["sub"]
            elif st in INDETERMINATE and frac <= 0.001:
                txt, col = "…", t["accent"]
            else:
                txt, col = f"{it['pct']:.0f} %", self.main.status_color(st) if st != "Stahuje" else t["text"]
            p.setPen(QColor(col))
            p.drawText(QRectF(r.right() - 84, r.top(), 70, r.height()),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), txt)
        p.restore()

    def editorEvent(self, event, model, opt, idx):
        et = event.type()
        if et in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick) \
                and event.button() == Qt.MouseButton.LeftButton:
            it = self.main.by_id.get(idx.data(Qt.ItemDataRole.UserRole))
            if it:
                _r, _t, btns = self.geometry(opt.rect)
                for (name, _ic, _tip), br in zip(self.actions(it), btns):
                    if br.contains(event.position()):
                        if et == QEvent.Type.MouseButtonRelease:
                            QTimer.singleShot(0, lambda n=name, i=it["id"]: self.main.item_action(i, n))
                        return True
        return False

    def helpEvent(self, event, view, opt, idx):
        it = self.main.by_id.get(idx.data(Qt.ItemDataRole.UserRole))
        if it and event.type() == QEvent.Type.ToolTip:
            _r, _t, btns = self.geometry(opt.rect)
            for (_n, _ic, tip), br in zip(self.actions(it), btns):
                if br.contains(QPointF(event.pos())):
                    QToolTip.showText(event.globalPos(), tip, view)
                    return True
            QToolTip.showText(event.globalPos(), self.main.tooltip(it), view)
            return True
        return super().helpEvent(event, view, opt, idx)


class QueueList(QListWidget):
    files_dropped = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("queue")
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.viewport().setMouseTracking(True)

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.viewport().update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.viewport().update()


class MainWindow(QMainWindow):
    FILTERS = [("Vše", None), ("Aktivní", ACTIVE), ("Čeká", ("Čeká",)),
               ("Pozastavené", ("Pozastaveno", "Zastaveno")), ("Hotové", ("Hotovo",)), ("Chyby", ("Chyba",))]

    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.items = []
        self.by_id = {}
        self.next_id = 1
        self.tasks = {}
        self.pausing = set()
        self.running = False
        self.ok = self.err = 0
        self.clip_last = ""
        self.ignore_clip = False
        self.filter_idx = 0
        self.detect_tools()
        sites, _v = load_sites()
        doms = {d for s in sites for d in s["domains"]}
        doms.update(d for k, _n, ds, _c, _x in BUILTIN if k in SHORT_TV for d in ds)
        self.media_domains = sorted(d for d in doms if not domain_match(d, S.HOSTER_DOMAINS))

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1280, 840)
        self.setMinimumSize(1000, 640)
        self.setAcceptDrops(True)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save_queue)
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.update_summary)
        self.ui_timer.start(700)
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.animate)
        self.anim_timer.start(50)

        self.build_actions()
        self.build_ui()
        self.build_tray()
        self.apply_theme()
        self.load_opts()
        self.load_queue()
        self.clipw = ClipboardWatcher(self)
        self.clipw.changed.connect(self.on_clipboard)
        self.clipw.info.connect(self.log)
        if self.cfg.get("watch_clipboard"):
            self.clipw.start()
        self.statusBar().hide()
        if not self.tools.get("ytdlp"):
            self.log("⚠ yt-dlp nebyl nalezen – videa nepůjde stahovat (Nastavení → Nástroje).\n")
        if not find_ffmpeg():
            self.log("⚠ ffmpeg nebyl nalezen – sloučení videa se zvukem nebude fungovat.\n")
        if not self.tools.get("aria2c"):
            self.log("ℹ aria2c není nainstalovaný – soubory se stahují vestavěným stahovačem.\n")

    # ================================================================ nástroje
    def detect_tools(self):
        def find(*names):
            for n in names:
                p = bundled(n) or shutil.which(n)
                if p:
                    return p
            return None
        sz = find("7z", "7za", "7zz")
        if not sz and os.name == "nt":
            for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
                p = os.path.join(base, "7-Zip", "7z.exe")
                if base and os.path.isfile(p):
                    sz = p
        self.tools = {"ytdlp": ytdlp_base(), "aria2c": find("aria2c"), "rclone": find("rclone"),
                      "7z": sz, "megadl": find("megadl"), "ffmpeg": find_ffmpeg()}

    TOOL_ROWS = [("yt-dlp", "ytdlp", "videa z 1800+ webů", "pip install -U yt-dlp"),
                 ("ffmpeg", "ffmpeg", "slučování videa a zvuku", "dnf install ffmpeg"),
                 ("aria2c", "aria2c", "rychlé soubory a torrenty", "dnf install aria2"),
                 ("rclone", "rclone", "cloudová úložiště", "dnf install rclone"),
                 ("7-Zip", "7z", "rozbalování RAR a 7z", "dnf install 7zip"),
                 ("megatools", "megadl", "stahování z Mega", "dnf install megatools")]

    # ================================================================ akce a zkratky
    def build_actions(self):
        def act(text, fn, key=None, ic=None):
            a = QAction(text, self)
            if key:
                a.setShortcut(QKeySequence(key))
            a.triggered.connect(fn)
            self.addAction(a)
            a._icon = ic
            return a
        self.a = {
            "paste": act("Vložit odkazy ze schránky", self.add_from_clipboard, "Ctrl+Shift+V", "clipboard"),
            "grab": act("Odkazy ze stránky…", self.link_grabber, "Ctrl+G", "link"),
            "storage": act("Moje úložiště…", self.storage, "Ctrl+U", "cloud"),
            "torrent": act("Otevřít torrent soubor…", self.open_torrent, None, "magnet"),
            "folder": act("Otevřít složku se staženými", self.open_dir, "Ctrl+O", "folder"),
            "start": act("Spustit frontu", self.start_queue, "F5", "play"),
            "stop": act("Zastavit vše", self.stop_queue, "Esc", "stop"),
            "pause": act("Pozastavit vybrané", self.pause_selected, "Ctrl+P", "pause"),
            "resume": act("Pokračovat / znovu vybrané", self.requeue, "Ctrl+R", "refresh"),
            "up": act("Posunout nahoru", lambda: self.move(-1), "Ctrl+Up"),
            "down": act("Posunout dolů", lambda: self.move(1), "Ctrl+Down"),
            "remove": act("Odebrat vybrané", self.remove_selected, "Del", "x"),
            "cleardone": act("Smazat dokončené", self.clear_done, None, "check"),
            "clearall": act("Vyprázdnit frontu", self.clear_all),
            "sites": act("Podporované weby…", self.show_sites, None, "globe"),
            "ytupd": act("Aktualizovat yt-dlp", self.update_ytdlp, None, "refresh"),
            "about": act("O programu", self.about, None, "info"),
            "quit": act("Konec", self.quit_app, "Ctrl+Q"),
            "find": act("Hledat ve frontě", lambda: (self.go(0), self.e_search.setFocus()), "Ctrl+F", "search"),
        }
        self.act_log = QAction("Výpis stahování", self)
        self.act_log.setCheckable(True)
        self.act_log.setShortcut(QKeySequence("Ctrl+L"))
        self.act_log.setChecked(self.cfg.get("show_log", False))
        self.act_log.toggled.connect(self.toggle_log)
        self.addAction(self.act_log)
        self.act_clip = QAction("Sledovat schránku", self)
        self.act_clip.setCheckable(True)
        self.act_clip.setChecked(self.cfg.get("watch_clipboard", True))
        self.act_clip.toggled.connect(self.toggle_clip)
        self.addAction(self.act_clip)

    def build_more_menu(self):
        m = self.more_menu
        m.clear()
        t = self.theme()
        for key in ("paste", "grab", "storage", "torrent", "folder", None, "start", "stop", "pause", "resume",
                    None, "cleardone", "clearall", None):
            if key is None:
                m.addSeparator()
                continue
            a = self.a[key]
            if a._icon:
                a.setIcon(icon(a._icon, t["sub"], 16))
            m.addAction(a)
        lm = m.addMenu(icon("key", t["sub"], 16), "Přihlášení")
        self.m_login = lm
        self.rebuild_login_menu()
        m.addAction(self.act_clip)
        m.addAction(self.act_log)
        m.addSeparator()
        for key in ("sites", "ytupd", "about", None, "quit"):
            if key is None:
                m.addSeparator()
                continue
            a = self.a[key]
            if a._icon:
                a.setIcon(icon(a._icon, t["sub"], 16))
            m.addAction(a)

    # ================================================================ přihlášení
    def acc_state(self, acc):
        mode = acc.get("mode", "none")
        if mode == "password" and acc.get("user"):
            return acc["user"]
        if mode == "browser":
            return f"cookies z prohlížeče {acc.get('browser')}"
        if mode == "file" and acc.get("cookiefile"):
            return "soubor cookies.txt"
        return ""

    def rebuild_login_menu(self):
        m = self.m_login
        m.clear()
        for i, (key, name, _d, _c, note) in enumerate(BUILTIN):
            acc = self.cfg["accounts"][i]
            st = self.acc_state(acc)
            a = m.addAction(f"{name}" + (f"  —  {st}" if st else ""))
            a.setCheckable(True)
            a.setChecked(acc.get("mode", "none") != "none")
            a.triggered.connect(lambda _c, i=i, note=note: self.edit_builtin(i, note))
        m.addSeparator()
        for i, acc in enumerate(self.cfg["custom"]):
            st = self.acc_state(acc)
            a = m.addAction(f"{acc['name']}" + (f"  —  {st}" if st else ""))
            a.setCheckable(True)
            a.setChecked(acc.get("mode", "none") != "none")
            a.triggered.connect(lambda _c, i=i: self.edit_custom(i))
        m.addAction("Přidat web…").triggered.connect(lambda: self.edit_custom(None))
        m.addAction("Všechny ostatní weby…").triggered.connect(self.edit_other)

    def after_account_change(self):
        save_config(self.cfg)
        self.refresh_accounts()
        self.refresh_table()

    def edit_builtin(self, i, note):
        d = AccountDialog(self, self.cfg["accounts"][i], note)
        if d.exec():
            self.cfg["accounts"][i] = d.acc
            self.after_account_change()

    def show_sites(self):
        SitesDialog(self).exec()
        self.refresh_accounts()
        self.refresh_table()

    def login_for_site(self, site):
        def hit(doms):
            return any(domain_match(d, doms) for d in site["domains"])
        for i, (_k, _n, bdoms, _c, note) in enumerate(BUILTIN):
            if hit(bdoms):
                return self.edit_builtin(i, note)
        for i, acc in enumerate(self.cfg["custom"]):
            if hit(acc["domains"]):
                return self.edit_custom(i)
        acc = blank_account("", site["name"], list(site["domains"]))
        acc["mode"] = "password" if site["login"] else "browser"
        self.edit_custom(None, acc)

    def edit_custom(self, i, preset=None):
        acc = self.cfg["custom"][i] if i is not None else (preset or blank_account("", "", []))
        d = AccountDialog(self, acc, "Přihlášení pro konkrétní web. U videí se předá yt-dlp, "
                                     "u přímých souborů se použije jako HTTP přihlášení nebo cookies. "
                                     "Platí pro uvedené domény i jejich subdomény.", custom=True)
        if not d.exec():
            return
        if d.removed:
            if i is None:
                return
            del self.cfg["custom"][i]
        elif i is None:
            self.cfg["custom"].append(d.acc)
        else:
            self.cfg["custom"][i] = d.acc
        self.after_account_change()

    def edit_other(self):
        d = AccountDialog(self, self.cfg["other"],
                          "Použije se pro všechny weby, které nemají vlastní nastavení. "
                          "Doporučeno: Bez přihlášení, nebo Cookies z prohlížeče.")
        if d.exec():
            self.cfg["other"] = d.acc
            self.after_account_change()

    def account_for(self, url):
        host = host_of(url)
        for acc in self.cfg["accounts"] + self.cfg["custom"]:
            if domain_match(host, acc["domains"]):
                return acc
        return self.cfg["other"]

    def account_lookup(self, key_or_url):
        if "/" not in key_or_url and "." not in key_or_url:
            for acc in self.cfg["accounts"]:
                if acc["key"] == key_or_url:
                    return dict(acc)
            return {}
        return dict(self.account_for(key_or_url))

    def opener_for(self, url):
        acc = self.account_for(url)
        return S.make_opener(acc, acc.get("cookiefile") if acc.get("mode") == "file" else None)

    # ================================================================ UI – kostra
    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.build_sidebar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self.build_queue_page())
        self.pages.addWidget(self.build_accounts_page())
        self.pages.addWidget(self.build_settings_page())
        h.addWidget(self.pages, 1)

    def build_sidebar(self):
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(224)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 18, 14, 14)
        v.setSpacing(4)
        brand = QHBoxLayout()
        lg = QLabel()
        lg.setPixmap(app_icon().pixmap(38, 38))
        brand.addWidget(lg)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        n = QLabel(APP_NAME)
        n.setObjectName("brand")
        s = QLabel("univerzální stahovač")
        s.setObjectName("brandsub")
        bt.addWidget(n)
        bt.addWidget(s)
        brand.addLayout(bt)
        brand.addStretch()
        v.addLayout(brand)
        v.addSpacing(18)

        self.nav = []
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for i, (text, ic) in enumerate((("Stahování", "download"), ("Účty a přihlášení", "key"),
                                        ("Nastavení", "sliders"))):
            b = QPushButton("  " + text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b._icon = ic
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _c, i=i: self.go(i))
            self.nav_group.addButton(b)
            self.nav.append(b)
            v.addWidget(b)
        self.nav[0].setChecked(True)
        self.badge_active = QLabel("")
        v.addSpacing(16)
        sec = QLabel("NÁSTROJE")
        sec.setObjectName("section")
        sec.setContentsMargins(12, 0, 0, 4)
        v.addWidget(sec)
        self.tool_btns = []
        for text, ic, fn in (("Odkazy ze stránky", "link", self.link_grabber),
                             ("Moje úložiště", "cloud", self.storage),
                             ("Otevřít torrent", "magnet", self.open_torrent),
                             ("Složka se staženými", "folder", self.open_dir)):
            b = QPushButton("  " + text)
            b.setObjectName("nav")
            b._icon = ic
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(fn)
            self.tool_btns.append(b)
            v.addWidget(b)
        v.addStretch()

        self.side_status = QLabel("")
        self.side_status.setObjectName("hint")
        self.side_status.setWordWrap(True)
        self.side_status.setContentsMargins(12, 0, 0, 8)
        v.addWidget(self.side_status)
        row = QHBoxLayout()
        self.btn_theme = QPushButton()
        self.btn_theme.setObjectName("iconbtn")
        self.btn_theme.setToolTip("Přepnout světlý / tmavý motiv")
        self.btn_theme.clicked.connect(lambda: self.set_theme("light" if self.cfg["theme"] == "dark" else "dark"))
        row.addWidget(self.btn_theme)
        self.btn_more = QToolButton()
        self.btn_more.setObjectName("flat")
        self.btn_more.setToolTip("Další akce")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self)
        self.more_menu.aboutToShow.connect(self.build_more_menu)
        self.btn_more.setMenu(self.more_menu)
        self.btn_more.setIconSize(QSize(18, 18))
        row.addWidget(self.btn_more)
        row.addStretch()
        ver = QLabel(f"v{APP_VERSION}")
        ver.setObjectName("hint")
        row.addWidget(ver)
        v.addLayout(row)
        return side

    def go(self, i):
        self.pages.setCurrentIndex(i)
        self.nav[i].setChecked(True)
        if i == 1:
            self.refresh_accounts()
        if i == 2:
            self.refresh_tools()

    def page_header(self, lay, title, sub):
        t = QLabel(title)
        t.setObjectName("pagetitle")
        s = QLabel(sub)
        s.setObjectName("pagesub")
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(t)
        col.addWidget(s)
        return col, s

    # ================================================================ stránka Stahování
    def build_queue_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(26, 22, 26, 18)
        v.setSpacing(14)

        top = QHBoxLayout()
        col, self.lbl_sub = self.page_header(v, "Stahování", "")
        top.addLayout(col)
        top.addStretch()
        self.btn_stop = QPushButton("  Zastavit")
        self.btn_stop.setObjectName("stop")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_queue)
        self.btn_start = QPushButton("  Spustit frontu")
        self.btn_start.setObjectName("start")
        self.btn_start.clicked.connect(self.start_queue)
        top.addWidget(self.btn_stop)
        top.addWidget(self.btn_start)
        v.addLayout(top)

        # přidání odkazu
        add = QFrame()
        add.setObjectName("addbar")
        av = QVBoxLayout(add)
        av.setContentsMargins(14, 10, 12, 12)
        av.setSpacing(8)
        r1 = QHBoxLayout()
        r1.setSpacing(10)
        self.add_icon = QLabel()
        r1.addWidget(self.add_icon)
        self.e_url = QLineEdit()
        self.e_url.setObjectName("url")
        self.e_url.setPlaceholderText("Vložte odkaz – video, soubor, hosting nebo magnet…  (víc odkazů oddělte mezerou)")
        self.e_url.returnPressed.connect(self.add_from_entry)
        self.e_url.textChanged.connect(self.update_badge)
        r1.addWidget(self.e_url, 1)
        self.badge = QLabel("")
        self.badge.setObjectName("badge")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        r1.addWidget(self.badge)
        self.btn_paste = QPushButton()
        self.btn_paste.setObjectName("iconbtn")
        self.btn_paste.setToolTip("Vložit ze schránky (Ctrl+Shift+V)")
        self.btn_paste.clicked.connect(self.add_from_clipboard)
        r1.addWidget(self.btn_paste)
        self.btn_add = QPushButton("  Přidat")
        self.btn_add.setObjectName("primary")
        self.btn_add.clicked.connect(self.add_from_entry)
        r1.addWidget(self.btn_add)
        av.addLayout(r1)
        r2 = QHBoxLayout()
        r2.setSpacing(8)

        def chip(items, tip):
            cb = QComboBox()
            cb.setObjectName("chip")
            cb.addItems(items)
            cb.setToolTip(tip)
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            r2.addWidget(cb)
            return cb
        self.cb_method = chip(METHODS, "Jak stahovat – Automaticky pozná video, soubor, hosting i torrent")
        self.cb_mode = chip(MODES, "Video, nebo jen zvuk")
        self.cb_quality = chip(QUALITIES, "Maximální kvalita videa")
        self.btn_dir = QPushButton()
        self.btn_dir.setObjectName("chip")
        self.btn_dir.setToolTip("Složka pro stahování")
        self.btn_dir.clicked.connect(self.pick_dir)
        r2.addWidget(self.btn_dir)
        r2.addStretch()
        hint = QLabel("nebo přetáhněte odkaz či .torrent do okna")
        hint.setObjectName("hint")
        r2.addWidget(hint)
        av.addLayout(r2)
        v.addWidget(add)
        self.cb_mode.currentTextChanged.connect(self.update_mode)

        # filtry + hledání
        fr = QHBoxLayout()
        fr.setSpacing(4)
        self.filter_btns = []
        fg = QButtonGroup(self)
        fg.setExclusive(True)
        for i, (name, _st) in enumerate(self.FILTERS):
            b = QPushButton(name)
            b.setObjectName("pill")
            b.setCheckable(True)
            b.clicked.connect(lambda _c, i=i: self.set_filter(i))
            fg.addButton(b)
            self.filter_btns.append(b)
            fr.addWidget(b)
        self.filter_btns[0].setChecked(True)
        fr.addStretch()
        self.e_search = QLineEdit()
        self.e_search.setObjectName("search")
        self.e_search.setPlaceholderText("Hledat ve frontě…")
        self.e_search.setClearButtonEnabled(True)
        self.e_search.setFixedWidth(240)
        self.e_search.textChanged.connect(lambda _t: self.apply_filter())
        fr.addWidget(self.e_search)
        v.addLayout(fr)

        # seznam / prázdný stav
        self.qstack = QStackedWidget()
        self.queue = QueueList()
        self.queue.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.delegate = QueueDelegate(self)
        self.queue.setItemDelegate(self.delegate)
        self.queue.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.queue.customContextMenuRequested.connect(self.table_menu)
        self.queue.itemDoubleClicked.connect(self.on_double)
        self.qstack.addWidget(self.queue)
        self.qstack.addWidget(self.build_empty())
        v.addWidget(self.qstack, 1)

        # patička
        foot = QFrame()
        foot.setObjectName("footer")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(16, 10, 12, 10)
        fl.setSpacing(16)
        info = QVBoxLayout()
        info.setSpacing(5)
        self.lbl_now = QLabel("Nic se nestahuje")
        self.lbl_now.setStyleSheet("font-weight: 700;")
        self.pbar = QProgressBar()
        self.pbar.setRange(0, 1000)
        self.pbar.setTextVisible(False)
        self.pbar.setFixedHeight(6)
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("hint")
        info.addWidget(self.lbl_now)
        info.addWidget(self.pbar)
        info.addWidget(self.lbl_info)
        fl.addLayout(info, 1)
        self.graph = SpeedGraph(self)
        self.graph.setFixedWidth(220)
        fl.addWidget(self.graph)
        self.lbl_speed = QLabel("0 B/s")
        self.lbl_speed.setStyleSheet("font-size: 14pt; font-weight: 800;")
        self.lbl_speed.setMinimumWidth(110)
        self.lbl_speed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fl.addWidget(self.lbl_speed)
        self.btn_log = QPushButton()
        self.btn_log.setObjectName("iconbtn")
        self.btn_log.setCheckable(True)
        self.btn_log.setToolTip("Výpis stahování (Ctrl+L)")
        self.btn_log.toggled.connect(self.act_log.setChecked)
        fl.addWidget(self.btn_log)
        v.addWidget(foot)

        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(5000)
        self.log_box.setPlaceholderText("Výpis stahování…")
        self.log_box.setFixedHeight(170)
        self.log_box.setVisible(self.cfg.get("show_log", False))
        self.btn_log.setChecked(self.cfg.get("show_log", False))
        v.addWidget(self.log_box)
        return page

    def build_empty(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addStretch()
        self.empty_icon = QLabel()
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.empty_icon)
        t = QLabel("Zatím nic ke stažení")
        t.setObjectName("emptytitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        s = QLabel("Vložte odkaz nahoře, přetáhněte ho do okna, nebo zapněte sledování schránky.\n"
                   "Umím videa z 1800+ webů, soubory, hostingy, torrenty i cloudová úložiště.")
        s.setObjectName("hint")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(s)
        row = QHBoxLayout()
        row.addStretch()
        self.empty_btns = []
        for text, ic, fn in (("Vložit ze schránky", "clipboard", self.add_from_clipboard),
                             ("Odkazy ze stránky", "link", self.link_grabber),
                             ("Moje úložiště", "cloud", self.storage)):
            b = QPushButton("  " + text)
            b._icon = ic
            b.clicked.connect(fn)
            self.empty_btns.append(b)
            row.addWidget(b)
        row.addStretch()
        v.addSpacing(10)
        v.addLayout(row)
        v.addStretch()
        return w

    # ================================================================ stránka Účty
    def build_accounts_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(26, 22, 26, 18)
        v.setSpacing(14)
        top = QHBoxLayout()
        col, _s = self.page_header(v, "Účty a přihlášení",
                                   "Přihlášení pro televize, hostingy a weby. Hesla se ukládají jen u vás v počítači.")
        top.addLayout(col)
        top.addStretch()
        self.acc_btns = []
        for text, ic, fn, primary in (("Podporované weby", "globe", self.show_sites, False),
                                      ("Moje úložiště", "cloud", self.storage, False),
                                      ("Přidat web", "plus", lambda: self.edit_custom(None), True)):
            b = QPushButton("  " + text)
            b._icon = ic
            if primary:
                b.setObjectName("primary")
            b.clicked.connect(fn)
            self.acc_btns.append(b)
            top.addWidget(b)
        v.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.acc_wrap = QWidget()
        self.acc_lay = QVBoxLayout(self.acc_wrap)
        self.acc_lay.setContentsMargins(0, 0, 6, 0)
        self.acc_lay.setSpacing(8)
        scroll.setWidget(self.acc_wrap)
        v.addWidget(scroll, 1)
        return page

    def refresh_accounts(self):
        if not hasattr(self, "acc_lay"):
            return
        while self.acc_lay.count():
            it = self.acc_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        t = self.theme()

        def row(name, color, state, fn, ic="globe", note=""):
            c = card()
            h = QHBoxLayout(c)
            h.setContentsMargins(14, 10, 12, 10)
            h.setSpacing(12)
            tile = QLabel()
            tile.setFixedSize(40, 40)
            tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
            col = QColor(color)
            col.setAlpha(55 if t["dark"] else 38)
            tile.setStyleSheet(f"background: rgba({col.red()},{col.green()},{col.blue()},{col.alpha()});"
                               "border-radius: 11px;")
            tile.setPixmap(icon_pixmap(ic, QColor(color).lighter(135).name() if t["dark"] else color, 20))
            h.addWidget(tile)
            tv = QVBoxLayout()
            tv.setSpacing(1)
            n = QLabel(name)
            n.setStyleSheet("font-weight: 700;")
            s = QLabel(("✓ " + state) if state else (note or "bez přihlášení"))
            s.setStyleSheet(f"color: {t['ok'] if state else t['sub']};")
            tv.addWidget(n)
            tv.addWidget(s)
            h.addLayout(tv, 1)
            b = QPushButton("Nastavit")
            b.clicked.connect(fn)
            h.addWidget(b)
            return c

        def head(text):
            lb = QLabel(text.upper())
            lb.setObjectName("section")
            lb.setContentsMargins(2, 8, 0, 0)
            self.acc_lay.addWidget(lb)

        head("Televize")
        notes = {"ct": "volně dostupné", "stvr": "volně dostupné", "iprima": "vyžaduje účet",
                 "webshare": "bez účtu pomalé stahování"}
        for i, (key, name, _d, color, note) in enumerate(BUILTIN):
            if key == "webshare":
                head("Hostingy")
            self.acc_lay.addWidget(row(name, color, self.acc_state(self.cfg["accounts"][i]),
                                       lambda _c=False, i=i, note=note: self.edit_builtin(i, note),
                                       "video" if key in SHORT_TV else "box", notes.get(key, "")))
        if self.cfg["custom"]:
            head("Další weby")
            for i, acc in enumerate(self.cfg["custom"]):
                self.acc_lay.addWidget(row(acc["name"], "#8957e5", self.acc_state(acc),
                                           lambda _c=False, i=i: self.edit_custom(i), "globe",
                                           ", ".join(acc["domains"][:3])))
        head("Ostatní")
        self.acc_lay.addWidget(row("Všechny ostatní weby", "#6e7681", self.acc_state(self.cfg["other"]),
                                   self.edit_other, "globe", "výchozí pro weby bez vlastního nastavení"))
        self.acc_lay.addStretch()

    # ================================================================ stránka Nastavení
    def build_settings_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(26, 22, 26, 18)
        outer.setSpacing(14)
        col, _s = self.page_header(outer, "Nastavení", "Volby se použijí pro nově přidané položky.")
        outer.addLayout(col)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        wrap = QWidget()
        cols = QHBoxLayout(wrap)
        cols.setContentsMargins(0, 0, 6, 0)
        cols.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(10)
        right = QVBoxLayout()
        right.setSpacing(10)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        scroll.setWidget(wrap)
        outer.addWidget(scroll, 1)

        def group(lay, title, sub=""):
            c = card()
            g = QGridLayout(c)
            g.setContentsMargins(16, 14, 16, 16)
            g.setVerticalSpacing(10)
            g.setHorizontalSpacing(12)
            g.setColumnStretch(1, 1)
            t = QLabel(title)
            t.setStyleSheet("font-weight: 800; font-size: 11pt;")
            g.addWidget(t, 0, 0, 1, 2)
            if sub:
                s = QLabel(sub)
                s.setObjectName("hint")
                s.setWordWrap(True)
                g.addWidget(s, 1, 0, 1, 2)
            lay.addWidget(c)
            return g

        def combo(items):
            cb = QComboBox()
            cb.addItems(items)
            return cb

        def chk(text):
            c = QCheckBox(text)
            return c

        # --- Obecné
        g = group(left, "Obecné")
        self.e_outdir = QLineEdit()
        self.e_outdir.textChanged.connect(self.update_dir_chip)
        b = QPushButton("Vybrat…")
        b.clicked.connect(self.pick_dir)
        hl = QHBoxLayout()
        hl.addWidget(self.e_outdir, 1)
        hl.addWidget(b)
        g.addWidget(QLabel("Složka"), 2, 0)
        g.addLayout(hl, 2, 1)
        self.sp_parallel = QSpinBox()
        self.sp_parallel.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.sp_parallel.setRange(1, 10)
        self.sp_parallel.setSuffix("  najednou")
        self.sp_parallel.valueChanged.connect(lambda v: (self.cfg.__setitem__("parallel", v), self.pump()))
        g.addWidget(QLabel("Souběžně"), 3, 0)
        g.addWidget(self.sp_parallel, 3, 1)
        self.e_rate = QLineEdit()
        self.e_rate.setPlaceholderText("bez omezení (např. 5M)")
        g.addWidget(QLabel("Limit rychlosti"), 4, 0)
        g.addWidget(self.e_rate, 4, 1)
        self.ch_auto = chk("Spustit stahování hned po přidání")
        g.addWidget(self.ch_auto, 5, 0, 1, 2)
        self.ch_clip = chk("Sledovat schránku – zkopírované odkazy přidat samy")
        self.ch_clip.setChecked(self.cfg.get("watch_clipboard", True))
        self.ch_clip.toggled.connect(self.act_clip.setChecked)
        g.addWidget(self.ch_clip, 6, 0, 1, 2)
        self.ch_clipsup = chk("   … jen odkazy, které umím stáhnout (běžné stránky přeskočit)")
        self.ch_clipsup.setChecked(self.cfg.get("clip_supported", True))
        self.ch_clipsup.toggled.connect(lambda v: (self.cfg.__setitem__("clip_supported", v), save_config(self.cfg)))
        self.ch_clip.toggled.connect(self.ch_clipsup.setEnabled)
        self.ch_clipsup.setEnabled(self.cfg.get("watch_clipboard", True))
        g.addWidget(self.ch_clipsup, 7, 0, 1, 2)
        self.ch_notify = chk("Oznámení po dokončení stahování")
        self.ch_notify.setChecked(self.cfg.get("notify", True))
        self.ch_notify.toggled.connect(lambda v: self.cfg.__setitem__("notify", v))
        g.addWidget(self.ch_notify, 8, 0, 1, 2)

        # --- Soubory
        g = group(left, "Soubory, hostingy a torrenty")
        self.ch_aria = chk("Rychlé stahování přes aria2c (více spojení)")
        g.addWidget(self.ch_aria, 2, 0, 1, 2)
        self.sp_conn = QSpinBox()
        self.sp_conn.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.sp_conn.setRange(1, 16)
        self.sp_conn.setSuffix("  spojení")
        g.addWidget(QLabel("Na jeden soubor"), 3, 0)
        g.addWidget(self.sp_conn, 3, 1)
        self.ch_extract = chk("Rozbalit archivy po stažení")
        self.ch_extdel = chk("Smazat archiv po rozbalení")
        g.addWidget(self.ch_extract, 4, 0, 1, 2)
        g.addWidget(self.ch_extdel, 5, 0, 1, 2)
        self.ch_extract.toggled.connect(self.ch_extdel.setEnabled)
        if not self.tools.get("aria2c"):
            self.ch_aria.setEnabled(False)
            self.ch_aria.setText("aria2c není nainstalovaný")
            self.sp_conn.setEnabled(False)

        # --- Torrenty
        g = group(left, "Torrenty", "Privátní trackery vyžadují sdílení (poměr) – bez seedování "
                                    "hrozí za „hit & run“ zablokování účtu.")
        self.ch_seed_priv = chk("Po stažení seedovat privátní torrenty")
        self.ch_seed_pub = chk("Po stažení seedovat i veřejné torrenty")
        g.addWidget(self.ch_seed_priv, 2, 0, 1, 2)
        g.addWidget(self.ch_seed_pub, 3, 0, 1, 2)
        self.sp_ratio = QDoubleSpinBox()
        self.sp_ratio.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.sp_ratio.setRange(0.1, 20.0)
        self.sp_ratio.setSingleStep(0.1)
        self.sp_ratio.setDecimals(1)
        self.sp_ratio.setPrefix("do poměru  ")
        g.addWidget(QLabel("Seedovat"), 4, 0)
        g.addWidget(self.sp_ratio, 4, 1)
        self.sp_seedmin = QSpinBox()
        self.sp_seedmin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.sp_seedmin.setRange(1, 10080)
        self.sp_seedmin.setPrefix("nejdéle  ")
        self.sp_seedmin.setSuffix("  min")
        g.addWidget(QLabel(""), 5, 0)
        g.addWidget(self.sp_seedmin, 5, 1)
        tip = QLabel("Odkaz na torrent z privátního trackeru (download.php…) potřebuje přihlášení: "
                     "v Účtech přidejte web trackeru s cookies z prohlížeče.")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        g.addWidget(tip, 6, 0, 1, 2)

        # --- Vzhled
        g = group(left, "Vzhled")
        self.cb_theme = combo(["Tmavý", "Světlý"])
        self.cb_theme.currentIndexChanged.connect(lambda i: self.set_theme("dark" if i == 0 else "light"))
        g.addWidget(QLabel("Motiv"), 2, 0)
        g.addWidget(self.cb_theme, 2, 1)
        left.addStretch()

        # --- Video
        g = group(right, "Video a zvuk", "Režim a kvalitu vybíráte přímo u pole pro odkaz.")
        self.cb_cont = combo(CONTAINERS)
        self.cb_audio = combo(AUDIOS)
        g.addWidget(QLabel("Kontejner"), 2, 0)
        g.addWidget(self.cb_cont, 2, 1)
        g.addWidget(QLabel("Zvuková stopa"), 3, 0)
        g.addWidget(self.cb_audio, 3, 1)
        self.ch_subs = chk("Stáhnout a vložit CZ/SK titulky")
        self.ch_thumb = chk("Vložit náhledový obrázek")
        self.ch_meta = chk("Vložit metadata (název, popis…)")
        self.ch_pl = chk("U playlistů a seriálů stáhnout všechny díly")
        for i, w in enumerate((self.ch_subs, self.ch_thumb, self.ch_meta, self.ch_pl)):
            g.addWidget(w, 4 + i, 0, 1, 2)
        self.e_template = QLineEdit()
        self.e_template.setToolTip("Šablona yt-dlp, např. %(series)s/%(title)s.%(ext)s")
        g.addWidget(QLabel("Název souboru"), 8, 0)
        g.addWidget(self.e_template, 8, 1)
        self.e_extra = QLineEdit()
        self.e_extra.setPlaceholderText("další parametry yt-dlp")
        g.addWidget(QLabel("Parametry"), 9, 0)
        g.addWidget(self.e_extra, 9, 1)

        # --- Nástroje
        g = group(right, "Nástroje", "Programy, které Stahovač využívá.")
        self.tool_labels = {}
        for i, (name, key, desc, _hint) in enumerate(self.TOOL_ROWS):
            n = QLabel(f"<b>{name}</b>  <span style='color:gray'>{desc}</span>")
            st = QLabel("")
            st.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.tool_labels[key] = st
            g.addWidget(n, 2 + i, 0)
            g.addWidget(st, 2 + i, 1)
        row = QHBoxLayout()
        b = QPushButton("Zkontrolovat znovu")
        b.clicked.connect(lambda: (self.detect_tools(), self.refresh_tools()))
        row.addWidget(b)
        b = QPushButton("Aktualizovat yt-dlp")
        b.clicked.connect(self.update_ytdlp)
        row.addWidget(b)
        row.addStretch()
        g.addLayout(row, 2 + len(self.TOOL_ROWS), 0, 1, 2)
        right.addStretch()
        return page

    def refresh_tools(self):
        t = self.theme()
        for _n, key, _d, hint in self.TOOL_ROWS:
            lb = self.tool_labels.get(key)
            if lb is None:
                continue
            if self.tools.get(key):
                lb.setText(f"<span style='color:{t['ok']}'>✓ nainstalováno</span>")
            else:
                lb.setText(f"<span style='color:{t['err']}'>✗ chybí</span> "
                           f"<code style='color:{t['sub']}'>{hint}</code>")

    # ================================================================ volby
    def load_opts(self):
        o = self.cfg["opts"]
        self.cb_method.setCurrentText(o["method"])
        self.cb_mode.setCurrentText(o["mode"])
        self.cb_quality.setCurrentText(o["quality"])
        self.cb_cont.setCurrentText(o["container"])
        self.cb_audio.setCurrentText(o["audio"])
        self.ch_subs.setChecked(o["subs"])
        self.ch_thumb.setChecked(o["thumb"])
        self.ch_meta.setChecked(o["meta"])
        self.ch_pl.setChecked(o.get("playlist", True))
        self.e_outdir.setText(o["outdir"])
        self.e_template.setText(o["template"])
        self.e_rate.setText(o["rate"])
        self.e_extra.setText(o["extra"])
        self.ch_aria.setChecked(o["aria2"] and bool(self.tools.get("aria2c")))
        self.sp_conn.setValue(int(o["connections"]))
        self.ch_extract.setChecked(o["extract"])
        self.ch_extdel.setChecked(o["extract_delete"])
        self.ch_extdel.setEnabled(o["extract"])
        self.ch_seed_priv.setChecked(o.get("seed_private", True))
        self.ch_seed_pub.setChecked(o.get("seed_public", False))
        self.sp_ratio.setValue(float(o.get("seed_ratio", 1.0)))
        self.sp_seedmin.setValue(int(o.get("seed_minutes", 120)))
        self.sp_parallel.setValue(int(self.cfg.get("parallel", 3)))
        self.ch_auto.setChecked(self.cfg.get("auto_start", False))
        self.cb_theme.blockSignals(True)
        self.cb_theme.setCurrentIndex(0 if self.cfg["theme"] == "dark" else 1)
        self.cb_theme.blockSignals(False)
        self.update_mode()
        self.update_dir_chip()

    def current_opts(self):
        return {
            "outdir": self.e_outdir.text().strip() or default_outdir(),
            "template": self.e_template.text().strip() or DEFAULT_OPTS["template"],
            "method": self.cb_method.currentText(),
            "mode": self.cb_mode.currentText(), "quality": self.cb_quality.currentText(),
            "audio": self.cb_audio.currentText(), "container": self.cb_cont.currentText(),
            "subs": self.ch_subs.isChecked(), "thumb": self.ch_thumb.isChecked(),
            "meta": self.ch_meta.isChecked(), "playlist": self.ch_pl.isChecked(),
            "rate": self.e_rate.text(), "extra": self.e_extra.text(),
            "aria2": self.ch_aria.isChecked() or (not self.tools.get("aria2c") and self.cfg["opts"]["aria2"]),
            "connections": self.sp_conn.value(), "extract": self.ch_extract.isChecked(),
            "extract_delete": self.ch_extdel.isChecked(),
            "seed_private": self.ch_seed_priv.isChecked(), "seed_public": self.ch_seed_pub.isChecked(),
            "seed_ratio": self.sp_ratio.value(), "seed_minutes": self.sp_seedmin.value(),
        }

    def update_mode(self, *_):
        video = self.cb_mode.currentText() == "Video"
        for w in (self.cb_quality, self.cb_cont, self.ch_subs):
            w.setEnabled(video)

    def update_dir_chip(self, *_):
        if not hasattr(self, "btn_dir"):
            return
        d = self.e_outdir.text().strip() or default_outdir()
        name = os.path.basename(d.rstrip("/\\")) or d
        self.btn_dir.setText("  " + name)
        self.btn_dir.setToolTip("Složka pro stahování: " + d)

    # ================================================================ motiv
    def theme(self):
        return THEMES[self.cfg.get("theme", "dark")]

    def apply_theme(self):
        app = QApplication.instance()
        t = self.theme()
        pal = QPalette()
        for role, key in ((QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "input"),
                          (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.WindowText, "text"),
                          (QPalette.ColorRole.Button, "card"), (QPalette.ColorRole.ButtonText, "text"),
                          (QPalette.ColorRole.Highlight, "accent"), (QPalette.ColorRole.ToolTipBase, "panel"),
                          (QPalette.ColorRole.ToolTipText, "text"),
                          (QPalette.ColorRole.AlternateBase, "panel"),
                          (QPalette.ColorRole.PlaceholderText, "sub")):
            pal.setColor(role, QColor(t[key]))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
        app.setPalette(pal)
        app.setStyleSheet(stylesheet(t))
        # ikony
        for b in self.nav + self.tool_btns:
            b.setIcon(icon(b._icon, t["sub"], 18))
        for b in self.empty_btns + self.acc_btns:
            b.setIcon(icon(b._icon, "white" if b.objectName() == "primary" else t["text"], 16))
        self.btn_theme.setIcon(icon("sun" if t["dark"] else "moon", t["sub"], 18))
        self.btn_more.setIcon(icon("more", t["sub"], 18))
        self.btn_paste.setIcon(icon("clipboard", t["sub"], 18))
        self.btn_add.setIcon(icon("plus", "white", 16, t["sub"]))
        self.btn_start.setIcon(icon("play", "white", 14, t["sub"]))
        self.btn_stop.setIcon(icon("stop", t["err"], 14, t["sub"]))
        self.btn_log.setIcon(icon("terminal", t["sub"], 18))
        self.btn_dir.setIcon(icon("folder", t["sub"], 15))
        self.add_icon.setPixmap(icon_pixmap("link", t["sub"], 20))
        self.empty_icon.setPixmap(icon_pixmap("download", t["border"] if t["dark"] else "#c9ced8", 84, 1.4))
        self.update_badge(self.e_url.text())
        self.refresh_accounts()
        self.refresh_tools()
        self.refresh_table()
        self.graph.update()

    def set_theme(self, th):
        self.cfg["theme"] = th
        self.cb_theme.blockSignals(True)
        self.cb_theme.setCurrentIndex(0 if th == "dark" else 1)
        self.cb_theme.blockSignals(False)
        self.apply_theme()
        save_config(self.cfg)

    def toggle_log(self, on):
        self.log_box.setVisible(on)
        self.btn_log.blockSignals(True)
        self.btn_log.setChecked(on)
        self.btn_log.blockSignals(False)
        self.cfg["show_log"] = on

    def toggle_clip(self, on):
        self.cfg["watch_clipboard"] = on
        if hasattr(self, "clipw"):
            self.clipw.start() if on else self.clipw.stop()
        if hasattr(self, "ch_clip"):
            self.ch_clip.blockSignals(True)
            self.ch_clip.setChecked(on)
            self.ch_clip.blockSignals(False)
        save_config(self.cfg)
        self.toast("Sledování schránky zapnuto" if on else "Sledování schránky vypnuto")

    def toast(self, text, ms=3500):
        self.lbl_info.setText(text)
        QTimer.singleShot(ms, lambda: self.lbl_info.text() == text and self.update_summary(force=True))

    # ================================================================ tray
    def build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        m = QMenu()
        m.addAction("Zobrazit", self.show_window)
        m.addAction(self.a["start"])
        m.addAction(self.a["stop"])
        m.addAction(self.a["paste"])
        m.addSeparator()
        m.addAction(self.a["quit"])
        self.tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.show_window()
                                    if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def notify(self, title, text):
        if self.tray and self.cfg.get("notify", True):
            self.tray.showMessage(title, text, app_icon(), 5000)

    # ================================================================ rozpoznání zdroje
    def classify(self, url):
        if url.startswith("rclone:"):
            return "Úložiště", "#8957e5"
        if url.startswith("magnet:") or url.lower().split("?")[0].endswith(".torrent"):
            return "Torrent", "#a259ff"
        hz = S.find_hoster(url)
        if hz:
            return hz[0], hz[2]
        acc = self.account_for(url)
        for key, _name, _d, color, _n in BUILTIN:
            if acc.get("key") == key:
                return SHORT[key], color
        if acc.get("key", "").startswith("c_"):
            return acc["name"][:12], "#8957e5"
        h = host_of(url)
        if domain_match(h, self.media_domains):
            name = h.split(".")[-2] if h.count(".") >= 1 else h
            return name[:1].upper() + name[1:12], "#5b7bd5"
        if S.looks_like_file(url):
            return "Soubor", "#2da44e"
        name = h.split(".")[-2] if h.count(".") >= 1 else (h or "web")
        return name[:1].upper() + name[1:12], "#7d8590"

    def update_badge(self, text):
        url = text.strip().split()[0] if text.strip() else ""
        if not url:
            self.badge.hide()
            return
        name, color = self.classify(url)
        self.badge.setText(name)
        self.badge.setStyleSheet(f"background: {color};")
        self.badge.show()

    # ================================================================ přidávání
    def tokens(self, text):
        out = []
        for u in text.split():
            u = u.strip("<>\"'()[],;")
            if u.startswith(("http://", "https://", "magnet:", "rclone:")):
                out.append(u)
            elif u.startswith("file://"):
                p = QUrl(u).toLocalFile()
                if p.lower().endswith(".torrent") and os.path.isfile(p):
                    out.append(p)
            elif u.lower().endswith(".torrent") and os.path.isfile(u):
                out.append(os.path.abspath(u))
        return out

    def add_urls(self, text, extras=None, quiet=False):
        urls = self.tokens(text) if isinstance(text, str) else list(text)
        if not urls:
            if not quiet:
                self.toast("Nebyl nalezen žádný platný odkaz")
            return 0
        opts = self.current_opts()
        known = {it["url"] for it in self.items if it["status"] not in ("Hotovo", "Chyba")}
        n = 0
        for u in urls:
            if u in known:
                continue
            known.add(u)
            title = ""
            if u.startswith("rclone:"):
                title = u[7:]
            elif os.path.isfile(u):
                title = os.path.basename(u)
            self.items.append({"id": self.next_id, "url": u, "title": title, "kind": "",
                               "status": "Čeká", "pct": 0.0, "speed": "", "eta": "", "size": "",
                               "msg": "", "opts": dict(opts), "extra": (extras or {}).get(u, {})})
            self.next_id += 1
            n += 1
        self.refresh_table()
        self.toast(f"Přidáno do fronty: {n}" if n else "Odkaz už ve frontě je")
        self.save_all()
        if n and self.pages.currentIndex() != 0:
            self.go(0)
        if n and (self.cfg.get("auto_start") or self.running):
            self.start_queue() if not self.running else self.pump()
        return n

    def add_from_entry(self):
        t = self.e_url.text().strip()
        if t and self.add_urls(t):
            self.e_url.clear()

    def add_from_clipboard(self):
        self.add_urls(QApplication.clipboard().text())

    def downloadable(self, url):
        """Umím odkaz stáhnout? (pro schránku – běžné webové stránky přeskočit)"""
        if url.startswith(("magnet:", "rclone:")) or url.lower().split("?")[0].endswith(".torrent"):
            return True
        if S.find_hoster(url) or S.looks_like_file(url):
            return True
        h = host_of(url)
        if domain_match(h, self.media_domains):
            return True
        acc = self.account_for(url)
        return acc.get("key") != OTHER_KEY and acc.get("mode", "none") != "none" or \
            any(acc.get("key") == k for k in SHORT)

    def on_clipboard(self, text):
        if not self.cfg.get("watch_clipboard") or self.ignore_clip:
            return
        urls = self.tokens(text)
        if self.cfg.get("clip_supported", True):
            urls = [u for u in urls if self.downloadable(u)]
        everything = {it["url"] for it in self.items}
        urls = [u for u in urls if u not in everything]
        if not urls:
            return
        before = len(self.items)
        n = self.add_urls(urls, quiet=True)
        if n:
            new = self.items[before:]
            name = new[0]["title"] or urllib.parse.unquote(new[0]["url"])
            self.toast(f"Ze schránky přidáno: {n}")
            if not self.isActiveWindow():
                self.notify("Přidáno ze schránky", name if n == 1 else f"{name} a další ({n - 1})")

    def link_grabber(self):
        t = self.e_url.text().strip()
        d = LinkGrabberDialog(self, t if t.startswith("http") else "")
        if d.exec() and d.chosen:
            self.add_urls(d.chosen)
            self.e_url.clear()

    def storage(self):
        self.detect_tools()
        rc = self.tools.get("rclone")
        if not rc:
            QMessageBox.information(self, "Moje úložiště",
                                    "Pro cloudová úložiště je potřeba program rclone.\n\n"
                                    "Fedora:  sudo dnf install rclone\nDebian/Ubuntu:  sudo apt install rclone\n"
                                    "Windows: součástí instalátoru")
            return
        d = StorageDialog(self, rc)
        if d.exec() and d.chosen:
            urls = ["rclone:" + p for p, _d in d.chosen]
            self.add_urls(urls, extras={"rclone:" + p: {"dir": isdir} for p, isdir in d.chosen})

    def open_torrent(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Torrent soubory", "", "Torrent (*.torrent)")
        if files:
            self.add_urls(files)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasUrls():
            parts = [u.toLocalFile() if u.isLocalFile() else u.toString() for u in md.urls()]
            self.add_urls(" ".join(parts))
        else:
            self.add_urls(md.text())

    # ================================================================ fronta – zobrazení
    def status_color(self, st):
        t = self.theme()
        return {"Hotovo": t["ok"], "Chyba": t["err"], "Zastaveno": t["warn"], "Pozastaveno": t["warn"],
                "Stahuje": t["accent"], "Zpracovává": t["accent"], "Rozbaluje": t["accent"],
                "Zjišťuji…": t["accent"], "Hledám peery…": t["accent"],
                "Seeduje": t["ok"]}.get(st, t["sub"])

    def tooltip(self, it):
        tip = it["url"]
        if it.get("kind") == "Video" or it["opts"].get("method") == "Video (yt-dlp)":
            tip += "\n" + summary(it["opts"])
        tip += "\nSložka: " + it["opts"]["outdir"]
        if it.get("path"):
            tip += "\nSoubor: " + it["path"]
        if it.get("msg") and it["status"] == "Chyba":
            tip += "\n\nChyba: " + it["msg"]
        return tip

    def refresh_table(self):
        if not hasattr(self, "queue"):
            return
        sel = set(self.selected_ids())
        self.by_id = {it["id"]: it for it in self.items}
        self.queue.blockSignals(True)
        self.queue.clear()
        for it in self.items:
            li = QListWidgetItem()
            li.setData(Qt.ItemDataRole.UserRole, it["id"])
            li.setSizeHint(QSize(100, QueueDelegate.H))
            self.queue.addItem(li)
            if it["id"] in sel:
                li.setSelected(True)
        self.queue.blockSignals(False)
        self.apply_filter()
        self.update_count()

    def set_filter(self, i):
        self.filter_idx = i
        self.apply_filter()

    def apply_filter(self):
        _n, sts = self.FILTERS[self.filter_idx]
        q = self.e_search.text().strip().lower() if hasattr(self, "e_search") else ""
        visible = 0
        for r in range(self.queue.count()):
            li = self.queue.item(r)
            it = self.by_id.get(li.data(Qt.ItemDataRole.UserRole))
            show = bool(it) and (sts is None or it["status"] in sts) and \
                (not q or q in (it["title"] + " " + it["url"]).lower())
            li.setHidden(not show)
            visible += show
        self.qstack.setCurrentIndex(0 if self.items else 1)

    def update_count(self):
        def c(sts):
            return sum(i["status"] in sts for i in self.items)
        for (name, sts), b in zip(self.FILTERS, self.filter_btns):
            n = len(self.items) if sts is None else c(sts)
            b.setText(f"{name}  {n}" if n else name)
        act, wait, done = c(ACTIVE), c(("Čeká",)), c(("Hotovo",))
        if self.items:
            self.lbl_sub.setText(f"{len(self.items)} položek · stahuje {act} · čeká {wait} · hotovo {done}")
        else:
            self.lbl_sub.setText("Fronta je prázdná")
        self.nav[0].setText("  Stahování" + (f"   ({act})" if act else ""))
        self.qstack.setCurrentIndex(0 if self.items else 1)

    def row_of(self, iid):
        for r, it in enumerate(self.items):
            if it["id"] == iid:
                return r, it
        return None, None

    def update_row(self, iid):
        _r, it = self.row_of(iid)
        if it is None:
            return
        _n, sts = self.FILTERS[self.filter_idx]
        if sts is not None:
            for r in range(self.queue.count()):
                li = self.queue.item(r)
                if li.data(Qt.ItemDataRole.UserRole) == iid:
                    li.setHidden(it["status"] not in sts)
                    break
        self.queue.viewport().update()

    def animate(self):
        if any(it["status"] in INDETERMINATE for it in self.items if it["id"] in self.tasks):
            self.queue.viewport().update()

    def selected_ids(self):
        if not hasattr(self, "queue"):
            return []
        return [li.data(Qt.ItemDataRole.UserRole) for li in self.queue.selectedItems()]

    def sel_items(self):
        ids = set(self.selected_ids())
        return [it for it in self.items if it["id"] in ids]

    def on_double(self, li):
        it = self.by_id.get(li.data(Qt.ItemDataRole.UserRole))
        if it and it.get("path") and os.path.exists(it["path"]):
            QDesktopServices.openUrl(QUrl.fromLocalFile(it["path"]))
        else:
            self.open_dir()

    def item_action(self, iid, name):
        it = self.by_id.get(iid)
        if not it:
            return
        if name == "pause":
            if iid in self.tasks:
                self.pausing.add(iid)
                self.tasks[iid].stop()
            elif it["status"] == "Čeká":
                it["status"] = "Pozastaveno"
                self.update_row(iid)
                self.update_count()
        elif name in ("play", "retry"):
            it.update(status="Čeká", speed="", eta="", msg="")
            if name == "retry":
                it["pct"] = 0.0
            self.update_row(iid)
            self.update_count()
            self.start_queue() if not self.running else self.pump()
        elif name == "folder":
            p = it.get("path")
            d = os.path.dirname(p) if p and os.path.isfile(p) else (p if p and os.path.isdir(p) else it["opts"]["outdir"])
            if os.path.isdir(d):
                QDesktopServices.openUrl(QUrl.fromLocalFile(d))
            else:
                self.toast("Složka zatím neexistuje")
        elif name == "remove":
            if iid in self.tasks:
                self.pausing.add(iid)
                self.tasks[iid].stop()
            self.items = [x for x in self.items if x["id"] != iid]
            self.refresh_table()
            self.save_all()
        self.schedule_save()

    def move(self, d):
        sel = set(self.selected_ids())
        if not sel:
            return
        rng = range(len(self.items) - 1, -1, -1) if d > 0 else range(len(self.items))
        for i in rng:
            j = i + d
            if self.items[i]["id"] in sel and 0 <= j < len(self.items) and self.items[j]["id"] not in sel:
                self.items[i], self.items[j] = self.items[j], self.items[i]
        self.refresh_table()
        self.schedule_save()

    def remove_selected(self):
        if self.pages.currentIndex() != 0 or self.e_search.hasFocus() or self.e_url.hasFocus():
            return
        sel = set(self.selected_ids())
        for iid in sel:
            if iid in self.tasks:
                self.pausing.add(iid)
                self.tasks[iid].stop()
        self.items = [it for it in self.items if it["id"] not in sel]
        self.refresh_table()
        self.save_all()

    def pause_selected(self):
        for it in self.sel_items():
            self.item_action(it["id"], "pause")

    def requeue(self):
        n = 0
        for it in self.sel_items():
            if it["status"] in ("Chyba", "Zastaveno", "Hotovo", "Pozastaveno"):
                it.update(status="Čeká", speed="", eta="", msg="")
                if it["pct"] >= 100:
                    it["pct"] = 0.0
                n += 1
        self.refresh_table()
        if n:
            self.start_queue() if not self.running else self.pump()

    def clear_done(self):
        self.items = [it for it in self.items if it["status"] != "Hotovo"]
        self.refresh_table()
        self.save_all()

    def clear_all(self):
        if self.tasks:
            QMessageBox.information(self, APP_NAME, "Nejdřív zastavte stahování.")
            return
        if self.items and QMessageBox.question(self, APP_NAME, "Odebrat všechny položky z fronty?") == \
                QMessageBox.StandardButton.Yes:
            self.items = []
            self.refresh_table()
            self.save_all()

    def table_menu(self, pos):
        li = self.queue.itemAt(pos)
        if li and not li.isSelected():
            self.queue.clearSelection()
            li.setSelected(True)
        items = self.sel_items()
        if not items:
            return
        t = self.theme()
        m = QMenu(self)

        def add(text, fn, ic=None):
            a = m.addAction(icon(ic, t["sub"], 16), text, fn) if ic else m.addAction(text, fn)
            return a
        add("Pokračovat / stáhnout znovu", self.requeue, "play")
        add("Pozastavit", self.pause_selected, "pause")
        m.addSeparator()
        add("Posunout nahoru", lambda: self.move(-1))
        add("Posunout dolů", lambda: self.move(1))
        m.addSeparator()
        add("Kopírovat odkaz", self.copy_link, "clipboard")
        add("Otevřít v prohlížeči", self.open_link, "globe")
        add("Otevřít složku", lambda: self.item_action(items[0]["id"], "folder"), "folder")
        if len(items) == 1 and items[0].get("path") and os.path.exists(items[0]["path"]):
            add("Otevřít soubor", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(items[0]["path"])), "file")
        if len(items) == 1 and items[0]["url"].startswith("http"):
            add("Odkazy z této stránky…", lambda: self.grab_from(items[0]["url"]), "link")
        m.addSeparator()
        add("Odebrat", lambda: [self.item_action(i["id"], "remove") for i in items], "x")
        m.exec(self.queue.viewport().mapToGlobal(pos))

    def grab_from(self, url):
        d = LinkGrabberDialog(self, url)
        if d.exec() and d.chosen:
            self.add_urls(d.chosen)

    def copy_link(self):
        text = "\n".join(it["url"] for it in self.sel_items())
        self.clipw.ignore_current(text)
        self.ignore_clip = True
        QApplication.clipboard().setText(text)
        QTimer.singleShot(500, lambda: setattr(self, "ignore_clip", False))

    def open_link(self):
        for it in self.sel_items()[:5]:
            if it["url"].startswith("http"):
                QDesktopServices.openUrl(QUrl(it["url"]))

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Složka pro stahování", self.e_outdir.text())
        if d:
            self.e_outdir.setText(d)
            self.save_all()

    def open_dir(self):
        items = self.sel_items()
        d = items[0]["opts"]["outdir"] if items else self.e_outdir.text().strip()
        if os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        else:
            self.toast("Složka zatím neexistuje")

    # ================================================================ správce stahování
    def start_queue(self):
        if not any(it["status"] == "Čeká" for it in self.items):
            if self.e_url.text().strip():
                self.add_from_entry()
            if not any(it["status"] == "Čeká" for it in self.items):
                if not self.tasks:
                    self.toast("Ve frontě nic nečeká")
                return
        self.detect_tools()
        for it in self.items:
            if it["status"] == "Čeká" and self.account_for(it["url"]).get("key") == "iprima" \
                    and self.account_for(it["url"]).get("mode") == "none":
                if QMessageBox.question(self, "iPrima", "Ve frontě je video z iPrima, ale přihlášení je "
                                        "vypnuté.\nBez účtu stahování nejspíš selže. Pokračovat?") != \
                        QMessageBox.StandardButton.Yes:
                    return
                break
        self.save_all()
        if not self.running:
            self.running = True
            self.ok = self.err = 0
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.pump()

    def env(self):
        return {"tools": dict(self.tools), "media_domains": self.media_domains,
                "account": self.account_lookup, "ytdlp_args": build_args, "masked": masked}

    def pump(self):
        if not self.running:
            return
        limit = int(self.cfg.get("parallel", 3))
        for it in self.items:
            busy = sum(1 for i in self.tasks if self.by_id.get(i, {}).get("status") != "Seeduje")
            if busy >= limit:
                break
            if it["status"] == "Čeká" and it["id"] not in self.tasks:
                self.start_item(it)
        if not self.tasks and not any(it["status"] == "Čeká" for it in self.items):
            self.finish()

    def start_item(self, it):
        it.update(status="Zjišťuji…", speed="", eta="", msg="")
        t = S.Task(it, self.env(), self)
        t.progress.connect(self.on_progress)
        t.titled.connect(self.on_titled)
        t.status.connect(self.on_status)
        t.log.connect(self.log)
        t.finished_item.connect(self.on_done)
        t.finished.connect(t.deleteLater)
        self.tasks[it["id"]] = t
        self.update_row(it["id"])
        self.update_count()
        t.start()

    def on_progress(self, iid, pct, speed, eta, size):
        it = self.by_id.get(iid)
        if not it:
            return
        it["pct"] = pct
        it["speed"], it["eta"] = speed, eta
        if size:
            it["size"] = size
        if it["status"] == "Zjišťuji…":
            it["status"] = "Stahuje"
            self.update_count()
        self.update_row(iid)

    def on_titled(self, iid, title, kind):
        it = self.by_id.get(iid)
        if not it:
            return
        if title:
            it["title"] = title
        if kind:
            it["kind"] = kind
        self.update_row(iid)

    def on_status(self, iid, st):
        it = self.by_id.get(iid)
        if it:
            it["status"] = st
            self.update_row(iid)
            self.update_count()

    def on_done(self, iid, res, msg):
        self.tasks.pop(iid, None)
        it = self.by_id.get(iid)
        if it and it in self.items:
            if res == "Zastaveno" and iid in self.pausing:
                res = "Pozastaveno"
            it["status"] = res
            it["speed"] = it["eta"] = ""
            if res == "Hotovo":
                it["pct"] = 100.0
                it["path"] = msg
                if msg and not it["title"]:
                    it["title"] = os.path.basename(msg.rstrip("/\\"))
                self.ok += 1
                self.notify("Staženo", it["title"] or it["url"])
            elif res == "Chyba":
                it["msg"] = msg
                self.err += 1
            self.update_row(iid)
        self.pausing.discard(iid)
        self.update_count()
        self.schedule_save()
        self.pump()
        if not self.running and not self.tasks:
            self.finish()

    def stop_queue(self):
        self.running = False
        for t in list(self.tasks.values()):
            t.stop()
        self.lbl_now.setText("Zastavuji…" if self.tasks else "Nic se nestahuje")
        if not self.tasks:
            self.finish()

    def finish(self):
        was = self.running
        self.running = False
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.pbar.setValue(0)
        self.lbl_now.setText("Nic se nestahuje")
        self.lbl_speed.setText("0 B/s")
        msg = f"Hotovo {self.ok}" + (f" · chyby {self.err}" if self.err else "")
        self.lbl_info.setText(msg)
        self.side_status.setText("")
        self.save_all()
        if was and (self.ok or self.err):
            QApplication.alert(self)
            self.notify("Stahování dokončeno", msg)

    def update_summary(self, force=False):
        act = [it for it in self.items if it["id"] in self.tasks]
        speed = sum(parse_speed(it.get("speed", "")) for it in act)
        self.graph.push(speed)
        if not act:
            if force:
                self.lbl_info.setText("")
            return
        avg = sum(it["pct"] for it in act) / len(act)
        self.pbar.setValue(int(avg * 10))
        names = ", ".join((it["title"] or it["url"])[:40] for it in act[:2])
        more = f" a další {len(act) - 2}" if len(act) > 2 else ""
        self.lbl_now.setText(f"Stahuje se {len(act)}: {names}{more}")
        waiting = sum(it["status"] == "Čeká" for it in self.items)
        self.lbl_speed.setText(f"{S.human(speed)}/s")
        self.lbl_info.setText(f"čeká {waiting}  ·  hotovo {self.ok}" + (f"  ·  chyby {self.err}" if self.err else ""))
        self.side_status.setText(f"⬇ {len(act)} aktivní · {S.human(speed)}/s")
        if self.tray:
            self.tray.setToolTip(f"{APP_NAME} – stahuje {len(act)}, {S.human(speed)}/s")

    def log(self, text):
        self.log_box.moveCursor(self.log_box.textCursor().MoveOperation.End)
        self.log_box.insertPlainText(text)
        self.log_box.ensureCursorVisible()

    # ================================================================ uložení fronty
    def schedule_save(self):
        self.save_timer.start(1500)

    def save_queue(self):
        data = []
        for it in self.items[-2000:]:
            d = {k: it.get(k) for k in ("id", "url", "title", "kind", "status", "pct", "size",
                                        "msg", "opts", "extra", "path")}
            if d["status"] in ACTIVE:
                d["status"] = "Čeká"
            data.append(d)
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(QUEUE_PATH, "w", encoding="utf-8") as f:
                json.dump({"next_id": self.next_id, "items": data}, f, ensure_ascii=False)
        except Exception:
            pass

    def load_queue(self):
        try:
            with open(QUEUE_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            self.refresh_table()
            return
        for d in data.get("items", []):
            o = dict(DEFAULT_OPTS)
            o.update(d.get("opts") or {})
            self.items.append({"id": d.get("id", self.next_id), "url": d["url"], "title": d.get("title", ""),
                               "kind": d.get("kind", ""), "status": d.get("status", "Čeká"),
                               "pct": float(d.get("pct") or 0), "speed": "", "eta": "",
                               "size": d.get("size") or "", "msg": d.get("msg") or "", "opts": o,
                               "extra": d.get("extra") or {}, "path": d.get("path")})
        self.next_id = max([data.get("next_id", 1)] + [i["id"] + 1 for i in self.items])
        self.refresh_table()
        waiting = sum(i["status"] == "Čeká" for i in self.items)
        if waiting:
            self.lbl_info.setText(f"Obnovena fronta – čeká {waiting} položek (F5 = spustit)")

    def save_all(self):
        self.cfg["opts"] = self.current_opts()
        self.cfg["parallel"] = self.sp_parallel.value()
        self.cfg["auto_start"] = self.ch_auto.isChecked()
        save_config(self.cfg)
        self.save_queue()

    # ================================================================ ostatní
    def update_ytdlp(self):
        exe = bundled("yt-dlp") or shutil.which("yt-dlp")
        if exe and (FROZEN or bundled("yt-dlp") or not exe.startswith(os.path.dirname(sys.executable))):
            cmd = [exe, "-U"]
        else:
            cmd = [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]
            if os.name != "nt" and sys.prefix == sys.base_prefix:
                cmd.insert(4, "--user")
        self.go(0)
        self.act_log.setChecked(True)
        self.log(f"\n━━━ Aktualizace yt-dlp\n$ {' '.join(cmd)}\n")
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(
            lambda: self.log(bytes(p.readAllStandardOutput()).decode("utf-8", "replace")))
        p.finished.connect(lambda c, _s: self.log("✔ Hotovo\n" if c == 0 else
                                                  f"✖ Skončilo s kódem {c} (zkuste "
                                                  "pip install --user --break-system-packages -U yt-dlp)\n"))
        self.upd = p
        p.start(cmd[0], cmd[1:])

    def about(self):
        QMessageBox.about(self, "O programu",
                          f"<h3>{APP_NAME} {APP_VERSION}</h3>"
                          "<p>Univerzální stahovač: videa z iPrima, ČT, STVR a 1800+ dalších webů (yt-dlp), "
                          "přímé soubory (aria2c), hostingy (Webshare, Google Drive, Dropbox, OneDrive, pCloud, "
                          "MediaFire, Mega), torrenty a cloudová úložiště (rclone).</p>"
                          "<p>Autor: Marek Chromý · github.com/krovak1</p>")

    def quit_app(self):
        self._quitting = True
        self.close()

    def closeEvent(self, e):
        if self.tasks:
            if QMessageBox.question(self, APP_NAME, "Stahování běží. Ukončit? "
                                    "(Rozstahované soubory budou příště pokračovat.)") != \
                    QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.running = False
            for t in list(self.tasks.values()):
                t.stop()
            for t in list(self.tasks.values()):
                t.wait(4000)
        self.save_all()
        self.clipw.stop()
        if self.tray:
            self.tray.hide()
        e.accept()
        QApplication.quit()


def main():
    QApplication.setApplicationName(APP_NAME)
    QApplication.setDesktopFileName("stahovac")
    app = QApplication(sys.argv)
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    key = "stahovac-" + (os.environ.get("USER") or os.environ.get("USERNAME") or "u")
    args = " ".join(a for a in sys.argv[1:] if not a.startswith("-"))
    sock = QLocalSocket()
    sock.connectToServer(key)
    if sock.waitForConnected(500):
        # program už běží → předat mu odkazy a skončit
        sock.write((args or "\x00show").encode("utf-8"))
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        return
    QLocalServer.removeServer(key)
    server = QLocalServer()
    server.listen(key)
    app.setStyle(QStyleFactory.create("Fusion"))
    f = app.font()
    f.setPointSizeF(max(f.pointSizeF(), 10))
    app.setFont(f)
    w = MainWindow()
    w.show()

    def incoming():
        c = server.nextPendingConnection()
        if not c:
            return

        def read():
            data = bytes(c.readAll()).decode("utf-8", "replace")
            if data and data != "\x00show":
                w.add_urls(data)
            w.setWindowState(w.windowState() & ~Qt.WindowState.WindowMinimized)
            w.raise_()
            w.activateWindow()
        c.readyRead.connect(read)
    server.newConnection.connect(incoming)
    if args:
        w.add_urls(args)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
