# kronnet/applist.py - la lista de apps con busqueda (tipo j4-dmenu-desktop)

import os
import threading

from . import a11y, filesearch, speak
from ._gi import Gdk, Gio, GLib, Gtk, Pango
from .util import all_apps, icon_pixbuf, launch_app


class FileHit:
    # un archivo encontrado. tiene los mismos metodos que una app (get_name, launch...)
    # para que el resto de la lista lo trate igual
    def __init__(self, path):
        self.path = path

    def get_id(self):
        return "file:" + self.path

    def get_name(self):
        return os.path.basename(self.path)

    def get_icon(self):
        if os.path.isdir(self.path):
            return Gio.content_type_get_icon("inode/directory")
        return Gio.content_type_get_icon(Gio.content_type_guess(self.path, None)[0])

    def launch(self, _files, context):
        # lo abre con el programa que tengas para ese tipo de archivo
        Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(self.path, None), context)


class AppList(Gtk.Box):
    def __init__(self, cfg, on_changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, border_width=80)
        self.cfg = cfg
        self.on_changed = on_changed
        self.syncing = False
        self.rows = []
        self.hover_row = None
        self.say_timer = None
        self.file_rows = []     # filas de archivos encontrados
        self.file_timer = None  # espera a que termines de escribir
        self.file_request = 0   # numero de la busqueda actual

        self.entry = Gtk.SearchEntry()
        self.entry.set_placeholder_text("Escribe para buscar una app o un archivo")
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
        self.clear_files()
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
        if row.star is None:  # es un archivo: ya viene filtrado por filesearch.py
            return True
        words = self.entry.get_text().lower().split()
        return all(w in row.haystack for w in words)

    def on_search(self, *_):
        self.list.invalidate_filter()
        first = next((r for r in self.rows if self.match(r)), None)
        if first is not None:
            self.list.select_row(first)

    def on_typed(self, *_):
        # el usuario escribio: se filtra y, un momento despues, kronreader dice cuantos resultados hay
        self.clear_files()
        self.file_timer = GLib.timeout_add(350, self.search_files)
        self.on_search()
        if self.say_timer is not None:
            GLib.source_remove(self.say_timer)
        self.say_timer = GLib.timeout_add(450, self.say_results)

    # --- archivos

    def clear_files(self):
        # borra los resultados viejos y cancela la busqueda que estuviera en marcha
        self.file_request += 1
        if self.file_timer is not None:
            GLib.source_remove(self.file_timer)
            self.file_timer = None
        for row in self.file_rows:
            self.list.remove(row)
            self.rows.remove(row)
        self.file_rows = []

    def search_files(self):
        self.file_timer = None
        number, query = self.file_request, self.entry.get_text()

        def run():  # en un hilo, para que escribir no se trabe
            paths = filesearch.search(query, cancelled=lambda: number != self.file_request)
            GLib.idle_add(self.show_files, number, paths)

        threading.Thread(target=run, daemon=True).start()
        return False

    def show_files(self, number, paths):
        if number != self.file_request:  # ya escribiste otra cosa
            return False
        for path in paths:
            hit = FileHit(path)
            row = Gtk.ListBoxRow()
            row.app, row.star, row.haystack = hit, None, ""
            box = Gtk.Box(spacing=12, border_width=6)
            pb = icon_pixbuf(hit.get_icon(), 32)
            if pb is not None:
                box.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            # nombre y, mas pequeño, en que carpeta esta (~ = tu carpeta personal)
            where = os.path.dirname(path).replace(os.path.expanduser("~"), "~", 1)
            label = Gtk.Label(label="%s   (%s)" % (hit.get_name(), where), xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(label, True, True, 0)
            row.add(box)
            row.show_all()
            self.list.add(row)
            self.rows.append(row)
            self.file_rows.append(row)
        if paths:
            if self.list.get_selected_row() is None or not self.match(self.list.get_selected_row()):
                self.list.select_row(self.file_rows[0])
            elif not any(self.match(r) for r in self.rows if r.star is not None):
                self.list.select_row(self.file_rows[0])
            speak.say("%d archivos" % len(paths), False)
        return False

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
            speak.say("%s, %s" % (row.app.get_name(), "aplicación" if row.star else "archivo"), True)
        return False

    def toggle_selected_favorite(self):
        row = self.list.get_selected_row()
        if row is None or row.star is None:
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
            if row.star is None:
                continue
            row.star.set_label("★" if row.app.get_id() in favs else "☆")

    def focus_search(self):
        self.entry.set_text("")
        self.entry.grab_focus()
