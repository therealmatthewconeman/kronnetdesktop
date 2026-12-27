# kronnet/dock.py - el dock que aparece al tocar el borde o con la tecla super

import threading
import cairo
import time

from . import a11y, speak
from ._gi import Gdk, GLib, Gtk, Pango
from .anim import Anim
from .system import get_battery, get_bt, get_network, get_volume, volume_icon
from .traywidget import TrayBox
from .util import spawn
from .windows import activate, close_active, cycle, normal_windows, wscreen


CSS = b"""
.kronnet-dock { background-color: #262626; }
.kronnet-dock viewport, .kronnet-dock scrolledwindow { background-color: transparent; }
.kronnet-dock label { color: #f0f0f0; }
.kronnet-dock button { background-image: none; background-color: transparent;
                     border: none; box-shadow: none; color: #f0f0f0; padding: 2px 8px; }
.kronnet-dock button:hover { background-color: rgba(255,255,255,0.18); }
.kronnet-dock button.task-active { background-color: #3b7dd8; }
.kronnet-dock .kb-focus { box-shadow: inset 0 0 0 3px #ffd54f; background-color: rgba(255,213,79,0.28); }
"""


class InfoButton(Gtk.Button):
    # boton con icono y texto opcional
    def __init__(self, icon, text="", max_chars=0):
        super().__init__()
        self.set_relief(Gtk.ReliefStyle.NONE)
        box = Gtk.Box(spacing=6)
        self.img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        self.lbl = Gtk.Label(label=text)
        if max_chars:
            self.lbl.set_max_width_chars(max_chars)
            self.lbl.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(self.img, False, False, 0)
        box.pack_start(self.lbl, False, False, 0)
        self.add(box)
        # importante: los botones con set_no_show_all (bluetooth, bateria) nunca
        # mostrarian lo de adentro si no se hace aqui
        self.show_all()

    def set(self, icon, text):
        self.img.set_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        self.lbl.set_text(text)


