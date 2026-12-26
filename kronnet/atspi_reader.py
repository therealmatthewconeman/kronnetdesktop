# kronnet/atspi_reader.py - kronreader lee otras apps con AT-SPI, como orca:
# donde esta el foco, lo que se escribe, el cursor en los textos y (si se pide) lo que hay bajo el mouse
#
# necesita la libreria de AT-SPI para python (fedora: at-spi2-core, debian: gir1.2-atspi-2.0).
# ojo: esta parte no se pudo probar con apps de verdad. con KRONNET_DEBUG=1 en el entorno,
# kronreader muestra cada evento en la consola, para ver que pasa.

import os
import sys
import time

from gi.repository import Gio, GLib

from .paths import LOCK_PIDFILE, PIDFILE

try:
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
except (ImportError, ValueError):
    Atspi = None

EVENTS = (
    "object:state-changed:focused",   # el foco llego a otro boton, campo, menu...
    "object:text-caret-moved",        # el cursor se movio dentro de un texto
    "object:text-changed:insert",     # se escribio algo
)

# nombre del rol (en ingles, como lo da at-spi) -> como se dice
ROLES = {
    "push button": "botón", "toggle button": "botón de alternar", "check box": "casilla",
    "radio button": "opción", "menu item": "elemento de menú", "check menu item": "elemento de menú marcable",
    "radio menu item": "elemento de menú", "menu": "menú", "menu bar": "barra de menús",
    "text": "campo de texto", "entry": "campo de texto", "password text": "campo de contraseña",
    "link": "enlace", "list item": "elemento de lista", "list": "lista", "combo box": "lista desplegable",
    "page tab": "pestaña", "page tab list": "pestañas", "slider": "deslizador",
    "spin button": "selector numérico", "heading": "encabezado", "label": "etiqueta",
    "table cell": "celda", "tree item": "elemento de árbol", "tool bar": "barra de herramientas",
    "dialog": "diálogo", "alert": "alerta", "document web": "página web", "document frame": "documento",
    "paragraph": "párrafo", "image": "imagen", "icon": "icono", "terminal": "terminal",
    "scroll bar": "barra de desplazamiento", "progress bar": "barra de progreso",
}
CHECKABLE = ("check box", "radio button", "toggle button", "check menu item", "radio menu item")
VALUED = ("slider", "spin button", "scroll bar", "progress bar")
NAME_FROM_CHILDREN = ("list item", "table cell", "tree item", "page tab")

# como se dicen los caracteres sueltos
CHARS = {
    " ": "espacio", "\n": "nueva línea", "\t": "tabulador", ".": "punto", ",": "coma", ";": "punto y coma",
    ":": "dos puntos", "!": "admiración", "¡": "abre admiración", "?": "interrogación", "¿": "abre interrogación",
    "-": "guion", "_": "guion bajo", "/": "barra", "\\": "barra invertida", "(": "abre paréntesis",
    ")": "cierra paréntesis", "@": "arroba", "#": "numeral", "$": "dólar", "%": "por ciento", "&": "y",
    "*": "asterisco", "+": "más", "=": "igual", '"': "comillas", "'": "apóstrofo", "<": "menor que",
    ">": "mayor que", "[": "abre corchete", "]": "cierra corchete", "{": "abre llave", "}": "cierra llave",
}


def debug(*args):
    if os.environ.get("KRONNET_DEBUG"):
        print("kronreader:", *args, file=sys.stderr, flush=True)


def safe(fn, default=None):
    # at-spi falla seguido (una app se cierra, un objeto desaparece): un fallo no debe tumbar el lector
    try:
        return fn()
    except Exception:
        return default


def spoken_char(ch):
    return CHARS.get(ch, ch)


# ---------------------------------------------------------------- saber que es cada cosa

def role_name(acc):
    return safe(lambda: acc.get_role_name(), "") or ""


def has_state(acc, state_name):
    state = getattr(Atspi.StateType, state_name, None)
    states = safe(lambda: acc.get_state_set())
    if state is None or states is None:
        return False
    return bool(safe(lambda: states.contains(state), False))


