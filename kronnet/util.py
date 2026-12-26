# kronnet/util.py - ayudas generales: iconos, apps instaladas, comandos

import os
import shutil
import subprocess

from ._gi import Gdk, Gio, GLib, Gtk


# para armar favoritos la primera vez, si existen en tu sistema
CANDIDATES = [
    "firefox.desktop", "org.mozilla.firefox.desktop",
    "thunar.desktop", "org.xfce.Thunar.desktop", "org.gnome.Nautilus.desktop",
    "xfce4-terminal.desktop", "org.xfce.terminal.desktop",
    "org.gnome.Terminal.desktop", "geany.desktop", "org.gnome.TextEditor.desktop",
]


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def spawn(cmd):
    try:
        subprocess.Popen(cmd)
    except OSError:
        print("no encontre el comando:", cmd[0])


def set_color(cr, text, alpha=1.0):
    rgba = Gdk.RGBA()
    rgba.parse(text)
    cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha * alpha)


def icon_pixbuf(gicon, size):
    theme = Gtk.IconTheme.get_default()
    flags = Gtk.IconLookupFlags.FORCE_SIZE
    if gicon is not None:
        info = theme.lookup_by_gicon(gicon, size, flags)
        if info:
            try:
                return info.load_icon()
            except GLib.Error:
                pass
    try:
        return theme.load_icon("application-x-executable", size, flags)
    except GLib.Error:
        return None


def all_apps():
    apps = [a for a in Gio.AppInfo.get_all() if a.should_show()]
    return sorted(apps, key=lambda a: a.get_name().lower())


def app_by_id(app_id):
    try:
        return Gio.DesktopAppInfo.new(app_id)
    except TypeError:
        return None


def default_favorites():
    found = [i for i in CANDIDATES if app_by_id(i)]
    if not found:
        found = [a.get_id() for a in all_apps()[:5]]
    return found[:6]


def launch_app(app):
    ctx = Gdk.Display.get_default().get_app_launch_context()
    try:
        app.launch([], ctx)
    except GLib.Error as e:
        print("no pude abrir", app.get_name(), e)


def kronnet_cmd(*args):
    # el comando "kronnet" para lanzarlo desde la propia shell (bin/kronnet deja KRONNET_BIN listo)
    exe = os.environ.get("KRONNET_BIN") or shutil.which("kronnet") or "kronnet"
    return [exe, *args]
