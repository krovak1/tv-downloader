# TV Downloader

Stahování videí přes **yt-dlp** s přehledným GUI (PyQt6, tmavý/světlý motiv).

- **iPrima** (s přihlášením), **Česká televize – iVysílání**, **STVR (RTVS) archív**
- a **všechny další weby**, které yt-dlp podporuje (YouTube, Vimeo, …)
- fronta stahování (pořadí, opakování, zastavení), přetažení odkazů do okna
- volby: video / jen zvuk, kvalita, mkv/mp4, CZ/SK dabing, všechny zvukové stopy, CZ/SK titulky,
  náhled, metadata, celé playlisty a seriály, limit rychlosti, vlastní parametry
- **menu Přihlášení**: každá služba zvlášť – jméno a heslo, cookies z prohlížeče nebo cookies.txt;
  vlastní weby přidáte přes „Přidat web…“
- **seznam podporovaných webů** (Přihlášení → Podporované weby…): vyhledávání mezi ~900 weby,
  u každého je vidět, zda umí přihlášení jménem a heslem; jedním klikem nastavíte přihlášení.
  Seznam lze aktualizovat z nainstalovaného yt-dlp (`seznam_webu.py`).

## Balíčky
Po každém nahrání na GitHub se balíčky sestaví automaticky (GitHub Actions) a objeví se
v **Releases** jako verze podle `APP_VERSION` v `tv_downloader.py`. Novou verzi vydáte
zvýšením `APP_VERSION`; stejná verze se jen přepíše novým sestavením.

Ruční sestavení:
- **Linux (.deb, .rpm):** `./build_linux.sh` → složka `dist/`
  (Fedora: `sudo dnf install rpm-build dpkg`, Debian/Ubuntu: `sudo apt install dpkg-dev rpm`)
- **Windows (.exe instalátor + přenosný zip):** `build_windows.bat` → složka `dist/`
  (potřeba Python a NSIS: `winget install NSIS.NSIS`; yt-dlp a ffmpeg se stáhnou a přibalí samy)

Balíčky neobsahují soubor `prihlaseni.json` – přihlášení se nastaví v menu Přihlášení.

## Spuštění bez instalace
- Linux: `./spustit.sh` (doinstaluje PyQt6 a yt-dlp)
- Windows: `spustit.bat`

Potřeba je také **ffmpeg** (slučování videa a zvuku).

Nastavení je uložené v `~/.config/tv-downloader/config.json` (Windows: `%APPDATA%\tv-downloader`).

Obsah ČT a STVR je částečně omezen na ČR/SR (geoblokace). Stahujte pouze pro osobní potřebu.
