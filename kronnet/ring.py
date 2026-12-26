# kronnet/ring.py - el escritorio: rueda y lista en una sola ventana

from . import a11y, speak
from ._gi import Gdk, GLib, Gtk
from .applist import AppList
from .wheel import Wheel

CSS = b"""
button.kronnet-pill { background-image: none; background-color: rgba(255,255,255,0.82);
                      color: #2b2b2b; border: 1px solid rgba(0,0,0,0.16); border-radius: 999px;
                      padding: 7px 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.20); }
button.kronnet-pill:hover { background-color: #ffffff; }
button.kronnet-pill:active { background-color: #e4e4e4; }
"""


class Ring(Gtk.Window):
    def __init__(self, cfg, geo, open_panel):
        super().__init__(title="kronnet")
        self.cfg = cfg
        self.keymode = None  # lo pone la shell (modo teclado)
        self.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
        self.set_decorated(False)
        self.set_default_size(geo.width, geo.height)
        self.move(geo.x, geo.y)
        self.connect("destroy", Gtk.main_quit)

        self.wheel = Wheel(cfg, self.favs_changed, open_panel)
        self.wheel.kb_leave = self.kb_exit
        self.list = AppList(cfg, self.favs_changed)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.wheel, "wheel")
        self.stack.add_named(self.list, "list")

        # el boton de arriba a la derecha: cambia entre la rueda y la lista
        self.mode_btn = Gtk.Button()
        self.mode_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mode_btn.get_style_context().add_class("kronnet-pill")
        self.mode_btn.set_halign(Gtk.Align.END)
        self.mode_btn.set_valign(Gtk.Align.START)
        self.mode_btn.set_margin_top(20)
        self.mode_btn.set_margin_end(24)
        box = Gtk.Box(spacing=8)
        self.mode_img = Gtk.Image()
        self.mode_lbl = Gtk.Label()
        box.pack_start(self.mode_img, False, False, 0)
        box.pack_start(self.mode_lbl, False, False, 0)
        self.mode_btn.add(box)
        self.mode_btn.connect("clicked", self.on_mode_btn)
        a11y.hover_say(self.mode_btn, lambda: "%s, botón" % (self.mode_btn.get_tooltip_text() or ""))

        overlay = Gtk.Overlay()
        overlay.add(self.stack)
        overlay.add_overlay(self.mode_btn)
        self.add(overlay)

    def favs_changed(self):
        self.wheel.reload()
        self.list.sync_stars()

    def update_mode_btn(self, mode):
        # el boton ofrece pasar al otro modo
        if mode == "list":
            self.mode_img.set_from_icon_name("view-app-grid-symbolic", Gtk.IconSize.BUTTON)
            self.mode_lbl.set_text("rueda")
            self.mode_btn.set_tooltip_text("volver a la rueda de favoritos")
        else:
            self.mode_img.set_from_icon_name("view-list-symbolic", Gtk.IconSize.BUTTON)
            self.mode_lbl.set_text("lista")
            self.mode_btn.set_tooltip_text("ver todas las apps")

    def set_mode(self, mode, focus=False, announce=False):
        if mode not in ("wheel", "list"):
            mode = "wheel"
        self.stack.set_transition_duration(220 if self.cfg["animations"] else 0)
        self.stack.set_visible_child_name(mode)
        self.update_mode_btn(mode)
        self.cfg["ring_mode"] = mode
        if mode == "wheel":
            self.wheel.play_intro()
        if mode == "list" and focus:
            self.present()
            self.list.focus_search()
        if announce:
            speak.sound("ok")
            if mode == "list":
                speak.say("Lista de aplicaciones. Escribe para buscar, flechas para elegir, Enter para abrir.", True)
            else:
                speak.say("Rueda de aplicaciones", True)

    def on_mode_btn(self, _b):
        self.set_mode("wheel" if self.cfg["ring_mode"] == "list" else "list", focus=True, announce=True)

    # --- modo teclado (lo maneja shell.keymode; esto recibe las teclas)

    def kb_exit(self):
        if self.keymode is not None and self.keymode.active:
            self.keymode.leave()
        return False

    def on_key(self, ev):
        k = ev.keyval
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        if self.cfg["ring_mode"] == "list":
            if k == Gdk.KEY_Tab:  # tab vuelve a la rueda
                self.set_mode("wheel")
                self.wheel.kb_start()
                return True
            if k == Gdk.KEY_Escape:
                if self.list.entry.get_text():
                    self.list.entry.set_text("")
                    speak.say("Búsqueda borrada", True)
                    return True
                return "exit"
            if ctrl and k in (Gdk.KEY_d, Gdk.KEY_D):  # ctrl+d: añade o quita la app elegida de la rueda
                self.list.toggle_selected_favorite()
                return True
            if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                GLib.idle_add(self.kb_exit)  # gtk abre la app; despues se suelta el teclado
            return False  # el resto (escribir, flechas) lo maneja la busqueda

        # rueda: tab o "/" pasan a la lista; escribir una letra empieza una busqueda
        if k in (Gdk.KEY_Tab, Gdk.KEY_slash):
            self.set_mode("list", focus=True, announce=True)
            return True
        code = Gdk.keyval_to_unicode(k)
        if code and chr(code).isalnum() and not ctrl:
            self.set_mode("list", focus=True, announce=True)
            self.list.entry.set_text(chr(code))
            self.list.entry.set_position(-1)
            return True
        return self.wheel.kb_key(ev)

    def on_leave(self):
        self.wheel.kb_stop()
        speak.sound("close")
