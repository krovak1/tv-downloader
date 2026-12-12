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
import urllib.parse

from PyQt6.QtCore import (Qt, QProcess, QProcessEnvironment, QUrl, QSize, QRectF, QPointF, QTimer,
                          QThread, pyqtSignal)
from PyQt6.QtGui import (QAction, QActionGroup, QIcon, QPixmap, QPainter, QColor, QPalette,
                         QDesktopServices, QKeySequence, QFont, QPainterPath, QPolygonF)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QProgressBar, QPlainTextEdit, QSplitter, QFileDialog,
    QMessageBox, QDialog, QDialogButtonBox, QStackedWidget, QFrame, QScrollArea, QMenu,
    QSizePolicy, QStyleFactory, QSpinBox, QListWidget, QListWidgetItem)

import stahovani as S
from uloziste import StorageDialog

APP_NAME = "Stahovač"
APP_VERSION = "3.0"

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
    "extract_delete": False,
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
        "theme": "dark", "show_log": True, "opts": dict(DEFAULT_OPTS),
        "parallel": 3, "auto_start": False, "watch_clipboard": False,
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
        cfg["show_log"] = data.get("show_log", True)
        for k in ("parallel", "auto_start", "watch_clipboard"):
            if k in data:
                cfg[k] = data[k]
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
    "dark": dict(bg="#17181c", panel="#1f2127", card="#262931", border="#33363f",
                 text="#e6e8ee", sub="#9aa0ad", accent="#4f8cff", accent2="#3a74e0",
                 ok="#3fb950", err="#f85149", warn="#d29922", sel="#2d4a7a", input="#1a1c21"),
    "light": dict(bg="#f3f4f7", panel="#ffffff", card="#ffffff", border="#d9dce3",
                  text="#1d2129", sub="#5f6673", accent="#2f6fe8", accent2="#255bc4",
                  ok="#1f883d", err="#cf222e", warn="#9a6700", sel="#cfe0ff", input="#ffffff"),
}


def stylesheet(t):
    return f"""
    QWidget {{ background: {t['bg']}; color: {t['text']}; font-size: 10pt; }}
    QMainWindow::separator {{ background: {t['border']}; }}
    QMenuBar {{ background: {t['panel']}; border-bottom: 1px solid {t['border']}; padding: 2px; }}
    QMenuBar::item {{ padding: 5px 10px; border-radius: 5px; background: transparent; }}
    QMenuBar::item:selected {{ background: {t['card']}; }}
    QMenu {{ background: {t['panel']}; border: 1px solid {t['border']}; padding: 5px;
             border-radius: 8px; }}
    QMenu::item {{ padding: 6px 26px 6px 22px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {t['sel']}; }}
    QMenu::item:disabled {{ color: {t['sub']}; }}
    QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 8px; }}
    QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; }}
    QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
    QLabel#title {{ font-size: 17pt; font-weight: 700; background: transparent; }}
    QLabel#subtitle {{ color: {t['sub']}; background: transparent; }}
    QLabel#section {{ color: {t['sub']}; font-size: 8.5pt; font-weight: 700;
                      letter-spacing: 1px; background: transparent; }}
    QLabel#hint {{ color: {t['sub']}; font-size: 9pt; background: transparent; }}
    QLabel#badge {{ border-radius: 9px; padding: 3px 10px; font-weight: 700; color: white; }}
    QLineEdit, QComboBox, QPlainTextEdit {{
        background: {t['input']}; border: 1px solid {t['border']}; border-radius: 7px;
        padding: 6px 8px; selection-background-color: {t['accent']}; }}
    QLineEdit:focus, QComboBox:focus {{ border: 1px solid {t['accent']}; }}
    QLineEdit#url {{ font-size: 11pt; padding: 9px 12px; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {t['panel']}; border: 1px solid {t['border']};
        selection-background-color: {t['sel']}; outline: 0; }}
    QComboBox:disabled, QLineEdit:disabled {{ color: {t['sub']}; }}
    QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 7px;
                   padding: 7px 14px; }}
    QPushButton:hover {{ border-color: {t['accent']}; }}
    QPushButton:pressed {{ background: {t['sel']}; }}
    QPushButton:disabled {{ color: {t['sub']}; border-color: {t['border']}; }}
    QPushButton#primary {{ background: {t['accent']}; border: none; color: white; font-weight: 700; }}
    QPushButton#primary:hover {{ background: {t['accent2']}; }}
    QPushButton#start {{ background: {t['ok']}; border: none; color: white; font-weight: 700;
                         font-size: 11pt; padding: 10px 18px; }}
    QPushButton#start:disabled {{ background: {t['card']}; color: {t['sub']}; }}
    QPushButton#stop {{ background: {t['err']}; border: none; color: white; font-weight: 700;
                        font-size: 11pt; padding: 10px 18px; }}
    QPushButton#stop:disabled {{ background: {t['card']}; color: {t['sub']}; }}
    QPushButton#flat {{ background: transparent; border: none; padding: 6px 10px; color: {t['sub']}; }}
    QPushButton#flat:hover {{ color: {t['text']}; background: {t['card']}; }}
    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
                            border: 1px solid {t['border']}; background: {t['input']}; }}
    QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
    QListWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px;
                   padding: 4px; outline: 0; }}
    QListWidget::item {{ padding: 5px 6px; border-radius: 5px; }}
    QListWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
    QListWidget::indicator {{ width: 15px; height: 15px; border-radius: 4px;
                              border: 1px solid {t['border']}; background: {t['input']}; }}
    QListWidget::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
    QSpinBox {{ background: {t['input']}; border: 1px solid {t['border']}; border-radius: 7px;
                padding: 5px 8px; }}
    QTableWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px;
                    gridline-color: transparent; selection-background-color: {t['sel']};
                    selection-color: {t['text']}; alternate-background-color: {t['panel']}; }}
    QTableWidget::item {{ padding: 4px 6px; border: none; }}
    QHeaderView::section {{ background: {t['panel']}; color: {t['sub']}; border: none;
                            border-bottom: 1px solid {t['border']}; padding: 7px 6px;
                            font-weight: 700; font-size: 9pt; }}
    QTableCornerButton::section {{ background: {t['panel']}; border: none; }}
    QProgressBar {{ background: {t['input']}; border: 1px solid {t['border']}; border-radius: 6px;
                    text-align: center; height: 16px; font-size: 8.5pt; }}
    QProgressBar::chunk {{ background: {t['accent']}; border-radius: 5px; }}
    QProgressBar#big {{ height: 10px; }}
    QPlainTextEdit#log {{ font-family: "JetBrains Mono", "Consolas", "DejaVu Sans Mono", monospace;
                          font-size: 8.5pt; color: {t['sub']}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
    QStatusBar {{ background: {t['panel']}; border-top: 1px solid {t['border']}; color: {t['sub']}; }}
    QSplitter::handle {{ background: transparent; }}
    QToolTip {{ background: {t['panel']}; color: {t['text']}; border: 1px solid {t['border']};
                padding: 4px; }}
    QDialog {{ background: {t['bg']}; }}
    """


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
        self.e_url.setObjectName("url")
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


