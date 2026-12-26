#!/bin/sh
# uninstall.sh - quita kronnet (no borra tu config en ~/.config/kronnet)
# usa las mismas variables que install.sh: PREFIX, DESTDIR, XSESSIONS_DIR, PAMDIR

set -e

PREFIX="${PREFIX:-/usr/local}"
DESTDIR="${DESTDIR:-}"
XSESSIONS_DIR="${XSESSIONS_DIR:-/usr/share/xsessions}"
PAMDIR="${PAMDIR:-/etc/pam.d}"

if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "corre este script con sudo" >&2
    exit 1
fi

rm -f "$DESTDIR$PREFIX/bin/kronnet" "$DESTDIR$PREFIX/bin/kronreader" "$DESTDIR$PREFIX/bin/kronnet-session" "$DESTDIR$PREFIX/bin/kronnet-send"
rm -rf "$DESTDIR$PREFIX/lib/kronnet"
rm -f "$DESTDIR$XSESSIONS_DIR/kronnet.desktop"
# el servicio de pam solo se borra si lo creo el instalador (no si lo editaste tu)
if grep -q "kronnet-managed" "$DESTDIR$PAMDIR/kronnet" 2>/dev/null; then
    rm -f "$DESTDIR$PAMDIR/kronnet"
fi

echo "kronnet desinstalado. tu configuracion sigue en ~/.config/kronnet (borrala a mano si quieres)."
