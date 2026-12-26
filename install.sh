#!/bin/sh
# install.sh - instala o actualiza kronnet: el comando, la sesion para el login y los archivos del programa
#
# uso:        sudo ./install.sh
#             si ya hay una version instalada, la actualiza encima (tu configuracion no se toca)
# variables:  PREFIX         donde instalar (por defecto /usr/local)
#             DESTDIR        para armar paquetes (instala dentro de esa carpeta)
#             XSESSIONS_DIR  donde van las sesiones del login (por defecto /usr/share/xsessions)
#             PAMDIR         donde esta pam (por defecto /etc/pam.d)
# opciones:   --no-deps-check   no revisa las dependencias
#             --force           permite instalar una version mas vieja que la instalada

set -e

PREFIX="${PREFIX:-/usr/local}"
DESTDIR="${DESTDIR:-}"
XSESSIONS_DIR="${XSESSIONS_DIR:-/usr/share/xsessions}"
PAMDIR="${PAMDIR:-/etc/pam.d}"
BINDIR="$PREFIX/bin"
LIBDIR="$PREFIX/lib/kronnet"

CHECK=1
FORCE=0
for arg in "$@"; do
    case "$arg" in
        --no-deps-check) CHECK=0 ;;
        --force) FORCE=1 ;;
        *) echo "opcion desconocida: $arg" >&2; exit 2 ;;
    esac
done

cd "$(dirname "$0")"

version_of() {
    # devuelve la version de un __init__.py (vacio si no existe); el "|| true" es por el set -e
    sed -n 's/^__version__ = "\(.*\)"/\1/p' "$1" 2>/dev/null || true
}

deps_hint() {
    . /etc/os-release 2>/dev/null || true
    case " $ID $ID_LIKE " in
        *" fedora "*|*" rhel "*)
            echo "  sudo dnf install python3-gobject gtk3 libwnck3 openbox espeak-ng" ;;
        *" debian "*|*" ubuntu "*)
            echo "  sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 openbox espeak-ng" ;;
        *" arch "*)
            echo "  sudo pacman -S python-gobject gtk3 libwnck3 openbox espeak-ng" ;;
        *)
            echo "  instala python3-gobject, gtk3, libwnck3 y openbox con el gestor de paquetes de tu distro" ;;
    esac
}

if [ "$CHECK" = 1 ]; then
    if ! python3 -c '
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Wnck", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, Gdk, Wnck, GdkPixbuf
' >/dev/null 2>&1; then
        echo "faltan dependencias de python/gtk. instala esto y vuelve a correr el script:" >&2
        deps_hint >&2
        echo "(o usa ./install.sh --no-deps-check para saltarte esta revision)" >&2
        exit 1
    fi
    command -v openbox >/dev/null 2>&1 ||
        echo "aviso: no encontre openbox; la sesion lo usa por defecto (puedes elegir otro wm, mira el README)"
    command -v wpctl >/dev/null 2>&1 ||
        echo "aviso: no encontre wpctl; las teclas y el boton de volumen no van a funcionar"
    command -v brightnessctl >/dev/null 2>&1 ||
        echo "aviso: no encontre brightnessctl; las teclas de brillo no van a funcionar"
    command -v espeak-ng >/dev/null 2>&1 ||
        echo "aviso: no encontre espeak-ng; kronreader (el lector de pantalla) no va a poder hablar"
    python3 -c 'import gi; gi.require_version("Atspi", "2.0")' >/dev/null 2>&1 ||
        echo "aviso: no encontre AT-SPI para python (at-spi2-core / gir1.2-atspi-2.0); kronreader no leera otras apps"
fi

if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "corre este script con sudo (instala en $PREFIX y en $XSESSIONS_DIR)" >&2
    exit 1
fi

