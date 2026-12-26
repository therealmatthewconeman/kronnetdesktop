# kronnet/wheel.py - la rueda de favoritos y el muñequito con el menu de energia

import math
import os
import shlex

from . import speak
from ._gi import Gdk, GdkPixbuf, Gio, GLib, Gtk
from .anim import Anim
from .util import app_by_id, icon_pixbuf, kronnet_cmd, launch_app, set_color, spawn


# (nombre, icono, pregunta de confirmacion o None, accion)
# accion: "lock", "suspend", "logout", "settings" o un comando (lista)
POWER = [
    ("bloquear", "system-lock-screen", None, "lock"),
    ("suspender", "system-suspend", None, "suspend"),
    ("cerrar sesión", "system-log-out", "¿cerrar la sesión?", "logout"),
    ("reiniciar", "system-reboot", "¿reiniciar el equipo?", ["systemctl", "reboot"]),
    ("apagar", "system-shutdown", "¿apagar el equipo?", ["systemctl", "poweroff"]),
    ("ajustes", "preferences-system", None, "settings"),
]


def confirm(parent, question):
    dlg = Gtk.MessageDialog(transient_for=parent, modal=True,
                            message_type=Gtk.MessageType.QUESTION, text=question)
    dlg.add_button("cancelar", Gtk.ResponseType.CANCEL)
    dlg.add_button("aceptar", Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.CANCEL)
    speak.sound("open")
    speak.say(question + " Cancelar. Aceptar.", True)
    answer = dlg.run()
    dlg.destroy()
    return answer == Gtk.ResponseType.OK


def themed_pixbuf(name, size):
    return icon_pixbuf(Gio.ThemedIcon.new(name), size)


def shade(text, factor):
    # version mas oscura de un color (para los contornos)
    rgba = Gdk.RGBA()
    rgba.parse(text)
    return rgba.red * factor, rgba.green * factor, rgba.blue * factor


def draw_label(cr, text, x, y, size=18):
    # texto centrado con borde blanco, se lee bien sobre cualquier fondo
    cr.set_font_size(size)
    cr.move_to(x - cr.text_extents(text).width / 2, y)
    cr.text_path(text)
    cr.set_source_rgba(1, 1, 1, 0.9)
    cr.set_line_width(4)
    cr.stroke_preserve()
    cr.set_source_rgb(0.1, 0.1, 0.1)
    cr.fill()


