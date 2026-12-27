# kronnet/panel.py - el panel de control

import shutil

from . import a11y, speak, theme
from ._gi import Gdk, Gtk
from .system import get_brightness, get_layout, get_volume
from .util import spawn, all_apps
from .about import show_about


def make_scale(lo, hi, step, value, callback):
    s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
    s.set_digits(0)
    s.set_value(value)
    s.connect("value-changed", lambda w: callback(int(w.get_value())))
    return s


class Panel(Gtk.Window):
    def __init__(self, cfg, on_change):
        super().__init__(title="Panel de control")
        self.cfg, self.on_change = cfg, on_change
        self.set_default_size(900, 600)
        self.connect("delete-event", self.on_close)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.add(self.stack)

        pages = [
            ("Apariencia", "preferences-desktop-wallpaper", self.rows_appearance()),
            ("Dock", "preferences-system-windows", self.rows_dock()),
            ("Sistema", "computer", self.rows_system()),
            ("Al prender", "system-run", self.rows_autorun()),
            ("Accesibilidad", "preferences-desktop-accessibility", self.rows_access()),
        ]

        home = Gtk.Box(spacing=40, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        for name, icon, rows in pages:
            self.add_page(name, rows)
            btn = Gtk.Button()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=16)
            box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG), False, False, 0)
            box.pack_start(Gtk.Label(label=name), False, False, 0)
            btn.add(box)
            btn.connect("clicked", lambda _b, n=name: self.go_page(n))
            home.pack_start(btn, False, False, 0)
        # boton "Acerca de": abre su propia ventana (about.py)
        about = Gtk.Button()
        inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=16)
        inside.pack_start(Gtk.Image.new_from_icon_name("help-about", Gtk.IconSize.DIALOG), False, False, 0)
        inside.pack_start(Gtk.Label(label="Acerca de"), False, False, 0)
        about.add(inside)
        about.connect("clicked", lambda _b: show_about())
        home.pack_start(about, False, False, 0)
        self.stack.add_named(home, "inicio")
        a11y.watch(self)        # kronreader: hover y cambios de valor
        a11y.watch_focus(self)  # y donde cae el foco al usar tab
        self.connect("key-press-event", self.on_key)

    def go_page(self, name):
        self.stack.set_visible_child_name(name)
        speak.sound("ok")
        speak.say("Panel de control" if name == "inicio" else "Ajustes de " + name, True)

    def on_key(self, _w, ev):
        # escape: vuelve al inicio del panel; desde el inicio, lo cierra
        if ev.keyval == Gdk.KEY_Escape:
            if self.stack.get_visible_child_name() != "inicio":
                self.go_page("inicio")
            else:
                self.hide()
            return True
        return False

    def open(self):
        self.show_all()  # primero mostrar: gtk ignora el cambio de pagina si aun esta oculta
        self.stack.set_visible_child_name("inicio")
        self.present()
        speak.say("Panel de control", True)

    def on_close(self, *_):
        self.hide()
        return True

    def add_page(self, name, rows):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, border_width=24)
        back = Gtk.Button(label="← Volver")
        back.set_halign(Gtk.Align.START)
        back.connect("clicked", lambda _b: self.go_page("inicio"))
        title = Gtk.Label(xalign=0)
        title.set_markup(f"<big><b>{name}</b></big>")
        grid = Gtk.Grid(column_spacing=16, row_spacing=14)
        for i, (text, widget) in enumerate(rows):
            grid.attach(Gtk.Label(label=text, xalign=0), 0, i, 1, 1)
            widget.set_hexpand(True)
            widget.get_accessible().set_name(text)  # para que kronreader sepa que es
            grid.attach(widget, 1, i, 1, 1)
        box.pack_start(back, False, False, 0)
        box.pack_start(title, False, False, 0)
        box.pack_start(grid, False, False, 0)
        self.stack.add_named(box, name)

    def set_cfg(self, key, value, kind):
        self.cfg[key] = value
        self.on_change(kind)

    def color_button(self, key):
        rgba = Gdk.RGBA()
        rgba.parse(self.cfg[key] or self.cfg["accent"])
        b = Gtk.ColorButton()
        b.set_rgba(rgba)
        b.connect("color-set", lambda w: self.set_cfg(key, w.get_rgba().to_string(), "wheel"))
        return b

    def accent_row(self):
        box = Gtk.Box(spacing=6)
        custom = Gtk.ColorButton(title="Tu propio color")

        def show(color):
            rgba = Gdk.RGBA()
            rgba.parse(color)
            custom.set_rgba(rgba)

        def choose(color):
            self.cfg["ring"] = ""  # el anillo vuelve a seguir al color preferido
            self.set_cfg("accent", color, "theme")

        for name, color in theme.PRESETS:
            b = Gtk.Button(label=name)
            b.connect("clicked", lambda _b, c=color: (show(c), choose(c)))
            box.pack_start(b, False, False, 0)
        show(self.cfg["accent"])
        custom.connect("color-set", lambda w: choose(w.get_rgba().to_string()))
        box.pack_start(custom, False, False, 0)
        return box

    def wallpaper_row(self):
        chooser = Gtk.FileChooserButton(title="Elige una imagen",
                                        action=Gtk.FileChooserAction.OPEN)
        flt = Gtk.FileFilter()
        flt.set_name("imagenes")
        flt.add_pixbuf_formats()
        chooser.add_filter(flt)
        if self.cfg["wallpaper"]:
            chooser.set_filename(self.cfg["wallpaper"])
        chooser.connect("file-set", lambda w: self.set_cfg("wallpaper", w.get_filename() or "", "wallpaper"))

        clear = Gtk.Button(label="Quitar")

        def on_clear(_b):
            chooser.unselect_all()
            self.set_cfg("wallpaper", "", "wallpaper")

        clear.connect("clicked", on_clear)
        box = Gtk.Box(spacing=8)
        box.pack_start(chooser, True, True, 0)
        box.pack_start(clear, False, False, 0)
        return box

    def rows_appearance(self):
        mode = Gtk.ComboBoxText()
        for key, label in (("fill", "Cubrir toda la pantalla"),
                           ("fit", "Ajustar sin recortar"),
                           ("stretch", "Estirar")):
            mode.append(key, label)
        mode.set_active_id(self.cfg["wallpaper_mode"])
        mode.connect("changed", lambda w: self.set_cfg("wallpaper_mode", w.get_active_id(), "wallpaper"))

        anim = Gtk.Switch()
        anim.set_halign(Gtk.Align.START)
        anim.set_active(self.cfg["animations"])
        anim.connect("notify::active", lambda w, _p: self.set_cfg("animations", w.get_active(), "anim"))

        return [
            ("Color preferido", self.accent_row()),
            ("Fondo de pantalla", self.wallpaper_row()),
            ("Ajuste del fondo", mode),
            ("Color de fondo", self.color_button("bg")),
            ("Color del anillo", self.color_button("ring")),
            ("Tamaño de los iconos", make_scale(
                32, 128, 8, self.cfg["icon_size"],
                lambda v: self.set_cfg("icon_size", v, "wheel"))),
            ("Animaciones", anim),
        ]

    def rows_access(self):
        reader = Gtk.Switch()
        reader.set_halign(Gtk.Align.START)
        reader.set_active(self.cfg["reader_enabled"])
        reader.connect("notify::active", lambda w, _p: self.set_cfg("reader_enabled", w.get_active(), "reader"))

        voice = Gtk.ComboBoxText()
        for code, label in (("es-419", "Español latinoamericano"), ("es", "Español de españa"), ("en-us", "inglés")):
            voice.append(code, label)
        voice.set_active_id(self.cfg["reader_voice"])
        voice.connect("changed", lambda w: self.set_cfg("reader_voice", w.get_active_id(), "reader_reload"))

        volume = make_scale(20, 200, 10, self.cfg["reader_volume"],
                            lambda v: self.set_cfg("reader_volume", v, "reader_reload"))
        rate = make_scale(80, 400, 10, self.cfg["reader_rate"],
                          lambda v: self.set_cfg("reader_rate", v, "reader_reload"))

        def switch(key, kind):
            sw = Gtk.Switch()
            sw.set_halign(Gtk.Align.START)
            sw.set_active(self.cfg[key])
            sw.connect("notify::active", lambda w, _p: self.set_cfg(key, w.get_active(), kind))
            return sw

        test = Gtk.Button(label="Probar la voz")
        test.connect("clicked", lambda _b: speak.say("Esta es la voz de KronReader", True))
        return [
            ("Lector de pantalla (kronreader)", reader),
            ("Voz", voice),
            ("Velocidad", rate),
            ("Volumen de la voz", volume),
            ("Leer otras apps (at-spi)", switch("reader_atspi", "reader_reload")),
            ("Leer lo que hay bajo el mouse", switch("reader_hover", "reader_reload")),
            ("Leer las notificaciones", switch("reader_notifications", "none")),
            ("Sonidos", switch("reader_sounds", "reader_reload")),
            ("probar", test),
        ]

    def rows_dock(self):
        edge = Gtk.ComboBoxText()
        edge.append("bottom", "Abajo")
        edge.append("top", "Arriba")
        edge.set_active_id(self.cfg["dock_edge"])
        edge.connect("changed", lambda w: self.set_cfg("dock_edge", w.get_active_id(), "dock"))

        any_edge = Gtk.Switch()
        any_edge.set_halign(Gtk.Align.START)
        any_edge.set_active(self.cfg["any_edge"])
        any_edge.connect("notify::active", lambda w, _p: self.set_cfg("any_edge", w.get_active(), "dock"))

        return [
            ("Posicion del dock", edge),
            ("Alto del dock", make_scale(
                40, 96, 4, self.cfg["dock_height"],
                lambda v: self.set_cfg("dock_height", v, "dock"))),
            ("Esconder tras (ms)", make_scale(
                500, 10000, 250, self.cfg["hide_delay"],
                lambda v: self.set_cfg("hide_delay", v, "dock"))),
            ("Mostrar al tocar cualquier borde", any_edge),
        ]

    def rows_autorun(self):
        # arriba: elegir una app y añadirla. abajo: las elegidas, cada una con su boton "Quitar"
        chooser = Gtk.ComboBoxText()
        apps = {a.get_id(): a.get_name() for a in all_apps() if a.get_id()}
        for app_id, name in apps.items():
            chooser.append(app_id, name)
        chosen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        def redraw():
            for child in chosen.get_children():
                chosen.remove(child)
            for app_id in self.cfg["autorun"]:
                row = Gtk.Box(spacing=8)
                row.pack_start(Gtk.Label(label=apps.get(app_id, app_id), xalign=0), True, True, 0)
                remove = Gtk.Button(label="Quitar")
                remove.connect("clicked", lambda _b, i=app_id: change(i, False))
                row.pack_end(remove, False, False, 0)
                chosen.pack_start(row, False, False, 0)
            if not self.cfg["autorun"]:
                chosen.pack_start(Gtk.Label(label="Ninguna todavía", xalign=0), False, False, 0)
            chosen.show_all()

        def change(app_id, add):
            # se guarda una lista nueva (no se toca la vieja)
            rest = [i for i in self.cfg["autorun"] if i != app_id]
            self.set_cfg("autorun", rest + [app_id] if add else rest, "none")
            redraw()

        add = Gtk.Button(label="Añadir")
        add.connect("clicked", lambda _b: chooser.get_active_id() and change(chooser.get_active_id(), True))
        picker = Gtk.Box(spacing=8)
        picker.pack_start(chooser, True, True, 0)
        picker.pack_start(add, False, False, 0)
        redraw()
        return [("Elegir app", picker), ("Se abren solas", chosen)]

    def rows_system(self):
        rows = []

        vol, _muted = get_volume()
        rows.append(("Volumen", make_scale(
            0, 100, 1, vol if vol is not None else 50,
            lambda v: spawn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v}%"]))))

        bri = get_brightness()
        if bri is not None:
            rows.append(("Brillo", make_scale(
                5, 100, 1, bri, lambda v: spawn(["brightnessctl", "set", f"{v}%"]))))
        else:
            rows.append(("Brillo", Gtk.Label(label="Instala brightnessctl", xalign=0)))

        layout = Gtk.ComboBoxText()
        for code, label in (("latam", "Español latinoamericano"), ("es", "Español de españa"), ("us", "Inglés (EE. UU.)")):
            layout.append(code, label)
        layout.set_active_id(get_layout())
        layout.connect("changed", lambda w: spawn(["setxkbmap", w.get_active_id()]))
        rows.append(("Teclado", layout))

        for key, label in (("notifications", "Mostrar notificaciones"),
                           ("lock_on_suspend", "Bloquear al suspender")):
            sw = Gtk.Switch()
            sw.set_halign(Gtk.Align.START)
            sw.set_active(self.cfg[key])
            sw.connect("notify::active", lambda w, _p, k=key: self.set_cfg(k, w.get_active(), "none"))
            rows.append((label, sw))

        tools = Gtk.Box(spacing=8)
        for label, cmd in (("Red…", "nm-connection-editor"),
                           ("Bluetooth…", "blueman-manager"),
                           ("Sonido…", "pavucontrol")):
            b = Gtk.Button(label=label)
            b.set_sensitive(shutil.which(cmd) is not None)
            b.connect("clicked", lambda _b, c=cmd: spawn([c]))
            tools.pack_start(b, False, False, 0)
        rows.append(("Herramientas", tools))
        return rows
