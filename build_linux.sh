#!/usr/bin/env bash
# TV Downloader – sestavení balíčků .deb a .rpm (Python skripty + systémové PyQt6)
# Fedora:  sudo dnf install rpm-build dpkg      (pro oba balíčky)
# Debian/Ubuntu:  sudo apt install dpkg-dev rpm
set -e
cd "$(dirname "$(readlink -f "$0")")"

NAME="tv-downloader"
VERSION="$(grep -m1 '^APP_VERSION' tv_downloader.py | cut -d'"' -f2)"
RELEASE="1"
DIST="$PWD/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$DIST"

echo "== TV Downloader $VERSION =="

# --- společný strom souborů ---------------------------------------------------
ROOT="$WORK/root"
install -Dm755 tv_downloader.py      "$ROOT/opt/$NAME/tv_downloader.py"
install -Dm644 seznam_webu.py        "$ROOT/opt/$NAME/seznam_webu.py"
install -Dm644 weby.json             "$ROOT/opt/$NAME/weby.json"
install -Dm644 packaging/icon.png    "$ROOT/usr/share/icons/hicolor/256x256/apps/$NAME.png"
install -Dm644 packaging/icon.png    "$ROOT/usr/share/pixmaps/$NAME.png"

install -d "$ROOT/usr/bin"
cat > "$ROOT/usr/bin/$NAME" <<EOF
#!/bin/sh
exec python3 /opt/$NAME/tv_downloader.py "\$@"
EOF
chmod 755 "$ROOT/usr/bin/$NAME"

install -d "$ROOT/usr/share/applications"
cat > "$ROOT/usr/share/applications/$NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TV Downloader
GenericName=Stahování videí
Comment=Stahování z iPrima, České televize, STVR a dalších webů přes yt-dlp
Exec=$NAME %U
Icon=$NAME
Terminal=false
Categories=AudioVideo;Video;Network;
Keywords=yt-dlp;iprima;ivysilani;stvr;youtube;video;download;
StartupWMClass=tv-downloader
EOF

BUILT=0

# --- DEB ----------------------------------------------------------------------
if command -v dpkg-deb >/dev/null 2>&1; then
    D="$WORK/deb"
    cp -a "$ROOT" "$D"
    mkdir -p "$D/DEBIAN"
    SIZE=$(du -sk "$D" | cut -f1)
    cat > "$D/DEBIAN/control" <<EOF
Package: $NAME
Version: $VERSION-$RELEASE
Section: video
Priority: optional
Architecture: all
Depends: python3, python3-pyqt6, ffmpeg
Recommends: yt-dlp
Installed-Size: $SIZE
Maintainer: Marek Chromý <marekchromy@seznam.cz>
Homepage: https://github.com/krovak1/tv-downloader
Description: Stahování videí z iPrima, ČT, STVR a dalších webů
 Grafické rozhraní pro yt-dlp s frontou stahování, volbou kvality,
 CZ/SK dabingem a titulky a přihlášením pro jednotlivé služby.
EOF
    cat > "$D/DEBIAN/postinst" <<'EOF'
#!/bin/sh
command -v update-desktop-database >/dev/null && update-desktop-database -q || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
EOF
    chmod 755 "$D/DEBIAN/postinst"
    dpkg-deb --build --root-owner-group "$D" "$DIST/${NAME}_${VERSION}-${RELEASE}_all.deb" >/dev/null
    echo "✔ DEB: dist/${NAME}_${VERSION}-${RELEASE}_all.deb"
    BUILT=1
else
    echo "– DEB přeskočen (chybí dpkg-deb: sudo dnf install dpkg / sudo apt install dpkg-dev)"
fi

# --- RPM ----------------------------------------------------------------------
if command -v rpmbuild >/dev/null 2>&1; then
    R="$WORK/rpm"
    mkdir -p "$R"/{BUILD,RPMS,SOURCES,SPECS,SRPMS,BUILDROOT}
    tar -C "$ROOT" -czf "$R/SOURCES/$NAME-root.tar.gz" .
    cat > "$R/SPECS/$NAME.spec" <<EOF
Name:           $NAME
Version:        $VERSION
Release:        $RELEASE
Summary:        Stahování videí z iPrima, ČT, STVR a dalších webů
License:        MIT
URL:            https://github.com/krovak1/tv-downloader
Source0:        $NAME-root.tar.gz
BuildArch:      noarch
Requires:       python3
Requires:       python3-pyqt6
Requires:       yt-dlp
Requires:       (ffmpeg or ffmpeg-free)
%global debug_package %{nil}
%global __brp_mangle_shebangs %{nil}

%description
Grafické rozhraní pro yt-dlp s frontou stahování, volbou kvality,
CZ/SK dabingem a titulky a přihlášením pro jednotlivé služby.

%prep
%build
%install
mkdir -p %{buildroot}
tar -C %{buildroot} -xzf %{SOURCE0}

%post
update-desktop-database -q &>/dev/null || :
gtk-update-icon-cache -q /usr/share/icons/hicolor &>/dev/null || :

%files
/opt/$NAME
/usr/bin/$NAME
/usr/share/applications/$NAME.desktop
/usr/share/icons/hicolor/256x256/apps/$NAME.png
/usr/share/pixmaps/$NAME.png
EOF
    rpmbuild --quiet --define "_topdir $R" -bb "$R/SPECS/$NAME.spec"
    cp "$R"/RPMS/noarch/*.rpm "$DIST/"
    echo "✔ RPM: dist/$(basename "$R"/RPMS/noarch/*.rpm)"
    BUILT=1
else
    echo "– RPM přeskočen (chybí rpmbuild: sudo dnf install rpm-build / sudo apt install rpm)"
fi

[ "$BUILT" = 1 ] || { echo "Nebyl sestaven žádný balíček."; exit 1; }
echo
echo "Instalace:  sudo dnf install ./dist/*.rpm     nebo     sudo apt install ./dist/*.deb"