def label_for(acc):
    # el nombre; si no tiene, la etiqueta asociada o la descripcion
    name = safe(lambda: acc.get_name(), "") or ""
    if name:
        return name
    for rel in safe(lambda: acc.get_relation_set(), []) or []:
        if safe(lambda: rel.get_relation_type()) == Atspi.RelationType.LABELLED_BY:
            target = safe(lambda: rel.get_target(0))
            text = safe(lambda: target.get_name(), "") if target is not None else ""
            if text:
                return text
    return safe(lambda: acc.get_description(), "") or ""


def name_from_children(acc):
    # las filas de una lista casi nunca tienen nombre propio: se usan los de sus hijos
    names = []
    for i in range(min(safe(lambda: acc.get_child_count(), 0) or 0, 3)):
        child = safe(lambda: acc.get_child_at_index(i))
        text = safe(lambda: child.get_name(), "") if child is not None else ""
        if text:
            names.append(text)
    return ", ".join(names)


def text_of(acc):
    return safe(lambda: Atspi.Text.get_text(acc, 0, -1), "") or ""


def string_at(acc, offset, granularity):
    # (donde empieza, texto) de la linea o el caracter en esa posicion
    gran = getattr(Atspi.TextGranularity, granularity, None)
    rng = safe(lambda: Atspi.Text.get_string_at_offset(acc, offset, gran))
    if rng is None:
        return None
    return (rng.start_offset, rng.content or "")


def describe(acc):
    # lo que se dice de un objeto: nombre, tipo, estado y valor. ej: "Aceptar, botón"
    role = role_name(acc)
    name = label_for(acc)
    if not name and role in NAME_FROM_CHILDREN:
        name = name_from_children(acc)
    role_es = ROLES.get(role) or safe(lambda: acc.get_localized_role_name(), "") or role
    parts = [name] if name else []
    parts.append(role_es)
    if role == "password text":
        return ", ".join(parts)  # nunca se lee el contenido de una contraseña
    if role in CHECKABLE:
        parts.append("marcado" if has_state(acc, "CHECKED") or has_state(acc, "PRESSED") else "sin marcar")
    if role in ("text", "entry"):
        content = text_of(acc).strip()
        parts.append(content[:120] if content else "vacío")
    if role in VALUED:
        value = safe(lambda: Atspi.Value.get_current_value(acc))
        if value is not None:
            parts.append("%g" % value)
    if has_state(acc, "EXPANDABLE"):
        parts.append("expandido" if has_state(acc, "EXPANDED") else "contraído")
    if not has_state(acc, "ENABLED"):
        parts.append("desactivado")
    return ", ".join(p for p in parts if p)


# ---------------------------------------------------------------- procesos propios y accesibilidad

_pids = (0.0, set())


def own_pids():
    # los pids de kronnet y su bloqueo: esos ya hablan por su cuenta (kronnet no se lee dos veces)
    global _pids
    now = time.monotonic()
    if now - _pids[0] > 3.0:
        pids = set()
        for path in (PIDFILE, LOCK_PIDFILE):
            try:
                with open(path) as f:
                    pids.add(int(f.read()))
            except (OSError, ValueError):
                pass
        _pids = (now, pids)
    return _pids[1]


def is_own(acc):
    app = safe(lambda: acc.get_application())
    return safe(lambda: app.get_process_id(), 0) in own_pids()


def set_a11y_flags(screen_reader, enabled=None):
    # le avisa al bus de accesibilidad que hay un lector de pantalla: asi chromium, firefox y qt
    # empiezan a mostrar sus controles
    try:
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        props = [("ScreenReaderEnabled", screen_reader)]
        if enabled is not None:
            props.insert(0, ("IsEnabled", enabled))
        for prop, value in props:
            conn.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                           GLib.Variant("(ssv)", ("org.a11y.Status", prop, GLib.Variant("b", value))),
                           None, Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error as err:
        debug("no pude avisar al bus de accesibilidad:", err.message)


# ---------------------------------------------------------------- lo que hay bajo el mouse (opcional)

def active_window():
    # la ventana activa de otra app (no de kronnet)
    desktop = Atspi.get_desktop(0)
    for i in range(safe(lambda: desktop.get_child_count(), 0) or 0):
        app = safe(lambda: desktop.get_child_at_index(i))
        if app is None or safe(lambda: app.get_process_id(), 0) in own_pids():
            continue
        for j in range(safe(lambda: app.get_child_count(), 0) or 0):
            win = safe(lambda: app.get_child_at_index(j))
            if win is not None and has_state(win, "ACTIVE"):
                return win
    return None


