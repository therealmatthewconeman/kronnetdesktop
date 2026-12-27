# kronnet/about.py - la ventana "Acerca de kronnet": el programa, tu compu y la licencia.
#
# los datos de la compu se leen solo cuando abres la ventana, para no gastar nada antes.

import os
import platform
import shutil

from . import __version__
from ._gi import Gdk, Gtk
from .util import run

AUTHOR = "Matthew Coneman <brick>"
WEB = "https://github.com/therealmatthewconeman/kronnetdesktop"
# la licencia se copia junto a la carpeta del programa al instalar
LICENSE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "LICENSE")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def find_line(text, start, sep):
    # primera linea que empieza con "start": devuelve lo que sigue despues de "sep"
    for line in text.splitlines():
        if line.startswith(start):
            return line.split(sep, 1)[1].strip().strip('"')
    return ""


def graphics_from_linux():
    # plan B sin lspci: linux anota cada tarjeta grafica en /sys/class/drm
    brands = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA"}
    found = []
    for n in range(4):
        folder = "/sys/class/drm/card%d/device" % n
        vendor = read(folder + "/vendor").strip()
        if vendor:
            driver = os.path.basename(os.path.realpath(folder + "/driver"))
            found.append("%s (%s)" % (brands.get(vendor, vendor), driver))
    return ", ".join(found)


def computer_data():
    # lista de (nombre, valor). si algo no se puede saber, dice "No sé"
    memory = find_line(read("/proc/meminfo"), "MemTotal", ":").split()
    disk = shutil.disk_usage("/")
    graphics = [line.split(": ", 1)[1] for line in run(["lspci"]).splitlines()
                if ("VGA" in line or "3D controller" in line or "Display controller" in line) and ": " in line]
    screen = Gdk.Display.get_default().get_monitor(0).get_geometry()
    data = (
        ("Sistema", find_line(read("/etc/os-release"), "PRETTY_NAME", "=")),
        ("Núcleo linux", platform.release()),
        ("Procesador", find_line(read("/proc/cpuinfo"), "model name", ":")),
        ("Memoria", "%.1f GB" % (int(memory[0]) / 1048576) if memory else ""),
        ("Disco", "%.0f GB libres de %.0f GB" % (disk.free / 1e9, disk.total / 1e9)),
        ("Gráfica", ", ".join(graphics) or graphics_from_linux()),
        ("Pantalla", "%d x %d" % (screen.width, screen.height)),
    )
    return [(name, value or "No sé") for name, value in data]


def label(text, **options):
    w = Gtk.Label(label=text, xalign=0, **options)
    w.set_line_wrap(True)
    w.set_max_width_chars(60)
    return w


def show_license(parent):
    dialog = Gtk.Dialog(title="Licencia GPL 3", transient_for=parent)
    dialog.set_default_size(620, 460)
    view = Gtk.TextView(editable=False, monospace=True, left_margin=10)
    view.get_buffer().set_text(read(LICENSE_FILE) or "Lee la licencia en https://www.gnu.org/licenses/gpl-3.0.html")
    scroll = Gtk.ScrolledWindow(vexpand=True)
    scroll.add(view)
    dialog.get_content_area().add(scroll)
    dialog.add_button("Cerrar", Gtk.ResponseType.CLOSE)
    dialog.connect("response", lambda d, _r: d.destroy())
    dialog.show_all()


def show_about():
    window = Gtk.Window(title="Acerca de kronnet")
    window.set_position(Gtk.WindowPosition.CENTER)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, border_width=20)
    window.add(box)

    # --- el programa
    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='xx-large' weight='bold'>kronnet %s</span>" % __version__)
    box.add(title)
    box.add(label("Un escritorio sencillo, por " + AUTHOR))
    link = Gtk.LinkButton(uri=WEB, label="kronnet en github")
    link.set_halign(Gtk.Align.START)
    box.add(link)

    # --- tu compu
    data = computer_data()
    grid = Gtk.Grid(column_spacing=16, row_spacing=4)
    for i, (name, value) in enumerate(data):
        grid.attach(label(name), 0, i, 1, 1)
        grid.attach(label(value, selectable=True), 1, i, 1, 1)
    box.add(Gtk.Separator())
    box.add(grid)

    # --- la licencia
    box.add(Gtk.Separator())
    box.add(label("Copyright (c) 2026 %s. software libre con licencia GPL versión 3. "
                  "viene sin ninguna garantía." % AUTHOR))

    # --- botones
    buttons = Gtk.Box(spacing=8)

    def copy(_b):
        text = "kronnet %s\n" % __version__ + "\n".join("%s: %s" % row for row in data)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)

    for text, action in (("Copiar datos", copy), ("Leer la licencia", lambda _b: show_license(window)),
                         ("Cerrar", lambda _b: window.destroy())):
        b = Gtk.Button(label=text)
        b.connect("clicked", action)
        buttons.add(b)
    box.add(buttons)
    window.show_all()
