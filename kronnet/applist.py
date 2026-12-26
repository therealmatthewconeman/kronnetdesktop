# kronnet/applist.py - la lista de apps con busqueda (tipo j4-dmenu-desktop)

from . import a11y, speak
from ._gi import Gdk, GLib, Gtk
from .util import all_apps, icon_pixbuf, launch_app


class AppList(Gtk.Box):
    def __init__(self, cfg, on_changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=80)
        self.cfg = cfg
        self.on_changed = on_changed
        self.syncing = False
        self.rows = []
        self.hover_row = None
        self.say_timer = None

        self.entry = Gtk.SearchEntry()
        self.entry.set_placeholder_text("escribe para buscar una app")
        self.entry.connect("search-changed", self.on_typed)
        self.entry.connect("activate", self.on_activate)
        self.entry.connect("key-press-event", self.on_key)

        self.list = Gtk.ListBox()
        self.list.set_filter_func(self.match)
        self.list.connect("row-activated", lambda _l, row: launch_app(row.app))
        self.list.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        self.list.connect("motion-notify-event", self.on_hover)
        self.sw = Gtk.ScrolledWindow()
        self.sw.set_vexpand(True)
        self.sw.add(self.list)

        self.pack_start(self.entry, False, False, 0)
        self.pack_start(self.sw, True, True, 0)

        self.populate()

    def populate(self):
        # arma la lista; se vuelve a llamar cuando se instala o quita una app
        sel = self.list.get_selected_row()
        sel_id = sel.app.get_id() if sel is not None else None
        for row in self.rows:
            self.list.remove(row)
        self.rows = []
        favs = self.cfg["favorites"]
        for app in all_apps():
            row = Gtk.ListBoxRow()
            row.app = app
            generic = app.get_generic_name() or ""
            row.haystack = f"{app.get_name()} {generic} {app.get_id()}".lower()

            box = Gtk.Box(spacing=12, border_width=6)
            pb = icon_pixbuf(app.get_icon(), 32)
            if pb is not None:
                box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            box.pack_start(Gtk.Label(label=app.get_name(), xalign=0), True, True, 0)

            star = Gtk.Button(label="★" if app.get_id() in favs else "☆")
            star.set_relief(Gtk.ReliefStyle.NONE)
            star.connect("clicked", self.on_star, app)
            a11y.hover_say(star, lambda a=app: "%s, %s" % (
                a.get_name(), "quitar de la rueda" if a.get_id() in self.cfg["favorites"] else "añadir a la rueda"))
            row.star = star
            box.pack_end(star, False, False, 0)

            row.add(box)
            self.list.add(row)
            self.rows.append(row)
        self.list.show_all()
        self.on_search()
        if sel_id is not None:
            for row in self.rows:
                if row.app.get_id() == sel_id and self.match(row):
                    self.list.select_row(row)
                    break

    def match(self, row):
        words = self.entry.get_text().lower().split()
        return all(w in row.haystack for w in words)

    def on_search(self, *_):
        self.list.invalidate_filter()
        first = next((r for r in self.rows if self.match(r)), None)
        if first is not None:
            self.list.select_row(first)

    def on_typed(self, *_):
        # el usuario escribio: se filtra y, un momento despues, kronreader dice cuantos resultados hay
        self.on_search()
        if self.say_timer is not None:
            GLib.source_remove(self.say_timer)
        self.say_timer = GLib.timeout_add(450, self.say_results)

    def say_results(self):
        self.say_timer = None
        visible = [r for r in self.rows if self.match(r)]
        if not visible:
            speak.say("Sin resultados", False)
        else:
            speak.say("%d resultados. %s" % (len(visible), visible[0].app.get_name()), False)
        return False

    def on_hover(self, _w, ev):
        row = self.list.get_row_at_y(int(ev.y))
        if row is not None and row is not self.hover_row:
            self.hover_row = row
            speak.sound("tick")
            speak.say("%s, aplicación" % row.app.get_name(), True)
        return False

    def toggle_selected_favorite(self):
        row = self.list.get_selected_row()
        if row is None:
            return
        was = row.app.get_id() in self.cfg["favorites"]
        self.on_star(row.star, row.app)
        speak.sound("ok")
        speak.say("%s %s la rueda" % (row.app.get_name(), "quitado de" if was else "añadido a"), True)

    def on_activate(self, *_):
        row = self.list.get_selected_row()
        if row is not None:
            speak.sound("ok")
            speak.say("Abriendo %s" % row.app.get_name(), True)
            launch_app(row.app)
            self.entry.set_text("")

    def on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Down:
            self.move_sel(1)
            return True
        if ev.keyval == Gdk.KEY_Up:
            self.move_sel(-1)
            return True
        return False

    def move_sel(self, delta):
        visible = [r for r in self.rows if self.match(r)]
        if not visible:
            return
        cur = self.list.get_selected_row()
        i = visible.index(cur) if cur in visible else -1
        i = max(0, min(len(visible) - 1, i + delta))
        self.list.select_row(visible[i])
        a = visible[i].get_allocation()
        self.sw.get_vadjustment().clamp_page(a.y, a.y + a.height)
        speak.sound("move")
        speak.say("%s, %d de %d" % (visible[i].app.get_name(), i + 1, len(visible)), True)

    def on_star(self, _btn, app):
        favs = self.cfg["favorites"]
        fid = app.get_id()
        if fid in favs:
            while fid in favs:
                favs.remove(fid)
        else:
            favs.append(fid)
        self.cfg.save()
        self.on_changed()

    def sync_stars(self):
        favs = self.cfg["favorites"]
        for row in self.rows:
            row.star.set_label("★" if row.app.get_id() in favs else "☆")

    def focus_search(self):
        self.entry.set_text("")
        self.entry.grab_focus()