ACTIVE = ("Zjišťuji…", "Stahuje", "Zpracovává", "Rozbaluje")


class MainWindow(QMainWindow):
    COLS = ["Zdroj", "Název / odkaz", "Velikost", "Stav", "Průběh"]

    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.items = []
        self.next_id = 1
        self.tasks = {}
        self.pausing = set()
        self.running = False
        self.ok = self.err = 0
        self.clip_last = ""
        self.ignore_clip = False
        self.detect_tools()
        sites, _v = load_sites()
        doms = {d for s in sites for d in s["domains"]}
        doms.update(d for _k, _n, ds, _c, _x in BUILTIN if _k in SHORT_TV for d in ds)
        self.media_domains = sorted(d for d in doms if not domain_match(d, S.HOSTER_DOMAINS))

        self.setWindowTitle(f"{APP_NAME} – univerzální stahovač")
        self.setWindowIcon(app_icon())
        self.resize(1240, 820)
        self.setMinimumSize(960, 620)
        self.setAcceptDrops(True)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save_queue)
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self.update_summary)
        self.ui_timer.start(700)

        self.build_menu()
        self.build_ui()
        self.apply_theme()
        self.load_opts()
        self.load_queue()
        QApplication.clipboard().dataChanged.connect(self.on_clipboard)
        self.statusBar().showMessage("Připraveno – vložte odkaz nebo ho přetáhněte do okna")
        if not self.tools.get("ytdlp"):
            self.log("⚠ yt-dlp nebyl nalezen – videa nepůjde stahovat (Nápověda → Stav nástrojů).\n")
        if not find_ffmpeg():
            self.log("⚠ ffmpeg nebyl nalezen – sloučení videa se zvukem nebude fungovat.\n")
        if not self.tools.get("aria2c"):
            self.log("ℹ aria2c není nainstalovaný – soubory se stahují vestavěným stahovačem "
                     "(pomalejší, bez torrentů).\n")

    # ---------------- nástroje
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

    def tools_dialog(self):
        self.detect_tools()
        rows = [("yt-dlp", "ytdlp", "videa z 1800+ webů", "pip install -U yt-dlp"),
                ("ffmpeg", "ffmpeg", "slučování videa a zvuku", "dnf install ffmpeg / winget install Gyan.FFmpeg"),
                ("aria2c", "aria2c", "rychlé stahování souborů, torrenty", "dnf install aria2 / apt install aria2"),
                ("rclone", "rclone", "cloudová úložiště s přihlášením", "dnf install rclone / apt install rclone"),
                ("7-Zip", "7z", "rozbalování RAR a 7z", "dnf install p7zip-plugins / apt install p7zip-full"),
                ("megatools", "megadl", "stahování z Mega", "dnf install megatools / apt install megatools")]
        html_rows = "".join(
            f"<tr><td><b>{n}</b></td><td>{'✔' if self.tools.get(k) else '✖'}</td><td>{d}</td>"
            f"<td><code>{'' if self.tools.get(k) else h}</code></td></tr>" for n, k, d, h in rows)
        QMessageBox.information(self, "Stav nástrojů",
                                f"<table cellspacing=6>{html_rows}</table>"
                                "<p>Chybějící nástroje doinstalujte uvedeným příkazem. "
                                "Windows instalátor je obsahuje.</p>")

    # ---------------- menu
    def build_menu(self):
        mb = self.menuBar()

        m = mb.addMenu("&Soubor")
        for text, key, fn in (("Vložit odkazy ze schránky", "Ctrl+Shift+V", self.add_from_clipboard),
                              ("Odkazy ze stránky…", "Ctrl+G", self.link_grabber),
                              ("Moje úložiště (cloud)…", "Ctrl+U", self.storage),
                              ("Otevřít torrent soubor…", None, self.open_torrent),
                              (None, None, None),
                              ("Otevřít složku se staženými", "Ctrl+O", self.open_dir),
                              (None, None, None),
                              ("Konec", "Ctrl+Q", self.close)):
            if text is None:
                m.addSeparator()
                continue
            a = m.addAction(text)
            if key:
                a.setShortcut(QKeySequence(key))
            a.triggered.connect(fn)

        self.m_login = mb.addMenu("&Přihlášení")
        self.m_login.aboutToShow.connect(self.rebuild_login_menu)
        self.rebuild_login_menu()

        m = mb.addMenu("&Fronta")
        for text, key, fn in (("Spustit", "F5", self.start_queue), ("Zastavit vše", "Esc", self.stop_queue),
                              (None, None, None),
                              ("Pozastavit vybrané", "Ctrl+P", self.pause_selected),
                              ("Pokračovat / znovu vybrané", "Ctrl+R", self.requeue),
                              (None, None, None),
                              ("Posunout nahoru", "Ctrl+Up", lambda: self.move(-1)),
                              ("Posunout dolů", "Ctrl+Down", lambda: self.move(1)),
                              ("Odebrat vybrané", "Del", self.remove_selected),
                              ("Smazat dokončené", None, self.clear_done),
                              ("Vyprázdnit frontu", None, self.clear_all)):
            if text is None:
                m.addSeparator()
                continue
            a = m.addAction(text)
            if key:
                a.setShortcut(QKeySequence(key))
            a.triggered.connect(fn)

        m = mb.addMenu("&Zobrazení")
        g = QActionGroup(self)
        self.act_dark = m.addAction("Tmavý motiv")
        self.act_light = m.addAction("Světlý motiv")
        for a, th in ((self.act_dark, "dark"), (self.act_light, "light")):
            a.setCheckable(True)
            a.setChecked(self.cfg["theme"] == th)
            g.addAction(a)
            a.triggered.connect(lambda _c, th=th: self.set_theme(th))
        m.addSeparator()
        self.act_log = m.addAction("Výpis stahování")
        self.act_log.setCheckable(True)
        self.act_log.setChecked(self.cfg.get("show_log", True))
        self.act_log.setShortcut(QKeySequence("Ctrl+L"))
        self.act_log.toggled.connect(self.toggle_log)
        self.act_clip = m.addAction("Sledovat schránku (odkazy přidávat automaticky)")
        self.act_clip.setCheckable(True)
        self.act_clip.setChecked(self.cfg.get("watch_clipboard", False))
        self.act_clip.toggled.connect(self.toggle_clip)

        m = mb.addMenu("&Nápověda")
        m.addAction("Stav nástrojů…").triggered.connect(self.tools_dialog)
        m.addAction("Aktualizovat yt-dlp").triggered.connect(self.update_ytdlp)
        m.addAction("Podporované weby…").triggered.connect(self.show_sites)
        m.addAction("Seznam webů na GitHubu (yt-dlp)").triggered.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md")))
        m.addSeparator()
        m.addAction("O programu").triggered.connect(self.about)

    def acc_state(self, acc):
        mode = acc.get("mode", "none")
        if mode == "password" and acc.get("user"):
            return f"  —  {acc['user']}"
        if mode == "browser":
            return f"  —  cookies: {acc.get('browser')}"
        if mode == "file" and acc.get("cookiefile"):
            return "  —  cookies.txt"
        return ""

    def rebuild_login_menu(self):
        m = self.m_login
        m.clear()
        groups = (("Televize", [k for k in SHORT_TV]), ("Hostingy", [k for k in SHORT if k not in SHORT_TV]))
        for title, keys in groups:
            sec = m.addAction(title)
            sec.setEnabled(False)
            for i, (key, name, _d, _c, note) in enumerate(BUILTIN):
                if key not in keys:
                    continue
                acc = self.cfg["accounts"][i]
                a = m.addAction(f"{name}…{self.acc_state(acc)}")
                a.setCheckable(True)
                a.setChecked(acc.get("mode", "none") != "none")
                a.triggered.connect(lambda _c, i=i, note=note: self.edit_builtin(i, note))
            if title == "Hostingy":
                m.addAction("☁ Moje úložiště (Google Drive, OneDrive, Mega…)…").triggered.connect(self.storage)
            m.addSeparator()
        sec = m.addAction("Další weby")
        sec.setEnabled(False)
        for i, acc in enumerate(self.cfg["custom"]):
            a = m.addAction(f"{acc['name']}…{self.acc_state(acc)}")
            a.setCheckable(True)
            a.setChecked(acc.get("mode", "none") != "none")
            a.triggered.connect(lambda _c, i=i: self.edit_custom(i))
        m.addAction("➕ Přidat web…").triggered.connect(lambda: self.edit_custom(None))
        m.addAction("📋 Podporované weby…").triggered.connect(self.show_sites)
        m.addSeparator()
        o = self.cfg["other"]
        a = m.addAction(f"Všechny ostatní weby…{self.acc_state(o)}")
        a.setCheckable(True)
        a.setChecked(o.get("mode", "none") != "none")
        a.triggered.connect(self.edit_other)

    def edit_builtin(self, i, note):
        d = AccountDialog(self, self.cfg["accounts"][i], note)
        if d.exec():
            self.cfg["accounts"][i] = d.acc
            save_config(self.cfg)

    def show_sites(self):
        SitesDialog(self).exec()
        self.refresh_table()

    def login_for_site(self, site):
        """Otevře nastavení přihlášení pro web vybraný ze seznamu."""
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
        save_config(self.cfg)
        self.refresh_table()

    def edit_other(self):
        d = AccountDialog(self, self.cfg["other"],
                          "Použije se pro všechny weby, které nemají vlastní nastavení. "
                          "Doporučeno: Bez přihlášení, nebo Cookies z prohlížeče.")
        if d.exec():
            self.cfg["other"] = d.acc
            save_config(self.cfg)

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

    # ---------------- UI
    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(16, 12, 16, 10)
        outer.setSpacing(10)

        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(app_icon().pixmap(44, 44))
        ic.setStyleSheet("background: transparent;")
        head.addWidget(ic)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("title")
        s = QLabel("Videa z 1800+ webů · soubory · hostingy · torrenty · cloudová úložiště")
        s.setObjectName("subtitle")
        tv.addWidget(t)
        tv.addWidget(s)
        head.addLayout(tv)
        head.addStretch()
        for text, tip, fn in (("🔗 Odkazy ze stránky", "Najít odkazy na webové stránce (Ctrl+G)", self.link_grabber),
                              ("☁ Moje úložiště", "Google Drive, OneDrive, Mega, Dropbox… (Ctrl+U)", self.storage)):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            head.addWidget(b)
        outer.addLayout(head)

        c = card()
        cl = QHBoxLayout(c)
        cl.setContentsMargins(12, 10, 12, 10)
        self.badge = QLabel("—")
        self.badge.setObjectName("badge")
        self.badge.setMinimumWidth(80)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.badge)
        self.e_url = QLineEdit()
        self.e_url.setObjectName("url")
        self.e_url.setPlaceholderText("Vložte odkaz – video, soubor, hosting, magnet… (víc odkazů oddělte mezerou)")
        self.e_url.returnPressed.connect(self.add_from_entry)
        self.e_url.textChanged.connect(self.update_badge)
        cl.addWidget(self.e_url, 1)
        b = QPushButton("Přidat do fronty")
        b.setObjectName("primary")
        b.clicked.connect(self.add_from_entry)
        cl.addWidget(b)
        b = QPushButton("Ze schránky")
        b.clicked.connect(self.add_from_clipboard)
        cl.addWidget(b)
        outer.addWidget(c)
        self.update_badge("")

        mid = QSplitter(Qt.Orientation.Horizontal)
        mid.setChildrenCollapsible(False)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(section("Fronta stahování"))
        row.addStretch()
        self.lbl_count = QLabel("")
        self.lbl_count.setObjectName("hint")
        row.addWidget(self.lbl_count)
        ll.addLayout(row)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col, w in ((2, 90), (3, 105), (4, 200)):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(col, w)
        self.table.setColumnWidth(0, 104)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.table_menu)
        self.table.doubleClicked.connect(lambda _i: self.open_dir())
        ll.addWidget(self.table, 1)

        tools = QHBoxLayout()
        tools.setSpacing(2)
        for text, tip, fn in (("▲", "Posunout nahoru", lambda: self.move(-1)),
                              ("▼", "Posunout dolů", lambda: self.move(1)),
                              ("⏸ Pozastavit", "Pozastavit vybrané (Ctrl+P)", self.pause_selected),
                              ("▶ Pokračovat", "Pokračovat / zkusit znovu (Ctrl+R)", self.requeue),
                              ("✕ Odebrat", "Odebrat vybrané (Del)", self.remove_selected),
                              ("Smazat dokončené", "", self.clear_done),
                              ("📂 Složka", "Otevřít složku se staženými", self.open_dir)):
            b = QPushButton(text)
            b.setObjectName("flat")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            tools.addWidget(b)
        tools.addStretch()
        ll.addLayout(tools)
        mid.addWidget(left)
        mid.addWidget(self.build_options())
        mid.setStretchFactor(0, 1)
        mid.setStretchFactor(1, 0)
        mid.setSizes([860, 350])

        self.vsplit = QSplitter(Qt.Orientation.Vertical)
        self.vsplit.setChildrenCollapsible(False)
        self.vsplit.addWidget(mid)
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 6, 0, 0)
        bl.setSpacing(8)
        ctrl = card()
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(12)
        self.btn_start = QPushButton("▶  Spustit frontu")
        self.btn_start.setObjectName("start")
        self.btn_start.clicked.connect(self.start_queue)
        self.btn_stop = QPushButton("■  Zastavit")
        self.btn_stop.setObjectName("stop")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_queue)
        cl.addWidget(self.btn_start)
        cl.addWidget(self.btn_stop)
        pv = QVBoxLayout()
        pv.setSpacing(4)
        self.lbl_now = QLabel("Nic se nestahuje")
        self.lbl_now.setStyleSheet("font-weight: 600;")
        self.lbl_info = QLabel("")
        self.lbl_info.setObjectName("hint")
        self.pbar = QProgressBar()
        self.pbar.setObjectName("big")
        self.pbar.setRange(0, 1000)
        self.pbar.setTextVisible(False)
        pv.addWidget(self.lbl_now)
        pv.addWidget(self.pbar)
        pv.addWidget(self.lbl_info)
        cl.addLayout(pv, 1)
        bl.addWidget(ctrl)
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(5000)
        self.log_box.setPlaceholderText("Výpis stahování…")
        bl.addWidget(self.log_box, 1)
        self.log_box.setVisible(self.cfg.get("show_log", True))
        self.vsplit.addWidget(bottom)
        self.vsplit.setSizes([540, 220])
        outer.addWidget(self.vsplit, 1)

    def build_options(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(340)
        scroll.setMaximumWidth(470)
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        def grid():
            c = card()
            g = QGridLayout(c)
            g.setContentsMargins(12, 12, 12, 12)
            g.setVerticalSpacing(8)
            g.setHorizontalSpacing(8)
            g.setColumnStretch(1, 1)
            lay.addWidget(c)
            return g

        def combo(items):
            cb = QComboBox()
            cb.addItems(items)
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(8)
            return cb

        lay.addWidget(section("Obecné"))
        g = grid()
        self.e_outdir = QLineEdit()
        b = QPushButton("…")
        b.setFixedWidth(36)
        b.setStyleSheet("padding: 4px 0;")
        b.setToolTip("Vybrat složku")
        b.clicked.connect(self.pick_dir)
        hl = QHBoxLayout()
        hl.addWidget(self.e_outdir)
        hl.addWidget(b)
        g.addWidget(QLabel("Složka"), 0, 0)
        g.addLayout(hl, 0, 1)
        self.cb_method = combo(METHODS)
        self.cb_method.setToolTip("Automaticky = program sám pozná video, soubor, hosting nebo torrent")
        g.addWidget(QLabel("Způsob"), 1, 0)
        g.addWidget(self.cb_method, 1, 1)
        self.sp_parallel = QSpinBox()
        self.sp_parallel.setRange(1, 10)
        self.sp_parallel.setSuffix("  najednou")
        self.sp_parallel.valueChanged.connect(lambda v: (self.cfg.__setitem__("parallel", v), self.pump()))
        g.addWidget(QLabel("Souběžně"), 2, 0)
        g.addWidget(self.sp_parallel, 2, 1)
        self.e_rate = QLineEdit()
        self.e_rate.setPlaceholderText("bez omezení (např. 5M)")
        self.e_rate.setToolTip("Limit rychlosti pro každé stahování")
        g.addWidget(QLabel("Limit"), 3, 0)
        g.addWidget(self.e_rate, 3, 1)
        self.ch_auto = QCheckBox("Spustit stahování hned po přidání")
        self.ch_auto.setStyleSheet("background: transparent;")
        g.addWidget(self.ch_auto, 4, 0, 1, 2)

        lay.addWidget(section("Video a zvuk (yt-dlp)"))
        g = grid()
        self.cb_mode = combo(MODES)
        self.cb_quality = combo(QUALITIES)
        self.cb_cont = combo(CONTAINERS)
        self.cb_audio = combo(AUDIOS)
        for r, (lbl, w) in enumerate((("Režim", self.cb_mode), ("Kvalita", self.cb_quality),
                                      ("Kontejner", self.cb_cont), ("Zvuk", self.cb_audio))):
            g.addWidget(QLabel(lbl), r, 0)
            g.addWidget(w, r, 1)
        self.ch_subs = QCheckBox("CZ/SK titulky")
        self.ch_thumb = QCheckBox("Náhled")
        self.ch_meta = QCheckBox("Metadata")
        chk = QHBoxLayout()
        for w in (self.ch_subs, self.ch_thumb, self.ch_meta):
            chk.addWidget(w)
        chk.addStretch()
        g.addLayout(chk, 4, 0, 1, 2)
        self.ch_pl = QCheckBox("Celý playlist / seriál")
        self.ch_pl.setStyleSheet("background: transparent;")
        self.ch_pl.setToolTip("Pokud odkaz vede na seznam videí, stáhnou se všechna.")
        g.addWidget(self.ch_pl, 5, 0, 1, 2)
        self.e_template = QLineEdit()
        self.e_template.setToolTip("Šablona yt-dlp, např. %(series)s/%(title)s.%(ext)s")
        g.addWidget(QLabel("Název"), 6, 0)
        g.addWidget(self.e_template, 6, 1)
        self.e_extra = QLineEdit()
        self.e_extra.setPlaceholderText("další parametry yt-dlp")
        g.addWidget(QLabel("Parametry"), 7, 0)
        g.addWidget(self.e_extra, 7, 1)
        self.cb_mode.currentTextChanged.connect(self.update_mode)

        lay.addWidget(section("Soubory a hostingy"))
        g = grid()
        self.ch_aria = QCheckBox("Rychlé stahování přes aria2c")
        self.ch_aria.setStyleSheet("background: transparent;")
        self.ch_aria.setToolTip("Více spojení na jeden soubor, navazování, torrenty")
        g.addWidget(self.ch_aria, 0, 0, 1, 2)
        self.sp_conn = QSpinBox()
        self.sp_conn.setRange(1, 16)
        self.sp_conn.setSuffix("  spojení")
        g.addWidget(QLabel("Na soubor"), 1, 0)
        g.addWidget(self.sp_conn, 1, 1)
        self.ch_extract = QCheckBox("Rozbalit archivy po stažení")
        self.ch_extract.setStyleSheet("background: transparent;")
        self.ch_extdel = QCheckBox("Smazat archiv po rozbalení")
        self.ch_extdel.setStyleSheet("background: transparent;")
        g.addWidget(self.ch_extract, 2, 0, 1, 2)
        g.addWidget(self.ch_extdel, 3, 0, 1, 2)
        self.ch_extract.toggled.connect(self.ch_extdel.setEnabled)
        if not self.tools.get("aria2c"):
            self.ch_aria.setEnabled(False)
            self.ch_aria.setText("aria2c není nainstalovaný")
            self.sp_conn.setEnabled(False)

        hint = QLabel("Přihlášení k webům a hostingům najdete v menu Přihlášení, "
                      "cloudové disky pod tlačítkem ☁ Moje úložiště.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        scroll.setWidget(wrap)
        return scroll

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
        self.sp_parallel.setValue(int(self.cfg.get("parallel", 3)))
        self.ch_auto.setChecked(self.cfg.get("auto_start", False))
        self.update_mode()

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
            "aria2": self.ch_aria.isChecked() or not self.tools.get("aria2c") and self.cfg["opts"]["aria2"],
            "connections": self.sp_conn.value(), "extract": self.ch_extract.isChecked(),
            "extract_delete": self.ch_extdel.isChecked(),
        }

    def update_mode(self, *_):
        video = self.cb_mode.currentText() == "Video"
        for w in (self.cb_quality, self.cb_cont, self.ch_subs):
            w.setEnabled(video)

    # ---------------- motiv
    def theme(self):
        return THEMES[self.cfg.get("theme", "dark")]

    def apply_theme(self):
        app = QApplication.instance()
        t = self.theme()
        pal = QPalette()
        for role, key in ((QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "input"),
                          (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.WindowText, "text"),
                          (QPalette.ColorRole.Button, "card"), (QPalette.ColorRole.ButtonText, "text"),
                          (QPalette.ColorRole.Highlight, "accent"),
                          (QPalette.ColorRole.AlternateBase, "panel"),
                          (QPalette.ColorRole.PlaceholderText, "sub")):
            pal.setColor(role, QColor(t[key]))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
        app.setPalette(pal)
        app.setStyleSheet(stylesheet(t))
        self.update_badge(self.e_url.text())
        self.refresh_table()

    def set_theme(self, th):
        self.cfg["theme"] = th
        self.apply_theme()
        save_config(self.cfg)

    def toggle_log(self, on):
        self.log_box.setVisible(on)
        self.cfg["show_log"] = on

    def toggle_clip(self, on):
        self.cfg["watch_clipboard"] = on
        self.clip_last = QApplication.clipboard().text()
        save_config(self.cfg)
        self.statusBar().showMessage("Sledování schránky zapnuto – zkopírované odkazy se přidají samy"
                                     if on else "Sledování schránky vypnuto", 5000)

    # ---------------- rozpoznání zdroje
    def classify(self, url):
        """(popisek, barva) pro odznak – bez síťových dotazů."""
        if url.startswith("rclone:"):
            return "Úložiště", "#8957e5"
        if url.startswith("magnet:") or url.lower().split("?")[0].endswith(".torrent"):
            return "Torrent", "#6f42c1"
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
            return name[:1].upper() + name[1:12], "#5b6b8c"
        if S.looks_like_file(url):
            return "Soubor", "#2da44e"
        name = h.split(".")[-2] if h.count(".") >= 1 else (h or "web")
        return name[:1].upper() + name[1:12], "#6e7681"

    def update_badge(self, text):
        url = text.strip().split()[0] if text.strip() else ""
        if not url:
            self.badge.setText("odkaz")
            self.badge.setStyleSheet(f"background: {self.theme()['border']};")
            return
        name, color = self.classify(url)
        self.badge.setText(name)
        self.badge.setStyleSheet(f"background: {color};")

    # ---------------- přidávání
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
                self.statusBar().showMessage("Nebyl nalezen žádný platný odkaz", 5000)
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
        self.statusBar().showMessage(f"Přidáno do fronty: {n}", 4000)
        self.save_all()
        if n and (self.cfg.get("auto_start") or self.running):
            self.start_queue() if not self.running else self.pump()
        return n

    def add_from_entry(self):
        t = self.e_url.text().strip()
        if t and self.add_urls(t):
            self.e_url.clear()

    def add_from_clipboard(self):
        self.add_urls(QApplication.clipboard().text())

    def on_clipboard(self):
        if not self.cfg.get("watch_clipboard") or self.ignore_clip:
            return
        text = QApplication.clipboard().text()
        if not text or text == self.clip_last:
            return
        self.clip_last = text
        n = self.add_urls(text, quiet=True)
        if n:
            self.statusBar().showMessage(f"Ze schránky přidáno: {n}", 5000)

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

    # ---------------- tabulka
    def status_color(self, st):
        t = self.theme()
        return {"Hotovo": t["ok"], "Chyba": t["err"], "Zastaveno": t["warn"], "Pozastaveno": t["warn"],
                "Stahuje": t["accent"], "Zpracovává": t["accent"], "Rozbaluje": t["accent"],
                "Zjišťuji…": t["accent"]}.get(st, t["sub"])

    def tooltip(self, it):
        tip = it["url"]
        if it.get("kind") == "Video" or it["opts"].get("method") == "Video (yt-dlp)":
            tip += "\n" + summary(it["opts"])
        tip += "\nSložka: " + it["opts"]["outdir"]
        if it.get("msg") and it["status"] == "Chyba":
            tip += "\n\nChyba: " + it["msg"]
        return tip

    def refresh_table(self):
        if not hasattr(self, "table"):
            return
        sel = set(self.selected_ids())
        self.table.setRowCount(len(self.items))
        for r, it in enumerate(self.items):
            name, color = self.classify(it["url"])
            if it.get("kind") in ("Video", "Soubor") and name in ("Soubor",):
                pass
            b = QLabel(name)
            b.setObjectName("badge")
            b.setAlignment(Qt.AlignmentFlag.AlignCenter)
            b.setStyleSheet(f"background: {color}; margin: 8px 4px; padding: 1px 4px; font-size: 8.5pt;")
            self.table.setCellWidget(r, 0, b)
            ti = QTableWidgetItem(it["title"] or urllib.parse.unquote(it["url"]))
            ti.setData(Qt.ItemDataRole.UserRole, it["id"])
            ti.setToolTip(self.tooltip(it))
            if it["title"]:
                f = ti.font()
                f.setBold(True)
                ti.setFont(f)
            self.table.setItem(r, 1, ti)
            zi = QTableWidgetItem(it.get("size", ""))
            zi.setForeground(QColor(self.theme()["sub"]))
            self.table.setItem(r, 2, zi)
            si = QTableWidgetItem(it["status"])
            si.setForeground(QColor(self.status_color(it["status"])))
            si.setToolTip(it.get("msg", ""))
            f = si.font()
            f.setBold(True)
            si.setFont(f)
            self.table.setItem(r, 3, si)
            self.set_progress_cell(r, it)
            if it["id"] in sel:
                self.table.selectRow(r)
        self.update_count()

    def update_count(self):
        if not self.items:
            self.lbl_count.setText("")
            return
        c = lambda st: sum(i["status"] == st for i in self.items)  # noqa: E731
        act = sum(i["status"] in ACTIVE for i in self.items)
        self.lbl_count.setText(f"{len(self.items)} položek · stahuje {act} · čeká {c('Čeká')} · "
                               f"hotovo {c('Hotovo')}" + (f" · chyby {c('Chyba')}" if c("Chyba") else ""))

    def set_progress_cell(self, r, it):
        wrap = self.table.cellWidget(r, 4)
        if wrap is None or not hasattr(wrap, "pb"):
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.pb = QProgressBar()
            wrap.pb.setRange(0, 1000)
            lay = QVBoxLayout(wrap)
            lay.setContentsMargins(6, 9, 8, 9)
            lay.addWidget(wrap.pb)
            self.table.setCellWidget(r, 4, wrap)
        pb = wrap.pb
        pb.setValue(int(it["pct"] * 10))
        st = it["status"]
        if st == "Stahuje":
            txt = f"{it['pct']:.0f} %"
            if it.get("speed"):
                txt += f" · {it['speed']}"
            if it.get("eta"):
                txt += f" · {it['eta']}"
        elif st == "Zjišťuji…":
            txt = "zjišťuji…"
        elif st == "Zpracovává":
            txt = "slučuji…"
        elif st == "Rozbaluje":
            txt = f"rozbaluji {it['pct']:.0f} %"
        elif st == "Hotovo":
            txt = "100 %"
        elif st == "Čeká":
            txt = "—"
        else:
            txt = f"{it['pct']:.0f} %"
        pb.setFormat(txt)

    def row_of(self, iid):
        for r, it in enumerate(self.items):
            if it["id"] == iid:
                return r, it
        return None, None

    def update_row(self, iid):
        r, it = self.row_of(iid)
        if r is None or r >= self.table.rowCount():
            return
        ti = self.table.item(r, 1)
        if ti:
            if it["title"]:
                ti.setText(it["title"])
                f = ti.font()
                f.setBold(True)
                ti.setFont(f)
            ti.setToolTip(self.tooltip(it))
        zi = self.table.item(r, 2)
        if zi:
            zi.setText(it.get("size", ""))
        si = self.table.item(r, 3)
        if si:
            si.setText(it["status"])
            si.setForeground(QColor(self.status_color(it["status"])))
            si.setToolTip(it.get("msg", ""))
        self.set_progress_cell(r, it)

    def selected_ids(self):
        ids = []
        sm = self.table.selectionModel() if hasattr(self, "table") else None
        for idx in sm.selectedRows() if sm else []:
            it = self.table.item(idx.row(), 1)
            if it:
                ids.append(it.data(Qt.ItemDataRole.UserRole))
        return ids

    def sel_items(self):
        ids = set(self.selected_ids())
        return [it for it in self.items if it["id"] in ids]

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
        sel = set(self.selected_ids())
        for iid in sel:
            if iid in self.tasks:
                self.pausing.add(iid)
                self.tasks[iid].stop()
        self.items = [it for it in self.items if it["id"] not in sel]
        self.table.clearSelection()
        self.refresh_table()
        self.save_all()

    def pause_selected(self):
        for it in self.sel_items():
            if it["id"] in self.tasks:
                self.pausing.add(it["id"])
                self.tasks[it["id"]].stop()
            elif it["status"] == "Čeká":
                it["status"] = "Pozastaveno"
                self.update_row(it["id"])
        self.update_count()
        self.schedule_save()

    def requeue(self):
        n = 0
        for it in self.sel_items():
            if it["status"] in ("Chyba", "Zastaveno", "Hotovo", "Pozastaveno"):
                it.update(status="Čeká", speed="", eta="", msg="")
                if it["pct"] >= 100:
                    it["pct"] = 0.0
                self.update_row(it["id"])
                n += 1
        self.update_count()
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
        items = self.sel_items()
        if not items:
            return
        m = QMenu(self)
        m.addAction("▶  Pokračovat / znovu", self.requeue)
        m.addAction("⏸  Pozastavit", self.pause_selected)
        m.addSeparator()
        m.addAction("▲  Nahoru", lambda: self.move(-1))
        m.addAction("▼  Dolů", lambda: self.move(1))
        m.addSeparator()
        m.addAction("Kopírovat odkaz", self.copy_link)
        m.addAction("Otevřít v prohlížeči", self.open_link)
        m.addAction("Otevřít složku", self.open_dir)
        if len(items) == 1 and items[0].get("path") and os.path.exists(items[0]["path"]):
            m.addAction("Otevřít soubor", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(items[0]["path"])))
        if len(items) == 1 and items[0]["url"].startswith("http"):
            m.addAction("🔗 Odkazy z této stránky…", lambda: self.grab_from(items[0]["url"]))
        m.addSeparator()
        m.addAction("✕  Odebrat", self.remove_selected)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def grab_from(self, url):
        d = LinkGrabberDialog(self, url)
        if d.exec() and d.chosen:
            self.add_urls(d.chosen)

    def copy_link(self):
        self.ignore_clip = True
        QApplication.clipboard().setText("\n".join(it["url"] for it in self.sel_items()))
        QTimer.singleShot(300, lambda: setattr(self, "ignore_clip", False))
        self.clip_last = QApplication.clipboard().text()

    def open_link(self):
        for it in self.sel_items()[:5]:
            if it["url"].startswith("http"):
                QDesktopServices.openUrl(QUrl(it["url"]))

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Složka pro stahování", self.e_outdir.text())
        if d:
            self.e_outdir.setText(d)

    def open_dir(self):
        items = self.sel_items()
        d = items[0]["opts"]["outdir"] if items else self.e_outdir.text().strip()
        if os.path.isdir(d):
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        else:
            self.statusBar().showMessage("Složka zatím neexistuje", 4000)

    # ---------------- správce stahování (souběžně, vlákna)
    def start_queue(self):
        if not any(it["status"] == "Čeká" for it in self.items):
            if self.e_url.text().strip():
                self.add_from_entry()
            if not any(it["status"] == "Čeká" for it in self.items):
                if not self.tasks:
                    self.statusBar().showMessage("Ve frontě nic nečeká", 4000)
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
            if len(self.tasks) >= limit:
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
        t.start()

    def on_progress(self, iid, pct, speed, eta, size):
        _r, it = self.row_of(iid)
        if not it:
            return
        it["pct"] = pct
        it["speed"], it["eta"] = speed, eta
        if size:
            it["size"] = size
        if it["status"] == "Zjišťuji…":
            it["status"] = "Stahuje"
        self.update_row(iid)

    def on_titled(self, iid, title, kind):
        _r, it = self.row_of(iid)
        if not it:
            return
        if title:
            it["title"] = title
        if kind:
            it["kind"] = kind
        self.update_row(iid)

    def on_status(self, iid, st):
        _r, it = self.row_of(iid)
        if it:
            it["status"] = st
            self.update_row(iid)

    def on_done(self, iid, res, msg):
        self.tasks.pop(iid, None)
        _r, it = self.row_of(iid)
        if it:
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
        msg = f"Hotovo: {self.ok}  ·  Chyby: {self.err}"
        self.lbl_now.setText("Nic se nestahuje")
        self.lbl_info.setText(msg)
        self.statusBar().showMessage(msg)
        self.save_all()
        if was and (self.ok or self.err):
            QApplication.alert(self)
            if self.err:
                QMessageBox.warning(self, APP_NAME, msg + "\n\nPodrobnosti u položky (najetím myší) "
                                    "a ve výpisu stahování.")

    def update_summary(self):
        act = [it for it in self.items if it["id"] in self.tasks]
        if not act:
            return
        speed = sum(parse_speed(it.get("speed", "")) for it in act)
        avg = sum(it["pct"] for it in act) / len(act)
        self.pbar.setValue(int(avg * 10))
        names = ", ".join((it["title"] or it["url"])[:40] for it in act[:2])
        more = f" a další {len(act) - 2}" if len(act) > 2 else ""
        self.lbl_now.setText(f"Stahuje se {len(act)}: {names}{more}")
        waiting = sum(it["status"] == "Čeká" for it in self.items)
        self.lbl_info.setText(f"Celkem {S.human(speed)}/s  ·  čeká {waiting}  ·  hotovo {self.ok}"
                              + (f"  ·  chyby {self.err}" if self.err else ""))

    def log(self, text):
        self.log_box.moveCursor(self.log_box.textCursor().MoveOperation.End)
        self.log_box.insertPlainText(text)
        self.log_box.ensureCursorVisible()

    # ---------------- uložení fronty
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
            self.statusBar().showMessage(f"Obnovena fronta – čeká {waiting} položek (F5 = spustit)")

    def save_all(self):
        self.cfg["opts"] = self.current_opts()
        self.cfg["parallel"] = self.sp_parallel.value()
        self.cfg["auto_start"] = self.ch_auto.isChecked()
        save_config(self.cfg)
        self.save_queue()

    # ---------------- ostatní
    def update_ytdlp(self):
        exe = bundled("yt-dlp") or shutil.which("yt-dlp")
        if exe and (FROZEN or bundled("yt-dlp") or not exe.startswith(os.path.dirname(sys.executable))):
            cmd = [exe, "-U"]
        else:
            cmd = [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]
            if os.name != "nt" and sys.prefix == sys.base_prefix:
                cmd.insert(4, "--user")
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
                          "<p>Souběžné stahování, navazování, rozbalování archivů, odkazy ze stránky, "
                          "sledování schránky.</p>"
                          "<p>Autor: Marek Chromý · github.com/krovak1</p>")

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
        e.accept()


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