class Wheel(Gtk.DrawingArea):
    def __init__(self, cfg, on_changed, open_panel):
        super().__init__()
        self.cfg = cfg
        self.on_changed = on_changed
        self.open_panel = open_panel
        self.hover = None          # ("fav", i) | ("power", i) | ("center", 0)
        self.amt = {}              # que tan "encendido" esta cada hover (animacion)
        self.hover_timer = None
        self.intro = 1.0           # animacion de entrada, de 0 a 1
        self.intro_anim = Anim(cfg)
        self.power_open = False    # menu de energia abierto
        self.power_amt = 0.0       # animacion del menu, de 0 a 1
        self.power_anim = Anim(cfg)
        self.kb_pos = 0
        self.kb_leave = lambda: None  # lo cambia ring: sale del modo teclado
        self.center = (0, 0)
        self.spots = []
        self.power_spots = []
        self.apps = []
        self.icons = []
        self.wall = None
        self.wall_path = None
        self.wall_cache = None
        self.power_icons = [themed_pixbuf(p[1], 32) for p in POWER]
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.connect("draw", self.on_draw)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("leave-notify-event", self.on_leave)
        self.connect("button-press-event", self.on_press)
        self.load_wallpaper()
        self.reload()

    def reload(self):
        size = self.cfg["icon_size"]
        apps = (app_by_id(i) for i in self.cfg["favorites"])
        self.apps = [a for a in apps if a]
        self.icons = [icon_pixbuf(a.get_icon(), size) for a in self.apps]
        self.hover = None
        self.amt = {}
        self.queue_draw()

    # --- fondo de pantalla

    def load_wallpaper(self):
        path = self.cfg["wallpaper"]
        if path != self.wall_path:  # solo recarga el archivo si cambio la ruta
            self.wall_path = path
            self.wall = None
            if path:
                try:
                    self.wall = GdkPixbuf.Pixbuf.new_from_file(path)
                except GLib.Error:
                    print("no pude cargar el fondo:", path)
        self.wall_cache = None
        self.queue_draw()

    def paint_background(self, cr, w, h):
        set_color(cr, self.cfg["bg"])
        cr.paint()
        if self.wall is None:
            return False
        mode = self.cfg["wallpaper_mode"]
        key = (w, h, mode)
        if self.wall_cache is None or self.wall_cache[0] != key:
            iw, ih = self.wall.get_width(), self.wall.get_height()
            if mode == "stretch":
                nw, nh = w, h
            else:
                k = max(w / iw, h / ih) if mode == "fill" else min(w / iw, h / ih)
                nw, nh = max(1, int(iw * k)), max(1, int(ih * k))
            scaled = self.wall.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
            self.wall_cache = (key, scaled, nw, nh)
        _key, pb, nw, nh = self.wall_cache
        Gdk.cairo_set_source_pixbuf(cr, pb, (w - nw) / 2, (h - nh) / 2)
        cr.paint()
        return True

    # --- animaciones

    def play_intro(self):
        # los iconos giran un poquito y se abren desde el centro
        if not self.cfg["animations"]:
            self.intro = 1.0
            self.queue_draw()
            return

        def step(t):
            self.intro = t
            self.queue_draw()

        self.intro = 0.0
        self.intro_anim.run(550, step)

    def set_power(self, open_):
        self.power_open = open_
        start, target = self.power_amt, (1.0 if open_ else 0.0)

        def step(t):
            self.power_amt = start + (target - start) * t
            self.queue_draw()

        self.power_anim.run(220, step)

    def set_hover(self, hit, announce=True):
        if hit == self.hover:
            return
        self.hover = hit
        if announce and hit is not None:  # con el mouse: kronreader dice que hay debajo
            speak.sound("move")
            speak.say(self.describe(hit), True)
        if not self.cfg["animations"]:
            self.amt = {hit: 1.0} if hit else {}
            self.queue_draw()
            return
        if hit is not None:
            self.amt.setdefault(hit, 0.0)
        if self.hover_timer is None:
            self.hover_timer = GLib.timeout_add(16, self.hover_tick)

    def hover_tick(self):
        for key in list(self.amt):
            target = 1.0 if key == self.hover else 0.0
            v = self.amt[key] + (target - self.amt[key]) * 0.35
            if abs(target - v) < 0.01:
                v = target
            if v == 0.0:
                del self.amt[key]
            else:
                self.amt[key] = v
        self.queue_draw()
        busy = any(v != (1.0 if k == self.hover else 0.0) for k, v in self.amt.items())
        if not busy:
            self.hover_timer = None
        return busy

    # --- dibujo

    def draw_xo(self, cr, cx, cy, k):
        # muñequito tipo logo XO: cabeza "O" y cuerpo "X", relleno del color del anillo
        cr.save()
        cr.translate(cx, cy)
        cr.scale(k, k)
        cr.translate(-cx, -cy)
        s = 34
        ox, oy = cx, cy + 0.22 * s
        fill = self.cfg["ring"] or self.cfg["accent"]
        edge = shade(fill, 0.6)
        body_w, head_w, edge_w = 0.30 * s, 0.20 * s, 3
        hx, hy, hr = ox, oy - 1.2 * s, 0.36 * s
        diagonals = (((-0.95, -0.95), (0.95, 1.05)),
                     ((0.95, -0.95), (-0.95, 1.05)))
        cr.set_line_cap(1)  # puntas redondas
        for dark in (True, False):  # primero el contorno, luego el relleno
            if dark:
                cr.set_source_rgb(*edge)
            else:
                set_color(cr, fill)
            grow = 2 * edge_w if dark else 0
            cr.set_line_width(body_w + grow)
            for (x1, y1), (x2, y2) in diagonals:
                cr.move_to(ox + x1 * s, oy + y1 * s)
                cr.line_to(ox + x2 * s, oy + y2 * s)
                cr.stroke()
            cr.set_line_width(head_w + grow)
            cr.arc(hx, hy, hr, 0, 2 * math.pi)
            cr.stroke()
        cr.restore()

    def draw_power(self, cr, cx, cy):
        amt = self.power_amt  # los botones salen desde el muñequito
        n = len(POWER)
        y = cy + 108 * amt
        edge = shade(self.cfg["ring"] or self.cfg["accent"], 0.6)
        hot_label = None
        for i, (label, _icon, _ask, _cmd) in enumerate(POWER):
            x = cx + (i - (n - 1) / 2) * 56 * amt
            self.power_spots.append((x, y))
            a = self.amt.get(("power", i), 0.0)
            k = (0.5 + 0.5 * amt) * (1 + 0.12 * a)
            cr.set_source_rgba(1, 1, 1, (0.85 + 0.15 * a) * amt)
            cr.arc(x, y, 26 * k, 0, 2 * math.pi)
            cr.fill_preserve()
            cr.set_source_rgba(edge[0], edge[1], edge[2], amt)
            cr.set_line_width(2)
            cr.stroke()
            pb = self.power_icons[i]
            if pb is not None:
                cr.save()
                cr.translate(x, y)
                cr.scale(k, k)
                Gdk.cairo_set_source_pixbuf(cr, pb, -16, -16)
                cr.paint_with_alpha(amt)
                cr.restore()
            if self.hover == ("power", i):
                hot_label = label
        if hot_label and amt > 0.8:
            draw_label(cr, hot_label, cx, y + 54, 16)

    def on_draw(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cx, cy = w / 2, h / 2
        self.center = (cx, cy)
        size = self.cfg["icon_size"]
        p = self.intro
        radius = min(w, h) * 0.32 * (0.55 + 0.45 * p)

        has_wall = self.paint_background(cr, w, h)

        # con fondo de pantalla el anillo es un poco transparente
        set_color(cr, self.cfg["ring"] or self.cfg["accent"], (0.8 if has_wall else 1.0) * p)
        cr.set_line_width(size + 30)
        cr.arc(cx, cy, radius, 0, 2 * math.pi)
        cr.stroke()

        hot_center = self.amt.get(("center", 0), 0.0)
        self.draw_xo(cr, cx, cy, (0.7 + 0.3 * p) * (1 + 0.08 * hot_center))

        self.spots = []
        self.power_spots = []
        n = len(self.apps)
        if n == 0 and not self.power_open:
            draw_label(cr, "abre la lista y marca apps con la estrella", cx, cy + 90, 16)

        for i, app in enumerate(self.apps):
            ang = -math.pi / 2 + 2 * math.pi * i / n + (1 - p) * 0.9
            x = cx + radius * math.cos(ang)
            y = cy + radius * math.sin(ang)
            self.spots.append((x, y))
            key = ("fav", i)
            a = self.amt.get(key, 0.0)

            if a > 0:
                cr.set_source_rgba(1, 1, 1, 0.9 * a)
                cr.arc(x, y, size / 2 + 12, 0, 2 * math.pi)
                cr.fill()

            pb = self.icons[i]
            if pb is not None:
                k = 1 + 0.18 * a
                cr.save()
                cr.translate(x, y)
                cr.scale(k, k)
                Gdk.cairo_set_source_pixbuf(cr, pb, -pb.get_width() / 2, -pb.get_height() / 2)
                cr.paint_with_alpha(p)
                cr.restore()

            if self.hover == key and p > 0.9:
                draw_label(cr, app.get_name(), x, y + size / 2 + 30, 18)

        if self.power_amt > 0.001:
            self.draw_power(cr, cx, cy)

    # --- ratón

    def which(self, x, y):
        cx, cy = self.center
        if self.power_open:
            for i, (sx, sy) in enumerate(self.power_spots):
                if math.hypot(x - sx, y - sy) < 28:
                    return ("power", i)
        if math.hypot(x - cx, y - cy) < 60:
            return ("center", 0)
        r = self.cfg["icon_size"] / 2 + 12
        for i, (sx, sy) in enumerate(self.spots):
            if math.hypot(x - sx, y - sy) < r:
                return ("fav", i)
        return None

    # --- teclado (kronreader dice cada paso)

    def describe(self, hit, position=False):
        kind, i = hit
        if kind == "fav" and i < len(self.apps):
            name = self.apps[i].get_name()
            if position:
                return "%s, elemento %d de %d en la rueda" % (name, i + 1, len(self.apps))
            return "%s, elemento en la rueda" % name
        if kind == "center":
            return "Menú del sistema, botón"
        if kind == "power" and i < len(POWER):
            if position:
                return "%s, botón, %d de %d" % (POWER[i][0], i + 1, len(POWER))
            return "%s, botón" % POWER[i][0]
        return ""

    def kb_entries(self):
        if self.power_open:
            return [("power", i) for i in range(len(POWER))]
        return [("center", 0)] + [("fav", i) for i in range(len(self.apps))]

    def kb_start(self):
        # empieza en el primer favorito (o en el muñequito si no hay favoritos)
        self.kb_pos = 1 if self.apps else 0
        hit = self.kb_entries()[self.kb_pos]
        self.set_hover(hit, announce=False)
        speak.sound("open")
        speak.say("Rueda de aplicaciones, %d elementos. %s" % (len(self.apps), self.describe(hit, True)), True)

    def kb_stop(self):
        self.set_hover(None, announce=False)
        if self.power_open:
            self.set_power(False)

    def kb_move(self, delta):
        entries = self.kb_entries()
        self.kb_pos = (self.kb_pos + delta) % len(entries)
        hit = entries[self.kb_pos]
        self.set_hover(hit, announce=False)
        speak.sound("move")
        speak.say(self.describe(hit, True), True)

    def kb_key(self, ev):
        # devuelve "exit" para salir del modo teclado
        k = ev.keyval
        last = len(self.kb_entries()) - 1
        if k in (Gdk.KEY_Right, Gdk.KEY_Down):
            self.kb_move(1)
        elif k in (Gdk.KEY_Left, Gdk.KEY_Up):
            self.kb_move(-1)
        elif k == Gdk.KEY_Home:
            self.kb_move(-self.kb_pos)
        elif k == Gdk.KEY_End:
            self.kb_move(last - self.kb_pos)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            return self.kb_activate()
        elif k == Gdk.KEY_Escape:
            if self.power_open:  # cierra el menu del muñequito y vuelve a la rueda
                self.set_power(False)
                self.kb_pos = 0
                hit = ("center", 0)
                self.set_hover(hit, announce=False)
                speak.sound("close")
                speak.say("Menú cerrado. %s" % self.describe(hit, True), True)
            else:
                return "exit"
        return None

    def kb_activate(self):
        kind, i = self.kb_entries()[self.kb_pos]
        if kind == "fav":
            app = self.apps[i]
            speak.sound("ok")
            speak.say("Abriendo %s" % app.get_name(), True)
            launch_app(app)
            return "exit"
        if kind == "center":
            self.set_power(True)
            self.kb_pos = 0
            hit = ("power", 0)
            self.set_hover(hit, announce=False)
            speak.sound("open")
            speak.say("Menú del sistema. %s" % self.describe(hit, True), True)
            return None
        # un boton del menu del sistema: se suelta el teclado antes (por si sale una pregunta)
        self.set_power(False)
        speak.sound("ok")
        self.kb_leave()
        self.run_power(i)
        return None

    def on_motion(self, _w, ev):
        self.set_hover(self.which(ev.x, ev.y))

    def on_leave(self, _w, _ev):
        self.set_hover(None)

    def on_press(self, _w, ev):
        hit = self.which(ev.x, ev.y)
        if hit is None:
            if self.power_open:  # clic en otro lado cierra el menu
                self.set_power(False)
            return
        kind, i = hit
        if kind == "center" and ev.button == 1:
            self.set_power(not self.power_open)
        elif kind == "power" and ev.button == 1:
            self.set_power(False)
            self.run_power(i)
        elif kind == "fav":
            if ev.button == 1:
                launch_app(self.apps[i])
            elif ev.button == 3:  # clic derecho: quitar de favoritos
                favs = self.cfg["favorites"]
                fid = self.apps[i].get_id()
                while fid in favs:
                    favs.remove(fid)
                self.cfg.save()
                self.on_changed()

    def run_power(self, i):
        _label, _icon, question, action = POWER[i]
        if question and not confirm(self.get_toplevel(), question):
            return
        if action == "settings":
            self.open_panel()
        elif action == "lock":
            spawn(kronnet_cmd("--lock"))
        elif action == "suspend":
            if self.cfg["lock_on_suspend"]:
                spawn(kronnet_cmd("--lock"))
                GLib.timeout_add(900, self.suspend_now)  # da tiempo a que aparezca el bloqueo
            else:
                self.suspend_now()
        elif action == "logout":
            spawn(shlex.split(os.environ.get("KRONNET_LOGOUT_CMD") or "openbox --exit"))
        else:
            spawn(action)

    def suspend_now(self):
        spawn(["systemctl", "suspend"])
        return False
