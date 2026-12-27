# gtk de mentira para importar y probar la logica sin pantalla
import sys, types
class Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"): raise AttributeError(name)
        return Meta(name, (Base,), {})
    def __or__(cls, other): return cls
    def __ror__(cls, other): return cls
class Base(metaclass=Meta):
    def __init__(self, *a, **k): pass
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return lambda *a, **k: Base()
class NS(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"): raise AttributeError(name)
        return Meta(name, (Base,), {})
def install():
    gi = types.ModuleType("gi"); gi.require_version = lambda *a: None
    repo = types.ModuleType("gi.repository")
    for n in ("Gdk", "GdkPixbuf", "Gio", "GLib", "Gtk", "Pango", "Wnck", "Atspi"): setattr(repo, n, NS(n))
    gi.repository = repo; sys.modules.setdefault("cairo", NS("cairo")); sys.modules["gi"] = gi; sys.modules["gi.repository"] = repo
    import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODS = ("paths", "procs", "log", "ipc", "speak", "earcons", "kronreader", "atspi_reader", "pam_auth", "config", "util", "system",
        "windows", "anim", "a11y", "keynav", "notifyd", "sni", "osd", "popups", "traywidget", "wheel", "applist", "ring",
        "dock", "theme", "netinfo", "filesearch", "autorun", "quick", "about", "panel", "lock", "shell", "openbox_cfg", "__main__")
if __name__ == "__main__":
    import importlib
    install()
    for m in MODS: importlib.import_module("kronnet." + m)
    print("importan bien los %d modulos" % len(MODS))
