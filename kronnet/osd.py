# kronnet/osd.py - el cuadrito que aparece al cambiar el volumen o el brillo con el teclado

from ._gi import Gdk, GLib, Gtk

CSS = b"""
.kronnet-osd { background-color: #202020; border: 1px solid #555; }
.kronnet-osd label { color: #f0f0f0; font-size: 15px; }
.kronnet-osd image { color: #f0f0f0; }
.kronnet-osd progressbar trough { min-height: 8px; min-width: 200px; background-color: #555;
                                  border: none; border-radius: 4px; }
.kronnet-osd progressbar progress { min-height: 8px; background-color: #3b7dd8;
                                    border: none; border-radius: 4px; }
"""

WIDTH = 340


class Osd(Gtk.Window):
    def __init__(self, geo):
        super().__init__()
        self.geo = geo
        self.timer = None
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.set_size_request(WIDTH, -1)
        self.get_style_context().add_class("kronnet-osd")

        box = Gtk.Box(spacing=16, border_width=18)
        self.img = Gtk.Image()
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        self.bar = Gtk.ProgressBar()
        self.lbl = Gtk.Label(xalign=0)
        col.pack_start(self.bar, False, False, 0)
        col.pack_start(self.lbl, False, False, 0)
        box.pack_start(self.img, False, False, 0)
        box.pack_start(col, True, True, 0)
        self.add(box)

    def show_value(self, icon, fraction, text):
        self.img.set_from_icon_name(icon, Gtk.IconSize.DIALOG)
        self.bar.set_fraction(max(0.0, min(1.0, fraction)))
        self.lbl.set_text(text)
        if self.timer is not None:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(1400, self.hide_now)
        if not self.get_visible():
            g = self.geo
            self.move(g.x + (g.width - WIDTH) // 2, g.y + int(g.height * 0.78))
            self.show_all()

    def hide_now(self):
        self.timer = None
        self.hide()
        return False
