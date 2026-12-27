# kronnet/shell.py - junta todo y arranca kronnet

import atexit
import os
import sys
import xml.etree.ElementTree as ET

from . import speak, theme
from .quick import QuickBox
from .autorun import run_autorun
from ._gi import Gdk, Gio, GLib, Gtk, Wnck
from .config import Config
from .dock import CSS as DOCK_CSS, Dock
from .ipc import CommandServer
from .keynav import KeyboardMode
from .log import debug
from .notifyd import NotificationServer
from .osd import CSS as OSD_CSS, Osd
from .openbox_cfg import update_config
from .panel import Panel
from .paths import LOCK_PIDFILE, PIDFILE
from .popups import CSS as POPUP_CSS, Popups
from .procs import running
from .ring import CSS as RING_CSS, Ring
from .system import (brightness_message, brightness_step, get_brightness, get_volume, status_text,
                     toggle_mute, volume_icon, volume_message, volume_step)
from .util import default_favorites, launch_app, spawn, app_by_id
from .windows import go_home, wait_for_wm, wscreen


class Shell:
    def __init__(self):
        wait_for_wm()  # en la sesion kronnet puede arrancar antes que el wm
        self.cfg = Config()
        if not self.cfg["favorites"]:
            self.cfg["favorites"] = default_favorites()

        prov = self.css = Gtk.CssProvider()
        prov.load_from_data(DOCK_CSS + OSD_CSS + POPUP_CSS + RING_CSS + theme.css(self.cfg["accent"]))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # sesion de kronnet con openbox: se regeneran las teclas por si kronnet se actualizo
        rc = os.environ.get("KRONNET_RC")
        if rc:
            try:
                if update_config(rc):
                    spawn(["openbox", "--reconfigure"])
            except (OSError, ET.ParseError) as err:
                debug("no pude actualizar las teclas:", err)

        # kronreader (el lector de pantalla): si esta encendido en los ajustes, se arranca solo
        if self.cfg["reader_enabled"] and not speak.reader_running():
            speak.start_reader()

        geo = Gdk.Display.get_default().get_monitor(0).get_geometry()
        self.keymode = KeyboardMode(self.cfg)
        self.panel = Panel(self.cfg, self.on_change)
        self.ring = Ring(self.cfg, geo, self.panel.open)
        self.ring.keymode = self.keymode
        self.dock = Dock(self.cfg, geo, go_home, self.panel.open)
        self.dock.keymode = self.keymode
        self.dock.quick = QuickBox(self.dock)  # cajitas de sonido, wifi y bluetooth
        self.dock.actions = self  # el dock usa volume() y mute() de aqui (suben el osd y hablan)
        self.osd = Osd(geo)

        # notificaciones propias (sin dunst)
        self.popups = Popups(self.cfg, geo)
        self.notifyd = NotificationServer(self.popups, enabled=self.notifications_on)
        self.popups.on_closed = self.notifyd.closed
        self.popups.on_action = self.notifyd.invoke

        self.commands = CommandServer(self.on_command)
        self.apps_timer = None
        self.active_timer = None
        self.last_active = None

        # apps elegidas para abrirse al prender (espera un momento a que todo este listo)
        GLib.timeout_add(1500, run_autorun, self.cfg, app_by_id, launch_app)

        self.ring.show_all()
        self.ring.set_mode(self.cfg["ring_mode"])

        self.commands.start()
        self.notifyd.start()
        self.dock.tray.start()
        wscreen.connect("showing-desktop-changed", self.on_desktop)
        wscreen.connect("active-window-changed", self.on_active_changed)
        wscreen.connect("window-closed", self.on_window_closed)
        wscreen.connect("window-opened", self.on_window_opened)

        # apps nuevas o desinstaladas: se refresca la lista sin reiniciar
        self.app_monitor = Gio.AppInfoMonitor.get()
        self.app_monitor.connect("changed", self.on_apps_changed)

    # --- ajustes

    def on_change(self, kind):
        if kind == "theme":
            self.css.load_from_data(DOCK_CSS + OSD_CSS + POPUP_CSS + RING_CSS + theme.css(self.cfg["accent"]))
            self.ring.wheel.reload()
        elif kind == "wheel":
            self.ring.wheel.reload()
        elif kind == "wallpaper":
            self.ring.wheel.load_wallpaper()
        elif kind == "dock":
            self.dock.apply_config()
        elif kind == "reader":  # se prendio o apago kronreader en el panel
            if self.cfg["reader_enabled"]:
                if speak.reader_running():
                    speak.say("KronReader activado", True)
                else:
                    speak.start_reader()
            else:
                speak.say("KronReader desactivado", True)
                speak.quit()
        elif kind == "reader_reload":  # cambio la voz, la velocidad o los sonidos
            speak.reload()

    def notifications_on(self):
        # con la pantalla bloqueada no se muestran (no se filtra el contenido)
        return self.cfg["notifications"] and not running(LOCK_PIDFILE, "kronnet", "--lock")

    # --- escritorio y apps

    def on_desktop(self, screen):
        if screen.get_showing_desktop() and self.cfg["ring_mode"] == "wheel":
            self.ring.wheel.play_intro()

    def on_apps_changed(self, _monitor):
        # una instalacion dispara varios avisos seguidos: se espera a que pasen
        if self.apps_timer is not None:
            GLib.source_remove(self.apps_timer)
        self.apps_timer = GLib.timeout_add(700, self.refresh_apps)

    def refresh_apps(self):
        self.apps_timer = None
        self.ring.list.populate()
        self.ring.wheel.reload()
        return False

    # --- kronreader: ventanas

    def release_keyboard(self, why):
        # si se abre o se activa otra ventana, el usuario ya paso a otra cosa: kronnet suelta el teclado
        if self.keymode.active:
            debug("se suelta el teclado:", why)
            self.keymode.leave()

    def on_window_opened(self, _screen, win):
        if win.get_window_type() == Wnck.WindowType.NORMAL:
            self.release_keyboard("se abrio una ventana")

    def on_active_changed(self, _screen, _previous):
        active = wscreen.get_active_window()
        if active is not None and active.get_window_type() == Wnck.WindowType.NORMAL:
            self.release_keyboard("cambio la ventana activa")
        # al cambiar de ventana se espera un momento (llegan varios avisos juntos)
        if self.active_timer is not None:
            GLib.source_remove(self.active_timer)
        self.active_timer = GLib.timeout_add(200, self.announce_active)

    def announce_active(self):
        self.active_timer = None
        win = wscreen.get_active_window()
        if win is not None and win.get_window_type() == Wnck.WindowType.NORMAL:
            if win.get_xid() != self.last_active:
                self.last_active = win.get_xid()
                speak.say("Ventana activa: %s" % (win.get_name() or "Sin título"), True)
        elif win is None and wscreen.get_showing_desktop() and self.last_active != 0:
            self.last_active = 0
            speak.say("Escritorio", True)
        return False

    def on_window_closed(self, _screen, win):
        if win.get_window_type() == Wnck.WindowType.NORMAL and win.get_name():
            speak.say("Ventana cerrada: %s" % win.get_name(), False)

    def say_active_window(self):
        win = wscreen.get_active_window()
        if win is not None and win.get_window_type() == Wnck.WindowType.NORMAL:
            speak.say("Ventana activa: %s" % (win.get_name() or "Sin título"), True)
        else:
            speak.say("Ninguna ventana activa", True)

    # --- comandos (kronnet --algo)

    def on_command(self, cmd):
        name, _, arg = cmd.partition(" ")
        debug("comando", cmd)
        if name == "launch":
            self.launch_favorite(arg.strip())
            return
        actions = {
            "toggle-dock": self.dock.toggle,
            "toggle-menu": self.show_menu_list,
            "keyboard-dock": self.keyboard_dock,
            "keyboard-wheel": self.keyboard_wheel,
            "settle": self.dock.undo_recent_toggle,
            "volume-up": lambda: self.volume(5),
            "volume-down": lambda: self.volume(-5),
            "volume-mute": self.mute,
            "brightness-up": lambda: self.brightness(5),
            "brightness-down": lambda: self.brightness(-5),
            "reader-status": lambda: speak.say(status_text(), True),
            "reader-window": self.say_active_window,
            "quit": Gtk.main_quit,
        }
        action = actions.get(name)
        if action is not None:
            action()

    def show_menu_list(self):
        self.dock.undo_recent_toggle()  # super+espacio: el super solo ya habia abierto el dock
        go_home()
        self.ring.set_mode("list", focus=True, announce=True)
        self.keymode.enter(self.ring, self.ring)

    def keyboard_dock(self):
        if self.keymode.target is self.dock:  # super+d otra vez: sale
            self.keymode.leave()
            return
        self.dock.undo_recent_toggle()
        self.dock.kb_enter()
        self.keymode.enter(self.dock, self.dock)

    def keyboard_wheel(self):
        if self.keymode.target is self.ring:  # super+r otra vez: sale
            self.keymode.leave()
            return
        self.dock.undo_recent_toggle()
        go_home()
        self.ring.set_mode("wheel")
        self.ring.wheel.kb_start()
        self.keymode.enter(self.ring, self.ring)

    def keyboard_menu(self):
        if self.cfg["ring_mode"] == "list":
            self.show_menu_list()
        else:
            self.keyboard_wheel()
        return False

    def launch_favorite(self, arg):
        apps = self.ring.wheel.apps
        n = int(arg) if arg.isdigit() else 0
        if 1 <= n <= len(apps):
            speak.sound("ok")
            speak.say("Abriendo %s" % apps[n - 1].get_name(), True)
            launch_app(apps[n - 1])
        else:
            speak.sound("error")
            speak.say("No hay un favorito número %d" % n, True)

    # --- volumen y brillo (teclas, dock y modo teclado)

    def volume(self, delta):
        before = get_volume()[0]
        volume_step(delta)
        self.show_volume(before, delta)

    def mute(self):
        toggle_mute()
        self.show_volume(None, 0)

    def show_volume(self, before, delta):
        v, muted = get_volume()
        if v is None:
            self.osd.show_value("dialog-warning-symbolic", 0, "no puedo leer el volumen (falta wpctl)")
        else:
            self.osd.show_value(volume_icon(v, muted), 0 if muted else v / 100,
                                "silencio" if muted else "%d%%" % v)
        speak.say(volume_message(before, v, delta, muted), True)
        self.dock.refresh_status()

    def brightness(self, delta):
        before = get_brightness()
        brightness_step(delta)
        b = get_brightness()
        if b is None:
            self.osd.show_value("dialog-warning-symbolic", 0, "no puedo cambiar el brillo (falta brightnessctl)")
        else:
            self.osd.show_value("display-brightness-symbolic", b / 100, "%d%%" % b)
        speak.say(brightness_message(before, b, delta), True)


def cleanup(shell):
    shell.commands.remove()
    try:
        os.remove(PIDFILE)
    except OSError:
        pass


def main():
    if running(PIDFILE, "kronnet"):
        print("kronnet ya esta corriendo en esta pantalla", file=sys.stderr)
        return
    shell = Shell()
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    atexit.register(cleanup, shell)
    Gtk.main()
