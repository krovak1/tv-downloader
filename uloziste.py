# -*- coding: utf-8 -*-
"""Cloudová úložiště přes rclone – přidání účtu (přihlášení), procházení a výběr ke stažení."""

import json
import os
import shutil
import subprocess

from PyQt6.QtCore import Qt, QProcess
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit, QPushButton, QComboBox,
    QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QMessageBox, QSplitter, QWidget, QPlainTextEdit, QDialogButtonBox, QStackedWidget, QInputDialog)

from stahovani import human

# typ rclone, název, způsob přihlášení, pole
STORAGE_TYPES = [
    ("drive", "Google Drive", "oauth", []),
    ("onedrive", "Microsoft OneDrive", "oauth", []),
    ("dropbox", "Dropbox", "oauth", []),
    ("pcloud", "pCloud", "oauth", []),
    ("box", "Box", "oauth", []),
    ("yandex", "Yandex Disk", "oauth", []),
    ("mega", "Mega", "fields", [("user", "E-mail"), ("pass", "Heslo")]),
    ("webdav", "WebDAV (Nextcloud, ownCloud…)", "fields",
     [("url", "Adresa (URL)"), ("user", "Uživatel"), ("pass", "Heslo")]),
    ("sftp", "SFTP / SSH server", "fields",
     [("host", "Server"), ("user", "Uživatel"), ("pass", "Heslo"), ("port", "Port (22)")]),
    ("ftp", "FTP server", "fields",
     [("host", "Server"), ("user", "Uživatel"), ("pass", "Heslo"), ("port", "Port (21)")]),
    ("smb", "Síťový disk (Samba / Windows)", "fields",
     [("host", "Server"), ("user", "Uživatel"), ("pass", "Heslo")]),
]
TYPE_NAMES = {t: n for t, n, _m, _f in STORAGE_TYPES}


def rclone_path(bundled=None):
    return bundled or shutil.which("rclone")


def open_terminal(cmd):
    """Spustí příkaz v terminálu (pro pokročilé nastavení rclone)."""
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", "rclone", "cmd", "/k"] + cmd)
        return True
    for term, args in (("konsole", ["-e"]), ("gnome-terminal", ["--"]), ("xfce4-terminal", ["-x"]),
                       ("kitty", []), ("alacritty", ["-e"]), ("xterm", ["-e"])):
        if shutil.which(term):
            subprocess.Popen([term] + args + cmd)
            return True
    return False


