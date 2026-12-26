import os
import sys, types, importlib
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stubs
stubs.install()
ok = True
def check(label, got, want):
    global ok
    good = got == want
    ok &= good
    if not good: print("FALLA", label, "\n   obtuvo: %r\n   esperaba: %r" % (got, want))
    return good
KEYS = {"Tab": 0xff09, "ISO_Left_Tab": 0xfe20, "Escape": 0xff1b, "d": ord("d"), "a": ord("a"), "Return": 0xff0d}
for i, n in enumerate(("Alt_L", "Alt_R", "Super_L", "Super_R", "Meta_L", "Meta_R", "Shift_L", "Shift_R", "Control_L", "Control_R", "ISO_Level3_Shift", "Caps_Lock", "Num_Lock")):
    KEYS[n] = 0xffe1 + i
speak = importlib.import_module("kronnet.speak"); log = []
speak.say = lambda t, interrupt=True: log.append(("say", t)); speak.sound = lambda n: log.append(("sound", n))

# ---------------- modo teclado: no debe quedarse con el teclado de mas
class Timers:
    def __init__(self): self.items = {}; self.n = 0
    def add(self, kind, ms, cb): self.n += 1; self.items[self.n] = (kind, ms, cb); return self.n
    def timeout_add(self, ms, cb): return self.add("ms", ms, cb)
    def timeout_add_seconds(self, s, cb): return self.add("s", s, cb)
    def source_remove(self, i): self.items.pop(i, None)
    def kinds(self): return sorted(k for k, _, _ in self.items.values())
    def fire(self, kind):
        for i, (k, ms, cb) in list(self.items.items()):
            if k == kind: 
                if not cb(): self.items.pop(i, None)
                return
timers = Timers(); events = []; mask = [0]
class Seat:
    def grab(self, *a): events.append("grab"); return "OK"
    def ungrab(self): events.append("ungrab")
    def get_pointer(self): return "ptr"
class Root:
    def get_device_position(self, p): return (None, 0, 0, mask[0])
fake_gdk = types.SimpleNamespace(
    Display=types.SimpleNamespace(get_default=lambda: types.SimpleNamespace(get_default_seat=lambda: Seat())),
    SeatCapabilities=types.SimpleNamespace(KEYBOARD=2), GrabStatus=types.SimpleNamespace(SUCCESS="OK"),
    ModifierType=types.SimpleNamespace(SHIFT_MASK=1, CONTROL_MASK=4, MOD1_MASK=8, MOD4_MASK=0x40, BUTTON1_MASK=0x100, BUTTON2_MASK=0x200, BUTTON3_MASK=0x400),
    get_default_root_window=lambda: Root(), **{"KEY_" + k: v for k, v in KEYS.items()})
for _i, _n in enumerate(("Up", "Down", "Left", "Right", "Return", "KP_Enter", "Escape")):
    if not hasattr(fake_gdk, "KEY_" + _n):
        setattr(fake_gdk, "KEY_" + _n, 0xff00 + _i)
keynav = importlib.import_module("kronnet.keynav")
keynav.Gdk, keynav.GLib = fake_gdk, timers
cycled = []; keynav.cycle = lambda step: cycled.append(step)
class Win:
    def __init__(self): self.h = {}
    def connect(self, sig, cb): self.h[sig] = cb; return 1
    def disconnect(self, i): self.h.pop("key-press-event", None)
    def get_window(self): return types.SimpleNamespace(is_visible=lambda: True)
class Target:
    def __init__(self, result=None): self.result, self.left, self.keys = result, 0, 0
    def on_key(self, ev): self.keys += 1; return self.result
    def on_leave(self): self.left += 1
class Ev:
    def __init__(self, key, state=0): self.keyval, self.state = KEYS[key], state

def fresh(timeout=15):
    timers.items.clear(); events.clear(); cycled.clear(); log.clear(); mask[0] = 0
    km = keynav.KeyboardMode({"keyboard_timeout": timeout}); win = Win(); t = Target()
    km.enter(t, win)
    return km, win, t

