#!/bin/sh
# NetSkyDiver Neve - installa le dipendenze e crea l'icona sul desktop.
# Arch, Slackware (15.0 e current) e Debian, con un desktop X11.
set -e
DIR=$(cd "$(dirname "$0")" && pwd)

as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"
    elif command -v sudo >/dev/null 2>&1; then sudo "$@"
    else echo "Serve root: esegui lo script come root o installa sudo." >&2; exit 1
    fi
}

has_modules() {
    python3 -c 'import cairo, gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk' >/dev/null 2>&1
}

if ! has_modules; then
    . /etc/os-release
    case "$ID $ID_LIKE" in
        *arch*) as_root pacman -Syu --needed $PACMAN_FLAGS python python-gobject python-cairo gtk3 libx11 ;;
        *slackware*) as_root slackpkg install python3 pygobject3 pycairo 'gtk+3' ;;
        *debian*|*ubuntu*) as_root apt-get install $APT_FLAGS python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 ;;
        *) echo "Installa a mano Python 3, PyGObject, pycairo e GTK 3." >&2 ;;
    esac
    has_modules || { echo "Mancano ancora le librerie Python/GTK." >&2; exit 1; }
fi

desktop=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
mkdir -p "$desktop"
icon="$desktop/Neve.desktop"
cat > "$icon" <<D
[Desktop Entry]
Type=Application
Name=Neve
Comment=Accende o spegne la neve sul desktop
Exec=python3 "$DIR/neve.py"
Icon=weather-snow
Terminal=false
D
chmod +x "$icon"
# XFCE considera affidabile il lanciatore solo con questa impronta
gio set -t string "$icon" metadata::xfce-exe-checksum "$(sha256sum "$icon" | cut -d' ' -f1)" 2>/dev/null || true

echo "Fatto. Clicca l'icona Neve oppure avvia:  python3 $DIR/neve.py"
