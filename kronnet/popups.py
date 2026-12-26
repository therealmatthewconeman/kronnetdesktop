# kronnet/popups.py - las ventanitas de las notificaciones (la parte visual de notifyd.py)

import os
import re

from . import speak
from ._gi import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango
from .anim import Anim
from .util import icon_pixbuf

CSS = b"""
.kronnet-note { background-color: #2b2b2b; border: 1px solid #555; }
.kronnet-note.critical { border: 2px solid #d9534f; }
.kronnet-note label { color: #f0f0f0; }
.kronnet-note label.summary { font-weight: bold; }
.kronnet-note label.body { color: #cfcfcf; }
.kronnet-note button { background-image: none; background-color: rgba(255,255,255,0.12);
                       border: none; box-shadow: none; color: #f0f0f0; padding: 2px 10px; }
.kronnet-note button:hover { background-color: rgba(255,255,255,0.25); }
"""

W = 360        # ancho de cada notificacion
ICON = 48
MAX_SHOWN = 4  # si llegan mas, se cierran las mas viejas
MARGIN = 16
GAP = 8


def pixbuf_from_hint(img):
    # image-data de la especificacion: (ancho, alto, rowstride, tiene_alpha, bits, canales, datos)
    try:
        w, h, rowstride, has_alpha, bits, _channels, data = img
        pb = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(bytes(data)), GdkPixbuf.Colorspace.RGB, has_alpha, bits, w, h, rowstride)
        return pb.scale_simple(ICON, ICON, GdkPixbuf.InterpType.BILINEAR)
    except (GLib.Error, ValueError, TypeError):
        return None


def pixbuf_from_file(path):
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_size(path, ICON, ICON)
    except GLib.Error:
        return None


def pixbuf_from_name(name):
    try:
        return Gtk.IconTheme.get_default().load_icon(name, ICON, Gtk.IconLookupFlags.FORCE_SIZE)
    except GLib.Error:
        return None


def note_pixbuf(note):
    pb = None
    if note["image"]:
        pb = pixbuf_from_hint(note["image"])
    if pb is None and note["image_path"]:
        pb = pixbuf_from_file(note["image_path"].replace("file://", ""))
    if pb is None and note["icon"]:
        icon = note["icon"].replace("file://", "")
        pb = pixbuf_from_file(icon) if os.path.isabs(icon) else pixbuf_from_name(icon)
    if pb is None and note["desktop_entry"]:
        try:
            info = Gio.DesktopAppInfo.new(note["desktop_entry"] + ".desktop")
        except TypeError:
            info = None
        if info is not None:
            pb = icon_pixbuf(info.get_icon(), ICON)
    if pb is None:
        pb = pixbuf_from_name("dialog-information")
    return pb


def note_text(note):
    # lo que dice kronreader: "Nueva notificación, de Discord: usuario: mensaje"
    text = "Nueva notificación"
    if note["app"]:
        text += ", de %s" % note["app"]
    detail = ": ".join(part for part in (note["summary"], note["body"]) if part)
    return text + (": " + detail if detail else "")


def clean_markup(text):
    # el cuerpo puede traer <b>, <i>, <u>, <a>; si el markup esta roto se muestra como texto
    text = re.sub(r"<img[^>]*>", "", text)
    try:
        Pango.parse_markup(text, -1, "\0")
        return text
    except (GLib.Error, TypeError, ValueError):
        return None