km, win, t = fresh()
check("entra: agarra y arma los 2 relojes", (events, timers.kinds(), km.active), (["grab"], ["ms", "s"], True))
check("solo alt: se espera la siguiente tecla", (win.h["key-press-event"](win, Ev("Alt_L", 8)), t.keys, km.active), (True, 0, True))
r = win.h["key-press-event"](win, Ev("Tab", 8))
check("alt+tab: suelta el teclado y cambia de ventana", (r, events, cycled, t.left, km.active, timers.kinds()), (True, ["grab", "ungrab"], [1], 1, False, []))
km, win, t = fresh(); win.h["key-press-event"](win, Ev("Tab", 8 | 1)); check("alt+shift+tab va para atras", cycled, [-1])
km, win, t = fresh(); win.h["key-press-event"](win, Ev("ISO_Left_Tab", 8)); check("alt+iso_left_tab va para atras", cycled, [-1])
km, win, t = fresh(); r = win.h["key-press-event"](win, Ev("d", 0x40))
check("super+d suelta el teclado sin cambiar de ventana", (r, cycled, km.active, t.left), (True, [], False, 1))
km, win, t = fresh(); win.h["key-press-event"](win, Ev("a"))
check("una tecla normal va al modo", (t.keys, km.active), (1, True))
km, win, t = fresh(); mask[0] = 0x100; timers.fire("ms")
check("un clic del mouse lo suelta", (km.active, events, t.left, timers.kinds()), (False, ["grab", "ungrab"], 1, []))
km, win, t = fresh(); timers.fire("ms"); check("sin clic se queda", km.active, True)
km, win, t = fresh(); timers.fire("s")
check("pasa el tiempo sin teclas: se suelta y avisa", (km.active, ("say", "Modo teclado terminado") in log, events[-1]), (False, True, "ungrab"))
km, win, t = fresh(); win.h["key-press-event"](win, Ev("a")); n = len(timers.items)
check("cada tecla reinicia el reloj de inactividad", (timers.kinds().count("s"), len(timers.items)), (1, n))
km, win, t = fresh(timeout=0); check("timeout 0 = nunca se suelta por inactividad", timers.kinds(), ["ms"])
km, win, t = fresh(); t.result = "exit-keep"; win.h["key-press-event"](win, Ev("a"))
check("exit-keep suelta sin desagarrar", (events, km.active), (["grab"], False))
km, win, t = fresh(); km.leave(); km.leave(); check("salir dos veces no rompe", (t.left, events.count("ungrab")), (1, 1))

# ---------------- la shell suelta el teclado al abrirse/activarse otra ventana
shell = importlib.import_module("kronnet.shell")
shell.Wnck = types.SimpleNamespace(WindowType=types.SimpleNamespace(NORMAL="NORMAL", DOCK="DOCK", DESKTOP="DESKTOP"))
S = shell.Shell.__new__(shell.Shell)
left = []
S.keymode = types.SimpleNamespace(active=True, leave=lambda: left.append(1)); S.active_timer = None
shell.GLib = types.SimpleNamespace(timeout_add=lambda *a: 1, source_remove=lambda i: None)
W = lambda t: types.SimpleNamespace(get_window_type=lambda: t)
S.on_window_opened(None, W("DOCK")); check("ventana tipo dock no lo suelta", left, [])
S.on_window_opened(None, W("NORMAL")); check("se abre una app: lo suelta", left, [1])
shell.wscreen = types.SimpleNamespace(get_active_window=lambda: W("NORMAL"))
S.on_active_changed(None, None); check("cambia la ventana activa: lo suelta", left, [1, 1])
shell.wscreen = types.SimpleNamespace(get_active_window=lambda: W("DESKTOP"))
S.on_active_changed(None, None); check("el escritorio activo no lo suelta", left, [1, 1])
S.keymode.active = False; S.on_window_opened(None, W("NORMAL")); check("sin modo teclado no hace nada", left, [1, 1])

# ---------------- at-spi (con objetos de mentira)
ar = importlib.import_module("kronnet.atspi_reader")
class States:
    def __init__(self, s): self.s = set(s)
    def contains(self, x): return x in self.s
class App:
    def __init__(self, pid): self.pid = pid
    def get_process_id(self): return self.pid
class Acc:
    def __init__(self, role, name="", states=("ENABLED",), text="", value=None, children=(), pid=1000):
        self.role, self.name, self.states, self.text, self.value, self.children, self.pid = role, name, states, text, value, children, pid
    def get_role_name(self): return self.role
    def get_name(self): return self.name
    def get_description(self): return ""
    def get_state_set(self): return States(self.states)
    def get_relation_set(self): return []
    def get_localized_role_name(self): return self.role
    def get_child_count(self): return len(self.children)
    def get_child_at_index(self, i): return self.children[i]
    def get_application(self): return App(self.pid)
class Rng:
    def __init__(self, start, content): self.start_offset, self.content = start, content
LINES = ["hola mundo", "segunda linea"]
def string_at(acc, off, gran):
    if gran == "CHAR": return Rng(off, acc.text[off:off + 1])
    pos = 0
    for line in LINES:
        if off <= pos + len(line): return Rng(pos, line)
        pos += len(line) + 1
ar.Atspi = types.SimpleNamespace(
    StateType=types.SimpleNamespace(**{n: n for n in ("CHECKED", "PRESSED", "ENABLED", "EXPANDABLE", "EXPANDED", "ACTIVE")}),
    RelationType=types.SimpleNamespace(LABELLED_BY="LB"), TextGranularity=types.SimpleNamespace(LINE="LINE", CHAR="CHAR"),
    Text=types.SimpleNamespace(get_text=lambda a, s, e: a.text, get_string_at_offset=string_at),
    Value=types.SimpleNamespace(get_current_value=lambda a: a.value))
