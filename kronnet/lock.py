# kronnet/lock.py - bloqueo de pantalla: tapa todas las pantallas y pide la contraseña del usuario
#
# corre en su propio proceso ("kronnet --lock"), asi que si la shell se cae la pantalla
# sigue bloqueada. la contraseña se revisa con pam (pam_auth.py).
# emergencia: ctrl+alt+f2, entra a la consola y corre "pkill -f 'kronnet.*--lock'"

import math
import os
import pwd
import sys
import threading
import time

from . import speak
from ._gi import Gdk, GdkPixbuf, GLib, Gtk
from .config import Config
from .pam_auth import check_password, pam_service
from .paths import LOCK_PIDFILE
from .procs import running

BG = (0.08, 0.09, 0.11)


def text(cr, s, x, y, size, alpha=1.0, bold=False, color=(1, 1, 1)):
    cr.select_font_face("sans-serif", 0, 1 if bold else 0)
    cr.set_font_size(size)
    cr.set_source_rgba(color[0], color[1], color[2], alpha)
    cr.move_to(x - cr.text_extents(s).width / 2, y)
    cr.show_text(s)


def round_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Lock:
    def __init__(self, service):
        entry = pwd.getpwuid(os.getuid())
        self.service = service
        self.user = entry.pw_name
        self.name = entry.pw_gecos.split(",")[0] or entry.pw_name
        self.password = ""
        self.message = ""
        self.busy = False
        self.shake_at = None
        self.grabbed = False
        self.tries = 0
        self.exit_code = 0
        self.windows = []
        self.main = None
        self.wall = self.load_wall()
        self.wall_cache = {}

        self.display = Gdk.Display.get_default()
        primary = self.display.get_primary_monitor() or self.display.get_monitor(0)
        for i in range(self.display.get_n_monitors()):
            mon = self.display.get_monitor(i)
            self.add_window(mon, mon == primary)

    def load_wall(self):
        path = Config()["wallpaper"]
        if not path:
            return None
        try:
            return GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error:
            return None

    def add_window(self, mon, is_main):
        geo = mon.get_geometry()
        win = Gtk.Window(type=Gtk.WindowType.POPUP)  # sin gestor de ventanas: no se puede mover ni cerrar
        win.set_default_size(geo.width, geo.height)
        win.set_size_request(geo.width, geo.height)
        win.move(geo.x, geo.y)
        area = Gtk.DrawingArea()
        area.connect("draw", self.on_draw, is_main)
        win.add(area)
        win.connect("key-press-event", self.on_key)
        win.show_all()
        blank = Gdk.Cursor.new_for_display(self.display, Gdk.CursorType.BLANK_CURSOR)
        win.get_window().set_cursor(blank)
        self.windows.append(win)
        if is_main:
            self.main = win

    def start(self):
        speak.sound("lock")
        speak.say("Pantalla bloqueada. Escribe tu contraseña y pulsa Enter.", True)
        GLib.timeout_add(100, self.try_grab)
        GLib.timeout_add(1000, self.tick)
        GLib.timeout_add(500, self.raise_all)

    # --- control del teclado y mouse

    def try_grab(self):
        self.tries += 1
        gdk_win = self.main.get_window()
        status = None
        if gdk_win is not None:
            seat = self.display.get_default_seat()
            status = seat.grab(gdk_win, Gdk.SeatCapabilities.ALL, True, None, None, None)
        if status == Gdk.GrabStatus.SUCCESS:
            self.grabbed = True
            return False
        if self.tries >= 80:  # unos 8 segundos
            print("kronnet --lock: no pude agarrar el teclado y el mouse; no bloqueo", file=sys.stderr)
            self.exit_code = 1
            self.finish()
            return False
        return True

    def raise_all(self):
        # si otra ventana se abre encima, la tapamos de nuevo
        for win in self.windows:
            gdk_win = win.get_window()
            if gdk_win is not None:
                gdk_win.raise_()
        return True

    def tick(self):
        self.main.queue_draw()
        return True

    def finish(self):
        if self.grabbed:
            self.display.get_default_seat().ungrab()
        for win in self.windows:
            win.destroy()
        Gtk.main_quit()

    # --- teclado y contraseña

    def on_key(self, _w, ev):
        if self.busy:
            return True
        k = ev.keyval
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.submit()
            return True
        if k == Gdk.KEY_BackSpace:
            self.password = self.password[:-1]
            speak.sound("tick")
        elif k == Gdk.KEY_Escape or (ctrl and k in (Gdk.KEY_u, Gdk.KEY_U)):
            self.password = ""
        else:
            code = Gdk.keyval_to_unicode(k)
            if code and chr(code).isprintable() and not (ev.state & Gdk.ModifierType.MOD1_MASK):
                self.password += chr(code)
                speak.sound("tick")
        self.message = ""
        self.main.queue_draw()
        return True

    def submit(self):
        if self.busy or not self.password:
            return
        pw, self.password = self.password, ""
        self.busy = True
        self.message = ""
        speak.say("Verificando", True)
        self.main.queue_draw()

        def work():
            ok = check_password(self.user, pw, self.service)
            GLib.idle_add(self.on_result, ok)

        threading.Thread(target=work, daemon=True).start()

    def on_result(self, ok):
        self.busy = False
        if ok:
            speak.sound("unlock")
            speak.say("Pantalla desbloqueada", True)
            self.finish()
        else:
            speak.sound("error")
            speak.say("Contraseña incorrecta", True)
            self.message = "Contraseña incorrecta"
            self.shake_at = time.monotonic()
            GLib.timeout_add(16, self.shake_tick)
        self.main.queue_draw()
        return False

    def shake_tick(self):
        self.main.queue_draw()
        return self.shake_at is not None

    # --- dibujo

    def paint_bg(self, cr, w, h):
        cr.set_source_rgb(*BG)
        cr.paint()
        if self.wall is None:
            return
        if (w, h) not in self.wall_cache:
            iw, ih = self.wall.get_width(), self.wall.get_height()
            k = max(w / iw, h / ih)
            nw, nh = max(1, int(iw * k)), max(1, int(ih * k))
            scaled = self.wall.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
            self.wall_cache[(w, h)] = (scaled, nw, nh)
        pb, nw, nh = self.wall_cache[(w, h)]
        Gdk.cairo_set_source_pixbuf(cr, pb, (w - nw) / 2, (h - nh) / 2)
        cr.paint()
        cr.set_source_rgba(0, 0, 0, 0.6)  # oscurece la imagen
        cr.paint()

    def on_draw(self, area, cr, is_main):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        self.paint_bg(cr, w, h)
        if not is_main:
            return
        cx, cy = w / 2, h / 2
        now = time.localtime()
        text(cr, time.strftime("%H:%M", now), cx, cy - 90, min(h * 0.16, 140), 0.95)
        text(cr, time.strftime("%A %d %B", now), cx, cy - 40, 24, 0.7)
        text(cr, self.name, cx, cy + 8, 22, 0.9, bold=True)

        dx = 0.0
        if self.shake_at is not None:
            t = (time.monotonic() - self.shake_at) / 0.45
            if t >= 1:
                self.shake_at = None
            else:
                dx = math.sin(t * 28) * 14 * (1 - t)

        bw, bh = 340, 46
        bx, by = cx - bw / 2 + dx, cy + 28
        round_rect(cr, bx, by, bw, bh, bh / 2)
        cr.set_source_rgba(1, 1, 1, 0.12)
        cr.fill_preserve()
        if self.message:
            cr.set_source_rgba(1, 0.35, 0.35, 0.9)
        else:
            cr.set_source_rgba(1, 1, 1, 0.35)
        cr.set_line_width(2)
        cr.stroke()

        mid = by + bh / 2
        if self.busy:
            text(cr, "Verificando…", cx + dx, mid + 6, 17, 0.7)
        elif not self.password:
            text(cr, "Contraseña", cx + dx, mid + 6, 17, 0.4)
        else:
            n = min(len(self.password), 18)
            start = cx + dx - (n - 1) * 17 / 2
            cr.set_source_rgba(1, 1, 1, 0.9)
            for i in range(n):
                cr.arc(start + i * 17, mid, 5, 0, 2 * math.pi)
                cr.fill()
        if self.message:
            text(cr, self.message, cx, by + bh + 36, 18, 0.95, color=(1, 0.55, 0.55))


def main():
    if running(LOCK_PIDFILE, "kronnet", "--lock"):
        print("la pantalla ya esta bloqueada", file=sys.stderr)
        return 0
    service = pam_service()
    if service is None:
        print("kronnet --lock: no encuentro pam (necesito libpam y un servicio en /etc/pam.d); "
              "no bloqueo para no dejarte afuera", file=sys.stderr)
        return 1
    with open(LOCK_PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    try:
        lock = Lock(service)
        lock.start()
        Gtk.main()
        code = lock.exit_code
    finally:
        try:
            os.remove(LOCK_PIDFILE)
        except OSError:
            pass
    return code
