# kronnet/quick.py - las "cajitas" que se abren sobre el dock (sonido, wifi, bluetooth).
#
# como funciona:
#   1. el dock llama a toggle("wifi") cuando tocas su icono
#   2. la cajita sale de una vez con "Buscando…"
#   3. un hilo pregunta los datos a netinfo.py, para no trabar la pantalla
#   4. al llegar los datos se arman los botones
#
# con teclado: flechas para moverse, enter para elegir, escape para cerrar.

import threading

from . import a11y, netinfo, speak
from ._gi import Gdk, GLib, Gtk, Pango
from .windows import wscreen

WIDTH = 320
TITLES = {"sound": "Sonido", "wifi": "Wi-Fi", "bt": "Bluetooth"}
LOADERS = {"sound": netinfo.sound_rows, "wifi": netinfo.wifi_rows, "bt": netinfo.bt_rows}


class QuickBox(Gtk.Window):
    def __init__(self, dock):
        super().__init__()
        self.dock = dock
        self.kind = None      # que cajita esta abierta (None = ninguna)
        self.buttons = []     # los botones que se pueden tocar
        self.pos = 0          # cual esta elegido con el teclado
        self.keyboard = False
        self.request = 0      # numero del ultimo pedido, para ignorar respuestas viejas

        # tipo "dock": no roba el foco a tus ventanas
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.get_style_context().add_class("kronnet-box")
        # recorta las esquinas de la ventana usando la misma funcion del dock
        self.connect("size-allocate", lambda w, area: type(dock).redondear(w, w, area))

        self.column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=10)
        self.add(self.column)

        # si te vas a otra ventana, la cajita se cierra sola
        wscreen.connect("active-window-changed", self.on_window_changed)

    # --- abrir y cerrar

    def toggle(self, kind, keyboard=False):
        if self.kind == kind and not keyboard:  # tocar el mismo icono otra vez la cierra
            self.close_box()
            return False
        if self.kind is None:
            self.dock.menu_open += 1  # mientras haya cajita, el dock no se esconde
        self.kind, self.pos, self.keyboard = kind, 0, keyboard
        self.show_rows([("Buscando…", None, False)])
        self.load(LOADERS[kind])
        if keyboard:
            self.dock.keymode.enter(self, self)
        return False  # para que GLib.idle_add no la llame otra vez

    def close_box(self):
        if self.kind is None:
            return False
        self.kind = None
        self.request += 1
        if self.dock.keymode.target is self:
            self.dock.keymode.leave()
        self.hide()
        self.dock.menu_closed()
        return False

    def on_window_changed(self, *_):
        active = wscreen.get_active_window()
        if self.kind and active is not None and active.get_window_type().value_nick == "normal":
            self.close_box()

    # --- pedir datos sin trabar la pantalla

    def load(self, work):
        # "work" es lento: corre en un hilo y el resultado vuelve con idle_add
        self.request += 1
        number = self.request

        def run():
            try:
                result = work()
            except Exception as e:  # que una falla no deje la cajita en "Buscando…" para siempre
                print("kronnet: cajita:", e)
                result = [("Algo falló", None, False)]
            GLib.idle_add(self.loaded, number, result)

        threading.Thread(target=run, daemon=True).start()

    def loaded(self, number, rows):
        if number == self.request and self.kind:
            self.show_rows(rows)
        return False

    def do(self, action):
        # se toco un boton: hacer su accion y despues volver a leer como quedo todo
        kind = self.kind
        self.request += 1
        number = self.request

        def run():
            result = action()
            GLib.idle_add(self.done, number, kind, result)

        threading.Thread(target=run, daemon=True).start()

    def done(self, number, kind, result):
        self.dock.refresh_status(force=True)  # que el icono del dock se ponga al dia
        if number != self.request or self.kind != kind:
            return False
        if result == "close":
            self.close_box()
        elif result == "rescan":
            self.show_rows([("Buscando redes…", None, False)])
            self.load(lambda: netinfo.wifi_rows(rescan=True))
        elif isinstance(result, tuple) and result[0] == "password":
            self.ask_password(result[1])
        elif isinstance(result, tuple):  # ("error", "mensaje")
            speak.say(result[1], True)
            self.show_rows([(result[1], None, False)])
        else:
            self.load(LOADERS[kind])
        return False

    def ask_password(self, name):
        # ventana normal (si recibe foco) para escribir la clave del wifi
        self.close_box()
        dialog = Gtk.Dialog(title="Clave de " + name)
        dialog.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Conectar", Gtk.ResponseType.OK)
        entry = Gtk.Entry(visibility=False, activates_default=True, width_chars=28)
        area = dialog.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        area.add(Gtk.Label(label="Escribe la clave de " + name, xalign=0))
        area.add(entry)
        dialog.set_default_response(Gtk.ResponseType.OK)

        def answered(d, response):
            password = entry.get_text()
            d.destroy()
            if response == Gtk.ResponseType.OK and password:
                threading.Thread(target=netinfo.connect_wifi, args=(name, False, password),
                                 daemon=True).start()

        dialog.connect("response", answered)
        dialog.show_all()
        speak.say("Escribe la clave de " + name, True)

    # --- dibujar

    def show_rows(self, rows):
        for child in self.column.get_children():
            self.column.remove(child)
        title = Gtk.Label(label=TITLES[self.kind], xalign=0)
        title.get_style_context().add_class("title")
        self.column.pack_start(title, False, False, 0)

        self.buttons = []
        for text, action, marked in rows:
            label = Gtk.Label(label=("● " if marked else "") + text, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_max_width_chars(34)
            if action is None:  # informacion: texto suelto
                self.column.pack_start(label, False, False, 2)
                continue
            button = Gtk.Button()
            button.add(label)
            button.text = text + (", en uso" if marked else "")  # lo que dice kronreader
            button.connect("clicked", lambda _b, f=action: self.do(f))
            a11y.hover_say(button, lambda t=button.text: t)
            self.column.pack_start(button, False, False, 0)
            self.buttons.append(button)

        close = Gtk.Button(label="Cerrar")
        close.text = "Cerrar"
        close.connect("clicked", lambda _b: self.close_box())
        self.column.pack_start(close, False, False, 0)
        self.buttons.append(close)

        self.pos = min(self.pos, len(self.buttons) - 1)
        self.mark()
        self.column.show_all()
        self.place()

    def place(self):
        # a la derecha, pegada al dock (arriba de el si el dock esta abajo)
        geo, dock = self.dock.geo, self.dock
        self.resize(WIDTH, 1)
        self.set_size_request(WIDTH, -1)
        self.show()
        height = self.get_preferred_height()[0]
        dock_top = dock.dock_y(False)
        if dock.cfg["dock_edge"] == "bottom":
            y = dock_top - height - 8
        else:
            y = dock_top + dock.get_preferred_height()[0] + 8
        self.move(geo.x + geo.width - WIDTH - 10, y)

    # --- teclado (lo llama keynav.py)

    def mark(self):
        for i, button in enumerate(self.buttons):
            style = button.get_style_context()
            if self.keyboard and i == self.pos:
                style.add_class("kb-focus")
            else:
                style.remove_class("kb-focus")

    def on_key(self, ev):
        k = ev.keyval
        if k == Gdk.KEY_Escape:
            GLib.idle_add(self.close_box)
            return "exit"
        if k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Tab):
            self.pos = (self.pos + (-1 if k == Gdk.KEY_Up else 1)) % len(self.buttons)
            self.mark()
            speak.sound("move")
            speak.say(self.buttons[self.pos].text, True)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.buttons[self.pos].clicked()
        return None

    def on_leave(self):
        # se solto el teclado (por un clic, por ejemplo): la cajita sigue abierta para el mouse
        self.keyboard = False
        self.mark()