d = ar.describe
check("boton", d(Acc("push button", "Aceptar")), "Aceptar, botón")
check("casilla marcada", d(Acc("check box", "Recordar", ("ENABLED", "CHECKED"))), "Recordar, casilla, marcado")
check("casilla sin marcar", d(Acc("check box", "Recordar")), "Recordar, casilla, sin marcar")
check("campo con texto", d(Acc("entry", "Buscar", text="hola")), "Buscar, campo de texto, hola")
check("campo vacio", d(Acc("text", "Nombre")), "Nombre, campo de texto, vacío")
check("contraseña: nunca el contenido", d(Acc("password text", "Clave", text="secreto")), "Clave, campo de contraseña")
check("deslizador", d(Acc("slider", "Volumen", value=50.0)), "Volumen, deslizador, 50")
check("desactivado", d(Acc("push button", "Guardar", ())), "Guardar, botón, desactivado")
check("fila sin nombre usa sus hijos", d(Acc("list item", "", children=[Acc("label", "Archivo"), Acc("label", "2 KB")])), "Archivo, 2 KB, elemento de lista")
check("expandible", d(Acc("tree item", "Carpeta", ("ENABLED", "EXPANDABLE", "EXPANDED"))), "Carpeta, elemento de árbol, expandido")
said = []; ar.own_pids = lambda: {4242}
R = ar.AtspiReader({"reader_hover": False}, said.append)
Ev2 = lambda kind, src, d1=0, d2=0, data=None: types.SimpleNamespace(type=kind, source=src, detail1=d1, detail2=d2, any_data=data)
R.on_event(Ev2("object:state-changed:focused", Acc("push button", "Abrir"), 1)); check("foco ganado", said, ["Abrir, botón"])
said.clear(); R.on_event(Ev2("object:state-changed:focused", Acc("push button", "Abrir"), 0)); check("foco perdido no dice nada", said, [])
R.on_event(Ev2("object:state-changed:focused", Acc("push button", "Propio", pid=4242), 1)); check("kronnet no se lee dos veces", said, [])
R.on_event(Ev2("object:state-changed:focused", None, 1)); check("evento sin objeto no rompe", said, [])
R.on_event(Ev2("object:text-changed:insert", Acc("entry", text="a"), 0, 1, types.SimpleNamespace(unpack=lambda: "a"))); check("letra escrita", said, ["a"])
said.clear(); R.on_event(Ev2("object:text-changed:insert", Acc("entry", text=" "), 0, 1, types.SimpleNamespace(unpack=lambda: " "))); check("espacio escrito", said, ["espacio"])
said.clear(); R.on_event(Ev2("object:text-changed:insert", Acc("password text", text="x"), 0, 1, types.SimpleNamespace(unpack=lambda: "x"))); check("contraseña: no se dice lo escrito", said, [])
said.clear(); R.on_event(Ev2("object:text-changed:insert", Acc("entry"), 0, 5, types.SimpleNamespace(unpack=lambda: "pegado"))); check("texto pegado no se deletrea", said, [])
R.last_insert = 0; R.last_line = None; ed = Acc("entry", text="hola mundo\nsegunda linea")
R.on_event(Ev2("object:text-caret-moved", ed, 3)); check("cursor: linea nueva se lee", said, ["hola mundo"])
said.clear(); R.on_event(Ev2("object:text-caret-moved", ed, 4)); check("cursor: misma linea dice la letra (aqui un espacio)", said, ["espacio"])
said.clear(); R.on_event(Ev2("object:text-caret-moved", ed, 15)); check("cursor: baja de linea y la lee", said, ["segunda linea"])
import time as _t; R.last_insert = _t.monotonic(); said.clear(); R.on_event(Ev2("object:text-caret-moved", ed, 2)); check("cursor justo despues de escribir se ignora", said, [])
R.on_event(types.SimpleNamespace(type="object:state-changed:focused", source=object(), detail1=1, detail2=0, any_data=None)); check("objeto raro no tumba el lector", True, True)

# ---------------- openbox: regenerar teclas
ob = importlib.import_module("kronnet.openbox_cfg"); import os, tempfile
tmp = os.path.join(tempfile.mkdtemp(), "rc.xml")
check("update_config: primera vez cambia", ob.update_config(tmp), True)
check("update_config: segunda vez igual", ob.update_config(tmp), False)
text = open(tmp).read()
check("teclas nuevas en la config", [k in text for k in ("keyboard-dock", "reader-volume-up", "reader-rate-down", "--launch 3")], [True] * 4)
print("TODO BIEN" if ok else "HAY FALLAS")