# --- ¿ya hay una version instalada? entonces es una actualizacion
new_version=$(version_of kronnet/__init__.py)
old_version=$(version_of "$DESTDIR$LIBDIR/kronnet/__init__.py")
if [ -n "$old_version" ]; then
    if [ "$old_version" = "$new_version" ]; then
        echo "kronnet $old_version ya esta instalado: se reinstala encima (tu configuracion no se toca)."
    else
        newest=$(printf '%s\n%s\n' "$old_version" "$new_version" | sort -V | tail -n 1)
        if [ "$newest" = "$new_version" ]; then
            echo "actualizando kronnet $old_version -> $new_version (tu configuracion no se toca)."
        elif [ "$FORCE" = 1 ]; then
            echo "bajando de version: $old_version -> $new_version"
        else
            echo "ya tienes una version mas nueva ($old_version) que este paquete ($new_version)." >&2
            echo "usa ./install.sh --force si de verdad quieres instalar la mas vieja." >&2
            exit 1
        fi
    fi
fi

# --- archivos del programa
install -d "$DESTDIR$BINDIR" "$DESTDIR$LIBDIR" "$DESTDIR$XSESSIONS_DIR"
install -m 755 bin/kronnet bin/kronreader bin/kronnet-session "$DESTDIR$BINDIR/"

rm -rf "$DESTDIR$LIBDIR/kronnet"   # asi no quedan archivos de versiones anteriores
cp -r kronnet "$DESTDIR$LIBDIR/"
install -m 644 LICENSE "$DESTDIR$LIBDIR/LICENSE"   # la lee la ventana "acerca de"
find "$DESTDIR$LIBDIR" -name __pycache__ -type d -prune -exec rm -rf {} +
[ -n "$DESTDIR" ] || python3 -m compileall -q "$LIBDIR/kronnet" >/dev/null 2>&1 || true

# --- el mensajero chiquito en c (opcional: sin el, todo funciona pero mas lento)
rm -f "$DESTDIR$BINDIR/kronnet-send"
if command -v cc >/dev/null 2>&1 && cc -O2 -s -o "$DESTDIR$BINDIR/kronnet-send" src/kronnet-send.c; then
    chmod 755 "$DESTDIR$BINDIR/kronnet-send"
else
    echo "aviso: no pude compilar kronnet-send (instala gcc); los atajos iran mas lento"
fi

# --- entrada para el login
sed "s|@BINDIR@|$BINDIR|g" data/kronnet.desktop.in > "$DESTDIR$XSESSIONS_DIR/kronnet.desktop"
chmod 644 "$DESTDIR$XSESSIONS_DIR/kronnet.desktop"

# --- servicio de pam para el bloqueo de pantalla (revisa la contraseña del usuario)
if [ -d "$PAMDIR" ]; then
    target="$DESTDIR$PAMDIR/kronnet"
    if [ -f "$target" ] && ! grep -q "kronnet-managed" "$target"; then
        echo "dejo tu $PAMDIR/kronnet como esta (no lo creo este script)."
    else
        if [ -f "$PAMDIR/system-auth" ]; then
            pam_line="auth include system-auth"
        elif [ -f "$PAMDIR/common-auth" ]; then
            pam_line="@include common-auth"
        else
            pam_line="auth include login"
        fi
        install -d "$DESTDIR$PAMDIR"
        printf '# kronnet-managed: lo usa el bloqueo de pantalla de kronnet\n%s\n' "$pam_line" > "$target"
        chmod 644 "$target"
    fi
else
    echo "aviso: no hay $PAMDIR; el bloqueo de pantalla no va a poder revisar contraseñas"
fi

echo
if [ -n "$old_version" ]; then
    echo "kronnet $new_version listo."
    echo "si kronnet esta abierto, corre \"kronnet --restart\" (sin sudo) para usar la version nueva."
else
    echo "kronnet $new_version instalado en $PREFIX."
    echo "cierra sesion y elige \"Kronnet\" en el login (casi siempre es un engranaje o un menu de sesiones)."
    echo "para probarlo sin cerrar sesion, mira el README."
fi
