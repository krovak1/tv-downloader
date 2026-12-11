#!/usr/bin/env bash
# Nahraje projekt na GitHub (krovak1/tv-downloader)
cd "$(dirname "$(readlink -f "$0")")" || exit 1

REPO="tv-downloader"
USER_GH="krovak1"
MSG="${1:-Aktualizace $(date '+%Y-%m-%d %H:%M')}"

command -v git >/dev/null || { echo "Chybí git."; exit 1; }

if [ ! -d .git ]; then
    git init -b main
    printf '__pycache__/\n*.pyc\nprihlaseni.json\n' > .gitignore
fi

grep -qx "prihlaseni.json" .gitignore 2>/dev/null || echo "prihlaseni.json" >> .gitignore
git add -A
git commit -m "$MSG" || echo "Žádné změny k uložení."

if ! git remote get-url origin >/dev/null 2>&1; then
    if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
        gh repo view "$USER_GH/$REPO" >/dev/null 2>&1 \
          || gh repo create "$USER_GH/$REPO" --public \
               --description "Stahování z iPrima, ČT, STVR a dalších webů přes yt-dlp (PyQt6)"
    fi
    git remote add origin "https://github.com/$USER_GH/$REPO.git"
fi

git push -u origin main && echo "✔ Nahráno: https://github.com/$USER_GH/$REPO"