class AddStorageDialog(QDialog):
    """Přidání úložiště – OAuth přes prohlížeč, nebo jméno a heslo."""

    def __init__(self, parent, rclone):
        super().__init__(parent)
        self.rclone = rclone
        self.proc = None
        self.created = None
        self.setWindowTitle("Přidat úložiště")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        t = QLabel("Přidat úložiště")
        t.setObjectName("title")
        lay.addWidget(t)
        form = QFormLayout()
        self.cb_type = QComboBox()
        for typ, name, _m, _f in STORAGE_TYPES:
            self.cb_type.addItem(name, typ)
        self.e_name = QLineEdit()
        self.e_name.setPlaceholderText("např. mujdisk")
        form.addRow("Služba:", self.cb_type)
        form.addRow("Pojmenování:", self.e_name)
        lay.addLayout(form)

        self.stack = QStackedWidget()
        self.fields = {}
        for typ, _name, mode, fields in STORAGE_TYPES:
            w = QWidget()
            f = QFormLayout(w)
            f.setContentsMargins(0, 0, 0, 0)
            if mode == "oauth":
                h = QLabel("Po kliknutí na „Přihlásit“ se otevře prohlížeč, kde se přihlásíte "
                           "a povolíte přístup. Heslo se do aplikace nezadává.")
                h.setObjectName("hint")
                h.setWordWrap(True)
                f.addRow(h)
            for key, label in fields:
                e = QLineEdit()
                if key == "pass":
                    e.setEchoMode(QLineEdit.EchoMode.Password)
                self.fields[(typ, key)] = e
                f.addRow(label + ":", e)
            self.stack.addWidget(w)
        lay.addWidget(self.stack)
        self.cb_type.currentIndexChanged.connect(self.type_changed)

        self.out = QPlainTextEdit()
        self.out.setObjectName("log")
        self.out.setReadOnly(True)
        self.out.setMaximumHeight(120)
        self.out.hide()
        lay.addWidget(self.out)

        row = QHBoxLayout()
        adv = QPushButton("Pokročilé (rclone config)")
        adv.setToolTip("Otevře interaktivní nastavení rclone v terminálu – všechny typy úložišť")
        adv.clicked.connect(self.advanced)
        row.addWidget(adv)
        row.addStretch()
        cancel = QPushButton("Zrušit")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.btn_ok = QPushButton("Přihlásit")
        self.btn_ok.setObjectName("primary")
        self.btn_ok.clicked.connect(self.create)
        row.addWidget(self.btn_ok)
        lay.addLayout(row)
        self.type_changed()

    def type_changed(self, *_):
        self.stack.setCurrentIndex(self.cb_type.currentIndex())
        typ = self.cb_type.currentData()
        if not self.e_name.text() or self.e_name.text() in TYPE_NAMES:
            self.e_name.setText(typ)

    def advanced(self):
        if not open_terminal([self.rclone, "config"]):
            QMessageBox.information(self, "rclone", "Spusťte v terminálu:  rclone config")
        self.reject()

    def create(self):
        name = "".join(c for c in self.e_name.text().strip() if c.isalnum() or c in "-_")
        if not name:
            QMessageBox.warning(self, "Chyba", "Zadejte pojmenování úložiště.")
            return
        typ = self.cb_type.currentData()
        mode = [m for t, _n, m, _f in STORAGE_TYPES if t == typ][0]
        args = ["config", "create", name, typ]
        for (t, key), e in self.fields.items():
            if t == typ and e.text().strip():
                args += [key, e.text().strip() if key != "pass" else e.text()]
        if mode == "fields":
            if any(t == typ and k in ("user", "host", "url") and not e.text().strip()
                   for (t, k), e in self.fields.items()):
                QMessageBox.warning(self, "Chyba", "Vyplňte všechny údaje.")
                return
            args.append("--obscure")
        self.out.show()
        self.out.setPlainText("Otevírám prohlížeč – dokončete přihlášení…\n" if mode == "oauth"
                              else "Ukládám…\n")
        self.btn_ok.setEnabled(False)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(lambda: self.out.appendPlainText(
            bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace").rstrip()))
        self.proc.finished.connect(lambda code, _s: self.done_create(code, name))
        self.proc.start(self.rclone, args)

    def done_create(self, code, name):
        self.btn_ok.setEnabled(True)
        if code == 0:
            self.created = name
            self.accept()
        else:
            self.out.appendPlainText("✖ Přihlášení se nepovedlo.")

    def reject(self):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
        super().reject()


class StorageDialog(QDialog):
    """Procházení úložišť a výběr souborů/složek ke stažení."""

    def __init__(self, main, rclone):
        super().__init__(main)
        self.main = main
        self.rclone = rclone
        self.remote = None
        self.path = ""
        self.proc = None
        self.chosen = []        # [(cesta, je_slozka)]
        self.setWindowTitle("Moje úložiště (rclone)")
        self.resize(940, 600)
        lay = QVBoxLayout(self)
        t = QLabel("Moje úložiště")
        t.setObjectName("title")
        lay.addWidget(t)
        h = QLabel("Cloudové disky a servery, ke kterým jste přihlášeni. Vyberte soubory nebo "
                   "celé složky a přidejte je do fronty.")
        h.setObjectName("hint")
        h.setWordWrap(True)
        lay.addWidget(h)

        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.lst = QListWidget()
        self.lst.currentItemChanged.connect(self.remote_changed)
        ll.addWidget(self.lst, 1)
        br = QHBoxLayout()
        b = QPushButton("➕ Přidat")
        b.setObjectName("primary")
        b.clicked.connect(self.add_remote)
        br.addWidget(b)
        b = QPushButton("Odebrat")
        b.clicked.connect(self.del_remote)
        br.addWidget(b)
        ll.addLayout(br)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        nav = QHBoxLayout()
        self.btn_up = QPushButton("⬆ Nahoru")
        self.btn_up.clicked.connect(self.go_up)
        nav.addWidget(self.btn_up)
        self.lbl_path = QLabel("")
        self.lbl_path.setStyleSheet("font-weight: 600; background: transparent;")
        nav.addWidget(self.lbl_path, 1)
        b = QPushButton("↻")
        b.setToolTip("Obnovit")
        b.clicked.connect(self.load_dir)
        nav.addWidget(b)
        rl.addLayout(nav)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Název", "Velikost", "Změněno"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 100)
        self.table.setColumnWidth(2, 140)
        self.table.doubleClicked.connect(self.open_entry)
        rl.addWidget(self.table, 1)
        self.lbl_state = QLabel("")
        self.lbl_state.setObjectName("hint")
        rl.addWidget(self.lbl_state)
        split.addWidget(right)
        split.setSizes([220, 720])
        lay.addWidget(split, 1)

        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("Zavřít")
        b.clicked.connect(self.reject)
        row.addWidget(b)
        b = QPushButton("⬇ Přidat vybrané do fronty")
        b.setObjectName("primary")
        b.clicked.connect(self.take)
        row.addWidget(b)
        lay.addLayout(row)
        self.load_remotes()

    # --- úložiště
    def run(self, args, done):
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
        p = QProcess(self)
        p.finished.connect(lambda code, _s: done(code, bytes(p.readAllStandardOutput()).decode(
            "utf-8", "replace"), bytes(p.readAllStandardError()).decode("utf-8", "replace")))
        self.proc = p
        p.start(self.rclone, args)

    def load_remotes(self, select=None):
        def done(code, out, err):
            self.lst.clear()
            for line in out.splitlines():
                if ":" not in line:
                    continue
                name, typ = line.split(":", 1)
                typ = typ.strip()
                it = QListWidgetItem(f"{name}\n{TYPE_NAMES.get(typ, typ)}")
                it.setData(Qt.ItemDataRole.UserRole, name)
                self.lst.addItem(it)
                if name == select:
                    self.lst.setCurrentItem(it)
            if not self.lst.count():
                self.lbl_state.setText("Zatím nemáte žádné úložiště. Klikněte na „➕ Přidat“.")
            elif not self.lst.currentItem():
                self.lst.setCurrentRow(0)
        self.run(["listremotes", "--long"], done)

    def remote_changed(self, cur, _prev):
        if not cur:
            return
        self.remote = cur.data(Qt.ItemDataRole.UserRole)
        self.path = ""
        self.load_dir()

    def add_remote(self):
        d = AddStorageDialog(self, self.rclone)
        if d.exec() and d.created:
            self.load_remotes(select=d.created)
        else:
            self.load_remotes()

    def del_remote(self):
        it = self.lst.currentItem()
        if not it:
            return
        name = it.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "Odebrat", f"Odebrat úložiště „{name}“ z rclone?\n"
                                "(Soubory v cloudu zůstanou.)") == QMessageBox.StandardButton.Yes:
            self.run(["config", "delete", name], lambda *_: self.load_remotes())

    # --- procházení
    def full(self, name=""):
        p = "/".join(x for x in (self.path, name) if x)
        return f"{self.remote}:{p}"

    def load_dir(self):
        if not self.remote:
            return
        self.lbl_path.setText(self.full() or "")
        self.btn_up.setEnabled(bool(self.path))
        self.lbl_state.setText("Načítám…")
        self.table.setRowCount(0)

        def done(code, out, err):
            if code != 0:
                low = err.lower()
                if "token" in low or "reconnect" in low or "oauth" in low:
                    msg = ("✖ Přihlášení chybí nebo vypršelo – odeberte úložiště a přidejte ho znovu "
                           "(nebo v terminálu: rclone config reconnect " + self.remote + ":)")
                elif "directory not found" in low:
                    msg = "✖ Složka neexistuje"
                else:
                    msg = "✖ " + (err.strip().splitlines() or ["Chyba"])[-1][-200:]
                self.lbl_state.setText(msg)
                return
            try:
                items = json.loads(out or "[]")
            except ValueError:
                items = []
            items.sort(key=lambda x: (not x.get("IsDir"), x.get("Name", "").lower()))
            self.table.setRowCount(len(items))
            for r, e in enumerate(items):
                n = QTableWidgetItem(("📁 " if e.get("IsDir") else "📄 ") + e.get("Name", ""))
                n.setData(Qt.ItemDataRole.UserRole, e)
                self.table.setItem(r, 0, n)
                self.table.setItem(r, 1, QTableWidgetItem("" if e.get("IsDir") else human(e.get("Size", 0))))
                self.table.setItem(r, 2, QTableWidgetItem((e.get("ModTime") or "")[:16].replace("T", " ")))
            self.lbl_state.setText(f"{len(items)} položek · dvojklik otevře složku · "
                                   "vyberte více položek s Ctrl/Shift")
        self.run(["lsjson", self.full(), "--max-depth", "1", "--no-mimetype"], done)

    def open_entry(self, idx):
        e = self.table.item(idx.row(), 0).data(Qt.ItemDataRole.UserRole)
        if e.get("IsDir"):
            self.path = "/".join(x for x in (self.path, e["Name"]) if x)
            self.load_dir()

    def go_up(self):
        self.path = "/".join(self.path.split("/")[:-1])
        self.load_dir()

    def take(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows:
            QMessageBox.information(self, "Úložiště", "Vyberte soubory nebo složky.")
            return
        for r in rows:
            e = self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)
            self.chosen.append((self.full(e["Name"]), bool(e.get("IsDir"))))
        self.accept()
