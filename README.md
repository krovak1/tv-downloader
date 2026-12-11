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

## Spuštění
- Linux: `./spustit.sh` (doinstaluje PyQt6 a yt-dlp)
- Windows: `spustit.bat`

Potřeba je také **ffmpeg** (slučování videa a zvuku).

Nastavení je uložené v `~/.config/tv-downloader/config.json` (Windows: `%APPDATA%\tv-downloader`).

Obsah ČT a STVR je částečně omezen na ČR/SR (geoblokace). Stahujte pouze pro osobní potřebu.
