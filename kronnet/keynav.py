# kronnet/keynav.py - modo teclado: agarra el teclado y se lo pasa al dock o a la rueda
# (una ventana de tipo "dock" o "escritorio" no recibe foco del gestor de ventanas, asi que
# kronnet toma el teclado el mismo). para que nunca se quede con el teclado de mas, lo suelta solo:
# con escape, con un clic del mouse, al cambiar de ventana o abrirse una app (lo hace shell.py),
# con alt+tab y otras teclas con alt o super, o si pasa un rato sin apretar nada

from . import speak
from ._gi import Gdk, GLib
from .log import debug
from .windows import cycle

IDLE_SECONDS = 15  # sin teclas por tanto tiempo, se suelta el teclado (cfg["keyboard_timeout"])
MODIFIER_NAMES = ("Alt_L", "Alt_R", "Super_L", "Super_R", "Meta_L", "Meta_R", "Shift_L", "Shift_R",
                  "Control_L", "Control_R", "ISO_Level3_Shift", "Caps_Lock", "Num_Lock")


class KeyboardMode:
    def __init__(self, cfg=None):
        self.cfg = cfg
        self.target = None   # quien recibe las teclas: necesita on_key(ev) y on_leave()
        self.window = None
        self.handler = None
        self.tries = 0
        self.idle_timer = None
        self.poll_timer = None
        self.modifier_keys = None

    @property
    def active(self):
        return self.target is not None

    def timeout(self):
        return self.cfg["keyboard_timeout"] if self.cfg is not None else IDLE_SECONDS

    def enter(self, target, window):
        if self.target is not None:
            self.leave()
        self.target, self.window = target, window
        self.handler = window.connect("key-press-event", self.on_press)
        self.tries = 0
        debug("modo teclado: entra", type(target).__name__)
        if not self.try_grab():
            GLib.timeout_add(40, self.retry)
        self.touch()
        self.poll_timer = GLib.timeout_add(100, self.poll)

    def try_grab(self):
        gdk_win = self.window.get_window()
        if gdk_win is None or not gdk_win.is_visible():
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        ok = seat.grab(gdk_win, Gdk.SeatCapabilities.KEYBOARD, True, None, None, None) == Gdk.GrabStatus.SUCCESS
        debug("modo teclado: agarre", "ok" if ok else "fallo")
        return ok

    def retry(self):
        if self.target is None:
            return False
        self.tries += 1
        if self.try_grab():
            return False
        if self.tries >= 25:  # un segundo
            speak.sound("error")
            speak.say("No pude tomar el teclado", True)
            self.leave()
            return False
        return True

    # --- salidas automaticas (para que nunca se quede con el teclado)

    def touch(self):
        # se llama con cada tecla: reinicia el reloj de "mucho rato sin hacer nada"
        if self.idle_timer is not None:
            GLib.source_remove(self.idle_timer)
            self.idle_timer = None
        seconds = self.timeout()
        if seconds and self.target is not None:
            self.idle_timer = GLib.timeout_add_seconds(int(seconds), self.on_idle)

    def on_idle(self):
        self.idle_timer = None
        debug("modo teclado: sale por inactividad")
        speak.say("Modo teclado terminado", True)
        self.leave()
        return False

    def pointer_pressed(self):
        # ¿hay algun boton del mouse apretado? (un clic en cualquier lado = ya no estas usando el teclado)
        try:
            pointer = Gdk.Display.get_default().get_default_seat().get_pointer()
            mask = Gdk.get_default_root_window().get_device_position(pointer)[-1]
            buttons = Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK
            return bool(mask & buttons)
        except (AttributeError, TypeError, IndexError):
            return False

    def poll(self):
        if self.target is None:
            self.poll_timer = None
            return False
        if self.pointer_pressed():
            debug("modo teclado: sale por un clic")
            self.poll_timer = None
            self.leave()
            return False
        return True

    # --- teclas

    def is_modifier(self, keyval):
        if self.modifier_keys is None:
            self.modifier_keys = {getattr(Gdk, "KEY_" + n) for n in MODIFIER_NAMES}
        return keyval in self.modifier_keys

    def on_press(self, _w, ev):
        if self.target is None:
            return False
        self.touch()
        k = ev.keyval
        debug("modo teclado: tecla", getattr(Gdk, "keyval_name", str)(k), "estado", int(ev.state))
        if self.is_modifier(k):
            return True  # solo se apreto alt, super, shift...: se espera la tecla que sigue
        # si todavia tienes super apretado (vienes de super+d), flechas y enter valen igual
        others = Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK
        still_super = (ev.state & Gdk.ModifierType.MOD4_MASK and not ev.state & others
                       and k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Right,
                                 Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_Escape))
        if not still_super and ev.state & (Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK):
            debug("modo teclado: atajo con alt o super")
            # alt+tab y demas atajos con alt o super le tocan al gestor de ventanas: se suelta el teclado
            self.leave()
            if k in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
                cycle(-1 if (k == Gdk.KEY_ISO_Left_Tab or ev.state & Gdk.ModifierType.SHIFT_MASK) else 1)
            return True
        result = self.target.on_key(ev)
        if result in ("exit", "exit-keep"):
            debug("modo teclado: la tecla pidio salir")
        if result == "exit":
            self.leave()
            return True
        if result == "exit-keep":  # salio un menu de gtk: el menu ya tiene el teclado, no hay que soltarlo
            self.leave(ungrab=False)
            return True
        return result is not False  # False = que lo maneje gtk normal (por ejemplo, escribir en la busqueda)

    def leave(self, ungrab=True):
        target, window = self.target, self.window
        if target is None:
            return
        self.target = self.window = None
        for attr in ("idle_timer", "poll_timer"):
            timer = getattr(self, attr)
            if timer is not None:
                GLib.source_remove(timer)
                setattr(self, attr, None)
        if self.handler is not None:
            window.disconnect(self.handler)
            self.handler = None
        if ungrab:
            Gdk.Display.get_default().get_default_seat().ungrab()
        debug("modo teclado: sale")
        target.on_leave()