class Dock(Gtk.Window):
    def __init__(self, cfg, geo, show_menu, open_panel):
        super().__init__()
        self.cfg, self.geo = cfg, geo
        self.show_menu, self.open_panel = show_menu, open_panel
        self.shown = False    # se ve ahora mismo
        self.pinned = False   # abierto con la tecla super
        self.idle = 0         # ms con el mouse lejos
        self.menu_open = 0    # menus de la bandeja abiertos (el dock no se esconde)
        self.last_toggle = 0.0
        self.kb_active = False  # modo teclado
        self.kb_items = []
        self.kb_pos = 0
        self.status = {}        # ultimo estado leido (red, bluetooth)
        self.status_busy = False
        self.status_again = False
        self.quick = None       # las cajitas (quick.py)
        self.keymode = None     # modo teclado: lo pone shell.py
        self.actions = None     # la shell (volumen, silencio): la pone shell.py
        self.cur_y = 0
        self.anim = Anim(cfg)

        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.get_style_context().add_class("kronnet-dock")
        self.connect("size-allocate", self.redondear)

        root = Gtk.Box(spacing=8, border_width=4)
        self.add(root)

        # izquierda: menu, cycle, cerrar, ajustes
        self.left_items = []
        left = Gtk.Box(spacing=2)
        for icon, tip, fn in (
            ("view-app-grid-symbolic", "Menú de aplicaciones", self.on_menu),
            ("go-previous-symbolic", "Ventana anterior", lambda: cycle(-1)),
            ("go-next-symbolic", "Ventana siguiente", lambda: cycle(1)),
            ("window-close-symbolic", "Cerrar ventana", close_active),
            ("preferences-system-symbolic", "Panel de control", self.on_panel),
        ):
            b = InfoButton(icon)
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, f=fn: f())
            self.left_items.append((b, tip, fn))
            a11y.hover_say(b, lambda t=tip: t + ", botón")
            left.pack_start(b, False, False, 0)
        root.pack_start(left, False, False, 0)

        # centro: ventanas abiertas
        self.tasks = Gtk.Box(spacing=4)
        sw = Gtk.ScrolledWindow()
        self.tasks_sw = sw
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        sw.add(self.tasks)
        root.pack_start(sw, True, True, 0)

        # derecha: estado del sistema
        right = Gtk.Box(spacing=2)
        self.vol = InfoButton("audio-volume-high-symbolic", "--")
        self.vol.add_events(Gdk.EventMask.SCROLL_MASK)
        self.vol.connect("clicked", lambda _b: self.quick.toggle("sound"))
        self.vol.connect("scroll-event", self.on_vol_scroll)
        self.net = InfoButton("network-offline-symbolic", "", 14)
        self.net.connect("clicked", lambda _b: self.quick.toggle("wifi"))
        self.bt = InfoButton("bluetooth-active-symbolic")
        self.bt.set_no_show_all(True)
        self.bt.connect("clicked", lambda _b: self.quick.toggle("bt"))
        self.bat = InfoButton("battery-level-100-symbolic", "")
        self.bat.set_no_show_all(True)
        self.clock = Gtk.Label()
        self.clock.set_margin_start(8)
        self.clock.set_margin_end(8)
        self.tray = TrayBox(self)
        for w in (self.tray, self.vol, self.net, self.bt, self.bat, self.clock):
            right.pack_start(w, False, False, 0)
        for w, text_fn in ((self.vol, self.vol_text), (self.net, self.net_text),
                           (self.bt, self.bt_text), (self.bat, self.bat_text)):
            a11y.hover_say(w, text_fn)
        root.pack_end(right, False, False, 0)

        # ventanas: reconstruir la lista cuando algo cambie
        wscreen.connect("window-opened", self.on_win_opened)
        wscreen.connect("window-closed", self.rebuild_tasks)
        wscreen.connect("active-window-changed", self.rebuild_tasks)
        for w in wscreen.get_windows():
            w.connect("name-changed", self.rebuild_tasks)
        self.rebuild_tasks()

        self.apply_config()
        GLib.timeout_add(100, self.poll)
        GLib.timeout_add_seconds(3, self.refresh_status)
        self.refresh_status(force=True)

    # --- posicion y mostrar/ocultar

    def redondear(self, _w, a):
        win = self.get_window()
        if win is None:
            return
        r = 16
        zona = cairo.Region(cairo.RectangleInt(0, r, a.width, a.height - 2 * r))
        for y in range(r):
            dx = r - int((r * r - (r - y - 0.5) ** 2) ** 0.5)
            for fila in (y, a.height - 1 - y):
                zona.union(cairo.RectangleInt(dx, fila, a.width - 2 * dx, 1))
        win.shape_combine_region(zona, 0, 0)

    def dock_y(self, hidden=False):
        # y final del dock, o fuera de la pantalla si hidden
        g, h = self.geo, self.get_preferred_height()[0]
        if self.cfg["dock_edge"] == "bottom":
            return g.y + g.height if hidden else g.y + g.height - h - 10
        return g.y - h if hidden else g.y + 10

    def apply_config(self):
        g, h = self.geo, self.cfg["dock_height"]
        self.set_size_request(g.width - 20, h)
        self.resize(g.width - 20, h)
        if self.shown:
            self.cur_y = self.dock_y()
            self.move(g.x + 10, self.cur_y)

    def slide(self, to_hidden, done=None):
        start, end, x = self.cur_y, self.dock_y(to_hidden), self.geo.x + 10

        def step(t):
            self.cur_y = int(start + (end - start) * t)
            self.move(x, self.cur_y)

        self.anim.run(180, step, done)

    def reveal(self):
        self.apply_config()
        self.shown = True
        self.idle = 0
        self.refresh_status()
        if not self.get_visible():
            self.cur_y = self.dock_y(True)
            self.move(self.geo.x + 10, self.cur_y)
            self.show_all()
        self.slide(False)

    def conceal(self):
        self.shown = False
        self.slide(True, done=self.hide)

    def toggle(self, quiet=False):
        self.last_toggle = time.monotonic()
        if self.shown and self.pinned:
            self.pinned = False
            self.conceal()
            if not quiet:
                speak.sound("close")
                speak.say("Dock oculto", True)
        else:
            self.pinned = True
            self.reveal()
            if not quiet:
                speak.sound("open")
                speak.say("El dock está visible en la pantalla", True)

    # --- textos que dice kronreader

    def vol_text(self):
        v, muted = get_volume()
        if v is None:
            return "Volumen, no disponible"
        return "Volumen, silenciado" if muted else "Volumen, %d por ciento" % v

    def net_text(self):
        name = (self.status.get("net") or get_network())[1]
        return "Sin conexión de red" if name == "Sin red" else "Red, " + name

    def bt_text(self, fresh=False):
        bt = get_bt() if fresh or "bt" not in self.status else self.status["bt"]
        if bt is None:
            return "Bluetooth, no disponible"
        return "Bluetooth, " + ("encendido" if bt else "apagado")

    def bat_text(self):
        bat = get_battery()
        if bat is None:
            return "Batería, no disponible"
        return "Batería, %d por ciento%s" % (bat[0], ", cargando" if bat[1] else "")

    def clock_text(self):
        return time.strftime("Fecha y hora, %A %d %B, %H:%M")

    def task_text(self, win):
        active = wscreen.get_active_window()
        is_active = active is not None and active.get_xid() == win.get_xid()
        return "%s, ventana%s" % (win.get_name() or "Sin título", " activa" if is_active else "")

    # --- manejo con el teclado (lo recibe shell.keymode)

    def build_kb_items(self):
        # cada elemento: w (el widget), text (lo que dice), act (enter), ctx (menu), adj (arriba/abajo)
        items = []
        for btn, tip, fn in self.left_items:
            items.append({"w": btn, "text": lambda t=tip: t + ", botón",
                          "act": lambda f=fn: (f(), "exit")[1]})
        items[0]["act"] = self.kb_menu  # el primero es el boton de la rueda/lista
        for btn in self.tasks.get_children():
            win = btn.win
            items.append({"w": btn, "text": lambda w=win: self.task_text(w),
                          "act": lambda w=win: (self.on_task(None, w), "exit")[1]})
        for btn in self.tray.get_children():
            if btn.get_visible():
                items.append({
                    "w": btn,
                    "text": lambda b=btn: "%s, icono de la bandeja" % (b.item.title or "sin nombre"),
                    "act": lambda b=btn: "exit-keep" if self.tray.trigger(b, 1) else "exit",
                    "ctx": lambda b=btn: "exit-keep" if self.tray.trigger(b, 3) else "exit"})
        # volumen: enter abre la cajita; arriba y abajo siguen cambiando el volumen aqui mismo
        items.append({"w": self.vol, "text": self.vol_text, "act": lambda: self.kb_box("sound"),
                      "adj": self.kb_volume})
        items.append({"w": self.net, "text": self.net_text, "act": lambda: self.kb_box("wifi")})
        if self.bt.get_visible():
            items.append({"w": self.bt, "text": self.bt_text, "act": lambda: self.kb_box("bt")})
        if self.bat.get_visible():
            items.append({"w": self.bat, "text": self.bat_text})
        items.append({"w": self.clock, "text": self.clock_text})
        return items

    def kb_box(self, kind):
        # primero se sale del dock y despues (idle) el teclado pasa a la cajita
        GLib.idle_add(self.quick.toggle, kind, True)
        return "exit"

    def kb_menu(self):
        # primero se sale del dock y despues (idle) se entra a la rueda o la lista
        self.pinned = False
        if self.actions is not None:
            GLib.idle_add(self.actions.keyboard_menu)
        return "exit"

    def kb_mute(self):
        if self.actions is not None:
            self.actions.mute()

    def kb_volume(self, delta):
        if self.actions is not None:
            self.actions.volume(delta)

    def kb_bt(self):
        spawn(["bluetoothctl", "power", "off" if get_bt() else "on"])
        GLib.timeout_add(700, self.say_bt)

    def say_bt(self):
        speak.say(self.bt_text(fresh=True), True)
        self.refresh_status()
        return False

    def kb_enter(self):
        self.pinned = True
        self.reveal()
        self.kb_active = True
        self.kb_items = self.build_kb_items()
        self.kb_pos = 0
        self.kb_mark()
        speak.sound("open")
        speak.say("El dock está visible en la pantalla. %s, 1 de %d" % (
            self.kb_items[0]["text"](), len(self.kb_items)), True)

    def kb_mark(self):
        for it in self.kb_items:
            it["w"].get_style_context().remove_class("kb-focus")
        if self.kb_active and self.kb_items:
            w = self.kb_items[self.kb_pos]["w"]
            w.get_style_context().add_class("kb-focus")
            if w.get_parent() is self.tasks:  # que se vea aunque haya muchas ventanas
                a = w.get_allocation()
                self.tasks_sw.get_hadjustment().clamp_page(a.x, a.x + a.width)

    def kb_rebuild(self):
        # cambio la lista de ventanas mientras se navegaba: se rearma y se intenta quedar en el mismo lugar
        current = self.kb_items[self.kb_pos]["w"] if self.kb_items else None
        self.kb_items = self.build_kb_items()
        self.kb_pos = next((i for i, it in enumerate(self.kb_items) if it["w"] is current),
                           min(self.kb_pos, len(self.kb_items) - 1))
        self.kb_mark()

    def kb_move(self, delta):
        self.kb_pos = (self.kb_pos + delta) % len(self.kb_items)
        self.kb_mark()
        speak.sound("move")
        speak.say("%s, %d de %d" % (self.kb_items[self.kb_pos]["text"](), self.kb_pos + 1, len(self.kb_items)), True)

    def on_key(self, ev):
        k = ev.keyval
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        it = self.kb_items[self.kb_pos] if self.kb_items else None
        if k == Gdk.KEY_Escape:
            return "exit"
        if k in (Gdk.KEY_Right, Gdk.KEY_Tab):
            self.kb_move(1)
        elif k in (Gdk.KEY_Left, Gdk.KEY_ISO_Left_Tab):
            self.kb_move(-1)
        elif k == Gdk.KEY_Home:
            self.kb_move(-self.kb_pos)
        elif k == Gdk.KEY_End:
            self.kb_move(len(self.kb_items) - 1 - self.kb_pos)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) and it is not None:
            if it.get("act"):
                return it["act"]()
            speak.say(it["text"](), True)  # sin accion (bateria, hora): se repite lo que dice
        elif (k in (Gdk.KEY_Menu, Gdk.KEY_m) or (k == Gdk.KEY_F10 and shift)) and it is not None:
            if it.get("ctx"):
                return it["ctx"]()
        elif k in (Gdk.KEY_Up, Gdk.KEY_Down) and it is not None and it.get("adj"):
            it["adj"](5 if k == Gdk.KEY_Up else -5)
        return None

    def on_leave(self):
        self.kb_active = False
        self.kb_mark()  # con kb_active apagado, esto quita la marca amarilla
        self.kb_items = []
        self.pinned = False
        self.idle = 0
        speak.sound("close")

    def undo_recent_toggle(self):
        # super+otra tecla: el super solo ya abrio el dock, asi que se deshace
        if time.monotonic() - self.last_toggle < 0.6:
            self.toggle(quiet=True)

    def menu_closed(self):
        self.menu_open = max(0, self.menu_open - 1)
        self.idle = 0

    def at_edge(self, x, y):
        g, e = self.geo, self.cfg["edge_px"]
        bottom = y >= g.y + g.height - e
        top = y <= g.y + e - 1
        if self.cfg["any_edge"]:
            left = x <= g.x + e - 1
            right = x >= g.x + g.width - e
            return bottom or top or left or right
        return bottom if self.cfg["dock_edge"] == "bottom" else top

    def in_dock(self, y):
        g, h = self.geo, self.cfg["dock_height"] + 18
        if self.cfg["dock_edge"] == "bottom":
            return y >= g.y + g.height - h
        return y <= g.y + h

    def pointer_in_dock(self, x, y):
        # usa el rectangulo real del dock, con 24 px de margen
        win = self.get_window()
        if win is None:
            return False
        res = win.get_origin()
        ox, oy = res[-2], res[-1]
        w, h = self.get_allocated_width(), self.get_allocated_height()
        m = 24
        return ox - m <= x <= ox + w + m and oy - m <= y <= oy + h + m

    def poll(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _screen, x, y = seat.get_pointer().get_position()
        edge = self.at_edge(x, y)
        if not self.shown:
            if edge:
                self.reveal()
        elif self.pinned or self.menu_open or edge or self.in_dock(y) or self.pointer_in_dock(x, y):
            self.idle = 0
        else:
            self.idle += 100
            if self.idle >= self.cfg["hide_delay"]:
                self.conceal()
        return True

    # --- botones

    def on_menu(self):
        self.pinned = False
        self.show_menu()

    def on_panel(self):
        self.pinned = False
        self.open_panel()

    def vol_cmd(self, cmd):
        spawn(cmd)
        GLib.timeout_add(250, self._once)

    def _once(self):
        self.refresh_status()
        return False

    def on_vol_scroll(self, _w, ev):
        up = ev.direction == Gdk.ScrollDirection.UP or (
            ev.direction == Gdk.ScrollDirection.SMOOTH and ev.delta_y < 0)
        self.vol_cmd(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@",
                      "5%+" if up else "5%-"])
        return True

    def on_bt(self, _b):
        spawn(["bluetoothctl", "power", "off" if get_bt() else "on"])
        GLib.timeout_add(600, self._once)

    # --- ventanas abiertas

    def on_win_opened(self, _screen, win):
        win.connect("name-changed", self.rebuild_tasks)
        self.rebuild_tasks()

    def rebuild_tasks(self, *_):
        for child in self.tasks.get_children():
            self.tasks.remove(child)
        active = wscreen.get_active_window()
        active_id = active.get_xid() if active is not None else None
        for win in normal_windows():
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            box = Gtk.Box(spacing=6)
            pb = win.get_icon()
            if pb is not None:
                box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            lbl = Gtk.Label(label=win.get_name())
            lbl.set_max_width_chars(18)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(lbl, False, False, 0)
            btn.add(box)
            if win.get_xid() == active_id:
                btn.get_style_context().add_class("task-active")
            btn.connect("clicked", self.on_task, win)
            btn.win = win
            a11y.hover_say(btn, lambda w=win: self.task_text(w))
            self.tasks.pack_start(btn, False, False, 0)
        self.tasks.show_all()
        if self.kb_active:
            self.kb_rebuild()

    def on_task(self, _b, win):
        self.pinned = False
        activate(win)

    # --- estado del sistema

    def refresh_status(self, force=False):
        # preguntar el estado tarda: se hace en un hilo aparte para no trabar la pantalla
        if not (self.shown or force):
            return True
        self.clock.set_text(time.strftime("%a %d %b   %H:%M"))
        if self.status_busy:
            self.status_again = True
        else:
            self.status_busy = True
            threading.Thread(target=self.read_status, daemon=True).start()
        return True

    def read_status(self):
        data = {}
        try:
            data = {"vol": get_volume(), "net": get_network(), "bt": get_bt(), "bat": get_battery()}
        finally:
            GLib.idle_add(self.show_status, data)

    def show_status(self, data):
        self.status_busy = False
        if data:
            self.status = data
            self.paint_status(data)
        if self.status_again:
            self.status_again = False
            self.refresh_status(force=True)
        return False

    def paint_status(self, data):
        v, muted = data["vol"]
        if v is None:
            self.vol.set("audio-volume-muted-symbolic", "--")
        else:
            self.vol.set(volume_icon(v, muted), f"{v}%")

        self.net.set(*data["net"])

        bt = data["bt"]
        if bt is None:
            self.bt.hide()
        else:
            self.bt.set("bluetooth-active-symbolic" if bt else "bluetooth-disabled-symbolic", "")
            self.bt.show()

        bat = data["bat"]
        if bat is None:
            self.bat.hide()
        else:
            pct, charging = bat
            level = min(100, (pct + 5) // 10 * 10)
            icon = f"battery-level-{level}-{'charging-' if charging else ''}symbolic"
            self.bat.set(icon, f"{pct}%")
            self.bat.show()

        self.clock.set_text(time.strftime("%a %d %b   %H:%M"))