class Hover:
    # cada vez que el mouse se queda quieto un momento, dice que hay debajo (en la ventana activa)
    def __init__(self, say):
        self.say = say
        self.timer = None
        self.pointer = None
        self.last_pos = None
        self.still = 0
        self.last_text = ""

    def start(self):
        if self.timer is not None:
            return True
        try:
            gi.require_version("Gdk", "3.0")
            from gi.repository import Gdk
            Gdk.init([])
            self.pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
        except (ImportError, ValueError, AttributeError) as err:
            debug("sin gdk, no se puede leer bajo el mouse:", err)
            return False
        self.timer = GLib.timeout_add(150, self.poll)
        return True

    def stop(self):
        if self.timer is not None:
            GLib.source_remove(self.timer)
            self.timer = None

    def poll(self):
        _screen, x, y = self.pointer.get_position()
        if (x, y) != self.last_pos:
            self.last_pos, self.still = (x, y), 0
            return True
        self.still += 1
        if self.still == 2:  # quieto unos 300 ms
            self.read(x, y)
        return True

    def read(self, x, y):
        win = active_window()
        if win is None:
            return
        hit = safe(lambda: Atspi.Component.get_accessible_at_point(win, x, y, Atspi.CoordType.SCREEN))
        if hit is None:
            return
        text = describe(hit)
        if text and text != self.last_text:
            self.last_text = text
            self.say(text)


# ---------------------------------------------------------------- el lector

class AtspiReader:
    def __init__(self, cfg, say):
        self.cfg = cfg
        self.say = say            # say(texto): kronreader lo dice cortando lo anterior
        self.listeners = []
        self.hover = Hover(say)
        self.last_insert = 0.0
        self.last_line = None

    def start(self):
        if Atspi is None:
            return False
        try:
            Atspi.init()
        except Exception as err:  # noqa: BLE001
            debug("Atspi.init fallo:", err)
            return False
        set_a11y_flags(True, enabled=True)
        for kind in EVENTS:
            listener = Atspi.EventListener.new(self.on_event)
            if listener.register(kind):
                self.listeners.append((listener, kind))
            else:
                debug("no pude registrar", kind)
        self.configure()
        return bool(self.listeners)

    def configure(self):
        # se llama al arrancar y cuando cambian los ajustes
        if self.cfg["reader_hover"]:
            self.hover.start()
        else:
            self.hover.stop()

    def stop(self):
        for listener, kind in self.listeners:
            safe(lambda: listener.deregister(kind))
        self.listeners = []
        self.hover.stop()
        set_a11y_flags(False)

    # --- eventos

    def on_event(self, event, *_):
        try:
            self.handle(event)
        except Exception as err:  # noqa: BLE001  (un evento raro no debe tumbar el lector)
            debug("error en un evento:", err)

    def handle(self, event):
        kind, src = event.type, event.source
        debug("evento", kind, event.detail1, event.detail2)
        if src is None or is_own(src):
            return
        if kind.startswith("object:state-changed:focused"):
            if event.detail1 == 1:  # 1 = gano el foco (0 = lo perdio)
                self.last_line = None
                self.say(describe(src))
        elif kind.startswith("object:text-changed:insert"):
            self.typed(event, src)
        elif kind.startswith("object:text-caret-moved"):
            self.caret(event, src)

    def typed(self, event, src):
        if role_name(src) == "password text":
            return
        self.last_insert = time.monotonic()
        data = event.any_data
        value = safe(lambda: data.unpack(), "") if data is not None else ""
        if isinstance(value, str) and len(value) == 1:
            self.say(spoken_char(value))  # cada letra que escribes

    def caret(self, event, src):
        if time.monotonic() - self.last_insert < 0.25:  # lo acabas de escribir: ya se dijo la letra
            return
        if role_name(src) == "password text":
            return
        offset = event.detail1
        line = string_at(src, offset, "LINE")
        if line is not None and line != self.last_line:
            self.last_line = line
            self.say(line[1].strip() or "línea en blanco")  # cambiaste de linea: se lee la linea
        else:
            char = string_at(src, offset, "CHAR")
            if char is not None and char[1]:
                self.say(spoken_char(char[1]))  # misma linea: se dice la letra
