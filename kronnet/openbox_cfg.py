# kronnet/openbox_cfg.py - arma la config de openbox para la sesion de kronnet
#
# toma la config normal del sistema y le cambia dos cosas:
#   - todas las ventanas normales se abren maximizadas y sin bordes (como sugar)
#   - un solo escritorio (workspace): sin teclas ni scroll que cambien de escritorio
#   - teclas: super abre el dock, super+espacio el menu en modo lista, ctrl+alt+l bloquea,
#     y las teclas de volumen y brillo

import os
import shlex
import xml.etree.ElementTree as ET

NS = "http://openbox.org/3.4/rc"
SYSTEM_RC = "/etc/xdg/openbox/rc.xml"

# (tecla de openbox, opcion de kronnet)
KEYS = (
    ("Super_L", "--toggle-dock"),
    ("W-space", "--toggle-menu"),
    ("C-A-l", "--lock"),
    ("W-l", "--lock"),
    ("XF86ScreenSaver", "--lock"),
    ("XF86AudioRaiseVolume", "--volume-up"),
    ("XF86AudioLowerVolume", "--volume-down"),
    ("XF86AudioMute", "--volume-mute"),
    ("XF86MonBrightnessUp", "--brightness-up"),
    ("XF86MonBrightnessDown", "--brightness-down"),
    ("W-d", "--keyboard-dock"),       # super+d: el dock con el teclado
    ("W-r", "--keyboard-wheel"),      # super+r: la rueda con el teclado
    ("W-1", "--launch 1"), ("W-2", "--launch 2"), ("W-3", "--launch 3"),
    ("W-4", "--launch 4"), ("W-5", "--launch 5"), ("W-6", "--launch 6"),
    ("W-7", "--launch 7"), ("W-8", "--launch 8"), ("W-9", "--launch 9"),
    ("W-S-r", "--reader-toggle"),     # super+shift+r: enciende o apaga kronreader
    ("W-S-space", "--reader-repeat"),
    ("W-S-s", "--reader-status"),
    ("W-S-w", "--reader-window"),
    ("W-S-x", "--reader-stop"),
    ("W-S-Up", "--reader-volume-up"),        # super+shift+arriba: voz mas fuerte
    ("W-S-Down", "--reader-volume-down"),
    ("W-S-Right", "--reader-rate-up"),       # super+shift+derecha: voz mas rapida
    ("W-S-Left", "--reader-rate-down"),
)

# por si el sistema no trae rc.xml: una config minima que funciona
FALLBACK = """<openbox_config xmlns="http://openbox.org/3.4/rc">
  <focus><focusNew>yes</focusNew><followMouse>no</followMouse></focus>
  <placement><policy>Smart</policy></placement>
  <theme><name>Clearlooks</name><titleLayout>NLIMC</titleLayout></theme>
  <desktops><number>1</number></desktops>
  <keyboard>
    <keybind key="A-F4"><action name="Close"/></keybind>
    <keybind key="A-Tab"><action name="NextWindow"/></keybind>
  </keyboard>
  <mouse>
    <context name="Frame">
      <mousebind button="A-Left" action="Drag"><action name="Move"/></mousebind>
      <mousebind button="A-Right" action="Drag"><action name="Resize"/></mousebind>
    </context>
    <context name="Client">
      <mousebind button="Left" action="Press"><action name="Focus"/><action name="Raise"/></mousebind>
    </context>
    <context name="Titlebar">
      <mousebind button="Left" action="Press"><action name="Focus"/><action name="Raise"/></mousebind>
      <mousebind button="Left" action="Drag"><action name="Move"/></mousebind>
      <mousebind button="Left" action="DoubleClick"><action name="ToggleMaximize"/></mousebind>
    </context>
    <context name="Close">
      <mousebind button="Left" action="Click"><action name="Close"/></mousebind>
    </context>
  </mouse>
  <applications/>
</openbox_config>
"""


def q(tag):
    return "{%s}%s" % (NS, tag)


def load_base():
    path = os.environ.get("KRONNET_OPENBOX_RC", SYSTEM_RC)
    try:
        return ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return ET.fromstring(FALLBACK)


def write_config(dest):
    ET.register_namespace("", NS)
    ET.register_namespace("xi", "http://www.w3.org/2001/XInclude")
    root = load_base()

    # todas las ventanas normales: maximizadas y sin bordes
    apps = root.find(q("applications"))
    if apps is None:
        apps = ET.SubElement(root, q("applications"))
    for child in list(apps):
        apps.remove(child)
    app = ET.SubElement(apps, q("application"), {"class": "*", "type": "normal"})
    ET.SubElement(app, q("decor")).text = "no"
    ET.SubElement(app, q("maximized")).text = "yes"

    # un solo escritorio, y fuera todo lo que cambie de escritorio (scroll sobre el fondo, teclas)
    desktops = root.find(q("desktops"))
    if desktops is None:
        desktops = ET.SubElement(root, q("desktops"))
    number = desktops.find(q("number"))
    if number is None:
        number = ET.SubElement(desktops, q("number"))
    number.text = "1"
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag in (q("keybind"), q("mousebind")) and any(
                    a.get("name") in ("GoToDesktop", "SendToDesktop") for a in child.iter(q("action"))):
                parent.remove(child)

    # teclas de kronnet
    kb = root.find(q("keyboard"))
    if kb is None:
        kb = ET.SubElement(root, q("keyboard"))
    kronnet = shlex.quote(os.environ.get("KRONNET_BIN", "kronnet"))
    for key, opt in KEYS:
        for old in kb.findall(q("keybind")):
            if old.get("key") == key:
                kb.remove(old)
        bind = ET.SubElement(kb, q("keybind"), {"key": key})
        act = ET.SubElement(bind, q("action"), {"name": "Execute"})
        ET.SubElement(act, q("command")).text = "%s %s" % (kronnet, opt)

    if hasattr(ET, "indent"):
        ET.indent(root)
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    ET.ElementTree(root).write(dest, encoding="utf-8", xml_declaration=True)


def update_config(dest):
    # vuelve a generar la config; devuelve True si cambio algo (entonces hay que recargar openbox)
    try:
        with open(dest, "rb") as f:
            old = f.read()
    except OSError:
        old = b""
    write_config(dest)
    with open(dest, "rb") as f:
        return f.read() != old