class Popup(Gtk.Window):
    def __init__(self, manager, note):
        super().__init__()
        self.manager = manager
        self.nid = note["id"]
        self.note = note
        self.timer = None
        self.cur = (0, 0)
        self.anim = Anim(manager.cfg)

        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.set_size_request(W, -1)
        self.set_default_size(W, 1)  # ancho fijo: el texto largo se parte en lineas, la ventana no crece
        self.get_style_context().add_class("kronnet-note")

        ev = Gtk.EventBox()
        ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK
                      | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        ev.connect("button-press-event", self.on_press)
        ev.connect("enter-notify-event", lambda *_: self.stop_timer())
        ev.connect("leave-notify-event", self.on_leave)
        self.add(ev)

        row = Gtk.Box(spacing=12, border_width=12)
        ev.add(row)
        self.img = Gtk.Image()
        self.img.set_valign(Gtk.Align.START)
        row.pack_start(self.img, False, False, 0)

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        head = Gtk.Box(spacing=6)
        self.summary = Gtk.Label(xalign=0)
        self.summary.get_style_context().add_class("summary")
        self.summary.set_ellipsize(Pango.EllipsizeMode.END)
        self.summary.set_max_width_chars(26)
        close = Gtk.Button(label="✕")
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.connect("clicked", lambda _b: self.manager.close(self.nid, 2))
        head.pack_start(self.summary, True, True, 0)
        head.pack_end(close, False, False, 0)
        self.body = Gtk.Label(xalign=0, yalign=0)
        self.body.get_style_context().add_class("body")
        self.body.set_line_wrap(True)
        self.body.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.body.set_lines(4)
        self.body.set_ellipsize(Pango.EllipsizeMode.END)
        self.body.set_max_width_chars(36)
        self.body.set_no_show_all(True)  # se muestra solo si la notificacion trae cuerpo
        self.actions = Gtk.Box(spacing=6)
        self.actions.set_no_show_all(True)  # y los botones solo si trae acciones
        col.pack_start(head, False, False, 0)
        col.pack_start(self.body, False, False, 0)
        col.pack_start(self.actions, False, False, 0)
        row.pack_start(col, True, True, 0)

        self.update(note)

    def update(self, note):
        self.note = note
        self.summary.set_text(note["summary"] or note["app"])
        markup = clean_markup(note["body"])
        if markup is None:
            self.body.set_text(note["body"])
        else:
            self.body.set_markup(markup)
        if note["body"]:
            self.body.show()
        else:
            self.body.hide()
        self.img.set_from_pixbuf(note_pixbuf(note))

        ctx = self.get_style_context()
        if note["urgency"] >= 2:
            ctx.add_class("critical")
        else:
            ctx.remove_class("critical")

        for child in self.actions.get_children():
            self.actions.remove(child)
        shown = [(k, label) for k, label in note["actions"] if k != "default"][:3]
        for key, label in shown:
            b = Gtk.Button(label=label)
            b.connect("clicked", lambda _b, k=key: self.manager.invoke(self.nid, k))
            b.show()
            self.actions.pack_start(b, False, False, 0)
        if shown:
            self.actions.show()
        else:
            self.actions.hide()
        self.start_timer()

    # --- tiempo

    def start_timer(self, ms=None):
        self.stop_timer()
        ms = self.note["timeout"] if ms is None else ms
        if ms > 0:
            self.timer = GLib.timeout_add(ms, self.on_timeout)

    def stop_timer(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None

    def on_timeout(self):
        self.timer = None
        self.manager.close(self.nid, 1)
        return False

    def on_leave(self, *_):
        if self.note["timeout"] > 0:
            self.start_timer(2000)  # al sacar el mouse, 2 segundos mas

    def on_press(self, _w, ev):
        if ev.button == 1:
            if any(k == "default" for k, _l in self.note["actions"]):
                self.manager.invoke(self.nid, "default")
        self.manager.close(self.nid, 2)
        return True

    # --- movimiento

    def move_to(self, x, y, start=None):
        if start is not None:
            self.cur = start
            self.move(*start)
        sx, sy = self.cur

        def step(t):
            self.cur = (int(sx + (x - sx) * t), int(sy + (y - sy) * t))
            self.move(*self.cur)

        self.anim.run(200, step)


class Popups:
    # la pila de notificaciones en la esquina de arriba a la derecha
    def __init__(self, cfg, geo):
        self.cfg, self.geo = cfg, geo
        self.popups = []       # la mas nueva primero
        self.on_closed = None  # callback(id, razon), lo pone la shell
        self.on_action = None  # callback(id, tecla)

    def show(self, note):
        for p in self.popups:
            if p.nid == note["id"]:
                p.update(note)
                self.layout()
                return
        p = Popup(self, note)
        self.popups.insert(0, p)
        if self.cfg["reader_notifications"]:
            speak.sound("notify")
            speak.say(note_text(note), False)
        while len(self.popups) > MAX_SHOWN:
            old = self.popups.pop()
            old.stop_timer()
            old.destroy()
            if self.on_closed:
                self.on_closed(old.nid, 1)
        g = self.geo
        p.move(g.x + g.width, g.y + MARGIN)  # arranca fuera de la pantalla y se desliza
        p.show_all()
        self.layout(new=p)

    def layout(self, new=None):
        g = self.geo
        y = g.y + MARGIN
        for p in self.popups:
            w = p.get_allocated_width()
            if w <= 1:
                w = W
            w = min(w, g.width - 2 * MARGIN)
            x = max(g.x + MARGIN, g.x + g.width - w - MARGIN)
            h = p.get_preferred_height_for_width(w)[1]
            p.move_to(x, y, start=(g.x + g.width, y) if p is new else None)
            y += h + GAP

    def dismiss(self, nid):
        # la cerro la app (CloseNotification): sin avisar de vuelta
        self.remove(nid)

    def close(self, nid, reason):
        if self.remove(nid) and self.on_closed:
            self.on_closed(nid, reason)

    def remove(self, nid):
        for p in self.popups:
            if p.nid == nid:
                self.popups.remove(p)
                p.stop_timer()
                p.destroy()
                self.layout()
                return True
        return False

    def invoke(self, nid, key):
        if self.on_action:
            self.on_action(nid, key)
