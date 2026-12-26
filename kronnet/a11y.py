# kronnet/a11y.py - le dice a kronreader que es cada boton, interruptor, lista, etc. de las
# ventanas de kronnet (al pasar el mouse, al moverse con tab, o al cambiar un valor)

import os
import time

from . import speak
from ._gi import Gdk, GLib, Gtk

_last = ("", 0.0)  # lo ultimo que se dijo, para no repetir lo mismo dos veces seguidas


def announce(text, sound="tick"):
    global _last
    now = time.monotonic()
    if text == _last[0] and now - _last[1] < 0.4:
        return
    _last = (text, now)
    if sound:
        speak.sound(sound)
    speak.say(text, True)


def label_text(widget):
    # el texto de un boton (o del primer label que tenga adentro)
    if isinstance(widget, Gtk.Label):
        return widget.get_text()
    if isinstance(widget, Gtk.Button) and widget.get_label():
        return widget.get_label()
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            text = label_text(child)
            if text:
                return text
    return ""


def widget_name(widget):
    return widget.get_accessible().get_name() or label_text(widget) or widget.get_tooltip_text() or ""


def describe(widget):
    # lo que se dice de un widget: su nombre, que es y su valor
    combo = widget.get_ancestor(Gtk.ComboBox)
    if combo is not None:
        widget = combo
    chooser = widget.get_ancestor(Gtk.FileChooserButton)
    if chooser is not None:
        path = chooser.get_filename()
        return "%s, elegir archivo, %s" % (widget_name(chooser), os.path.basename(path) if path else "ninguno")
    name = widget_name(widget)
    if isinstance(widget, Gtk.Switch):
        return "%s, interruptor, %s" % (name, "activado" if widget.get_active() else "desactivado")
    if isinstance(widget, Gtk.Scale):
        return "%s, deslizador, %d" % (name, round(widget.get_value()))
    if isinstance(widget, Gtk.ComboBoxText):
        return "%s, lista desplegable, %s" % (name, widget.get_active_text() or "")
    if isinstance(widget, Gtk.ColorButton):
        return "%s, selector de color" % name
    if isinstance(widget, Gtk.Button):
        return "%s, botón" % name
    return name


def hover_say(widget, text_fn):
    # al pasar el mouse por encima, kronreader dice text_fn()
    widget.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK)
    widget.connect("enter-notify-event", lambda _w, _e: (announce(text_fn()), False)[1])


def walk(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from walk(child)


def watch(root):
    # hover y cambios de valor para todo lo interactivo que haya dentro de root
    for w in walk(root):
        if isinstance(w, (Gtk.Button, Gtk.Switch, Gtk.Scale, Gtk.ComboBox)) and not getattr(w, "_a11y", False):
            w._a11y = True
            hover_say(w, lambda w=w: describe(w))
            if isinstance(w, Gtk.Switch):
                w.connect("notify::active", lambda s, _p: announce(describe(s), None))
            elif isinstance(w, Gtk.Scale):
                w.connect("value-changed", _scale_changed)
            elif isinstance(w, Gtk.ComboBox):
                w.connect("changed", lambda c: announce(describe(c), None))


def _scale_changed(scale):
    # mientras se arrastra, solo dice el valor cuando se queda quieto un momento
    timer = getattr(scale, "_a11y_timer", None)
    if timer is not None:
        GLib.source_remove(timer)

    def say():
        scale._a11y_timer = None
        announce(describe(scale), None)
        return False

    scale._a11y_timer = GLib.timeout_add(250, say)


def watch_focus(window):
    # al moverse con tab, kronreader dice donde cayo el foco
    window.connect("set-focus", lambda _w, widget: announce(describe(widget), "move") if widget is not None else None)
