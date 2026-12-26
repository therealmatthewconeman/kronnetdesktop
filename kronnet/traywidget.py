# kronnet/traywidget.py - los iconos de la bandeja del sistema dentro del dock

import os

from . import a11y, speak
from ._gi import Gdk, GdkPixbuf, GLib, Gtk
from .sni import Tray

SIZE = 22


def pixmap_to_pixbuf(w, h, data):
    # los pixmaps de la bandeja vienen en ARGB; gdk los quiere en RGBA
    data = bytes(data)[:w * h * 4]
    if w <= 0 or h <= 0 or len(data) < w * h * 4:
        return None
    rgba = bytearray(w * h * 4)
    rgba[0::4] = data[1::4]
    rgba[1::4] = data[2::4]
    rgba[2::4] = data[3::4]
    rgba[3::4] = data[0::4]
    pb = GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(bytes(rgba)), GdkPixbuf.Colorspace.RGB, True, 8, w, h, w * 4)
    if (w, h) != (SIZE, SIZE):
        pb = pb.scale_simple(SIZE, SIZE, GdkPixbuf.InterpType.BILINEAR)
    return pb


def menu_text(props, child):
    # lo que dice kronreader al pasar por una opcion del menu
    text = props.get("label", "").replace("_", "")
    if props.get("toggle-type") in ("checkmark", "radio"):
        text += ", marcado" if props.get("toggle-state", 0) == 1 else ", sin marcar"
    if child["children"] or props.get("children-display") == "submenu":
        text += ", submenú"
    if not props.get("enabled", True):
        text += ", desactivado"
    return text


def build_menu(item, node):
    # arma un Gtk.Menu a partir del arbol de dbusmenu
    menu = Gtk.Menu()
    for child in node["children"]:
        p = child["props"]
        if not p.get("visible", True):
            continue
        if p.get("type") == "separator":
            mi = Gtk.SeparatorMenuItem()
        else:
            label = p.get("label", "")
            toggle = p.get("toggle-type", "")
            if toggle in ("checkmark", "radio"):
                mi = Gtk.CheckMenuItem.new_with_mnemonic(label)
                mi.set_active(p.get("toggle-state", 0) == 1)
                if toggle == "radio":
                    mi.set_draw_as_radio(True)
            else:
                mi = Gtk.MenuItem.new_with_mnemonic(label)
            mi.set_sensitive(p.get("enabled", True))
            if child["children"] or p.get("children-display") == "submenu":
                mi.set_submenu(build_menu(item, child))
            else:
                mi.connect("activate", lambda _m, mid=child["id"]: item.menu_event(mid, Gtk.get_current_event_time()))
        if not isinstance(mi, Gtk.SeparatorMenuItem):
            mi.connect("select", lambda _m, t=menu_text(p, child): speak.say(t, True))
        menu.append(mi)
    menu.show_all()
    return menu


class TrayBox(Gtk.Box):
    def __init__(self, dock):
        super().__init__(spacing=2)
        self.dock = dock
        self.buttons = {}
        self.theme_paths = set()
        self.tray = Tray(self.on_added, self.on_removed, self.on_changed)

    def start(self):
        self.tray.start()

    # --- cambios en la bandeja

    def on_added(self, item):
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_no_show_all(True)
        btn.item = item
        btn.add_events(Gdk.EventMask.SCROLL_MASK)
        btn.connect("button-press-event", self.on_press)
        btn.connect("scroll-event", self.on_scroll)
        a11y.hover_say(btn, lambda b=btn: "%s, icono de la bandeja" % (b.item.title or "sin nombre"))
        self.buttons[item.id] = btn
        self.pack_start(btn, False, False, 0)
        self.refresh(item)

    def on_removed(self, item):
        btn = self.buttons.pop(item.id, None)
        if btn is not None:
            self.remove(btn)
            btn.destroy()

    def on_changed(self, item):
        self.refresh(item)

    def refresh(self, item):
        btn = self.buttons.get(item.id)
        if btn is None:
            return
        btn.item = item
        btn.set_tooltip_text(item.title or None)
        img = self.icon_image(item)
        img.show()  # el boton tiene no_show_all, el icono hay que mostrarlo a mano
        btn.set_image(img)
        btn.set_always_show_image(True)
        if item.status == "Passive":
            btn.hide()
        else:
            btn.show_all()
            btn.show()

    def icon_image(self, item):
        theme = Gtk.IconTheme.get_default()
        path = item.icon_theme_path
        if path and path not in self.theme_paths:
            self.theme_paths.add(path)
            theme.append_search_path(path)
        name = item.icon_name
        if item.status == "NeedsAttention" and item.attention_icon_name:
            name = item.attention_icon_name
        if name:
            if os.path.isabs(name):
                try:
                    return Gtk.Image.new_from_pixbuf(
                        GdkPixbuf.Pixbuf.new_from_file_at_size(name, SIZE, SIZE))
                except GLib.Error:
                    pass
            elif theme.has_icon(name):
                img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.LARGE_TOOLBAR)
                img.set_pixel_size(SIZE)
                return img
        pixmaps = item.icon_pixmaps
        if pixmaps:
            w, h, data = min(pixmaps, key=lambda p: abs(p[0] - SIZE))
            pb = pixmap_to_pixbuf(w, h, data)
            if pb is not None:
                return Gtk.Image.new_from_pixbuf(pb)
        img = Gtk.Image.new_from_icon_name("image-missing", Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(SIZE)
        return img

    # --- clics

    def on_press(self, btn, ev):
        self.trigger(btn, ev.button, ev)
        return True

    def trigger(self, btn, button, ev=None):
        # lo mismo que un clic (1 izquierdo, 2 medio, 3 derecho); sin ev viene del teclado.
        # devuelve True si salio un menu
        item = btn.item
        if ev is not None:
            x, y = int(ev.x_root), int(ev.y_root)
        else:
            origin = btn.get_window().get_origin()
            x, y = origin[-2], origin[-1]
        if button == 1:
            if item.item_is_menu and item.menu_path:
                return self.popup_menu(btn, item, x, y, ev)
            item.activate(x, y)
        elif button == 2:
            item.secondary_activate(x, y)
        elif button == 3:
            if item.menu_path:
                return self.popup_menu(btn, item, x, y, ev)
            item.context_menu(x, y)
        return False

    def on_scroll(self, btn, ev):
        up = ev.direction == Gdk.ScrollDirection.UP or (
            ev.direction == Gdk.ScrollDirection.SMOOTH and ev.delta_y < 0)
        btn.item.scroll(-1 if up else 1, "vertical")
        return True

    def popup_menu(self, btn, item, x, y, ev):
        node = item.get_menu()
        if node is None:
            item.context_menu(x, y)
            return False
        menu = build_menu(item, node)
        self.dock.menu_open += 1  # el dock no se esconde mientras haya un menu abierto
        menu.connect("deactivate", self.on_menu_closed)
        speak.sound("open")
        speak.say("Menú de %s" % (item.title or "la bandeja"), True)
        if self.dock.cfg["dock_edge"] == "bottom":
            menu.popup_at_widget(btn, Gdk.Gravity.NORTH_WEST, Gdk.Gravity.SOUTH_WEST, ev)
        else:
            menu.popup_at_widget(btn, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, ev)
        return True

    def on_menu_closed(self, _menu):
        self.dock.menu_closed()
        speak.sound("close")
