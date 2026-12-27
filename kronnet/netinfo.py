# kronnet/netinfo.py - lo que hay dentro de las cajitas: sonido, wifi y bluetooth.
#
# aqui no hay nada de ventanas: solo se pregunta y se ordena con programas que ya
# tiene linux (wpctl, pactl, nmcli, bluetoothctl). la ventanita esta en quick.py.
#
# cada funcion *_rows() devuelve una lista de filas. una fila es (texto, accion, marcada):
#   texto    lo que se lee en el boton
#   accion   funcion que se llama al tocarlo (None = solo es informacion)
#   marcada  True si es lo que esta en uso ahora

import os
import shutil
import subprocess

from .system import get_bt, get_volume, toggle_mute, volume_step


def command(cmd, timeout=30):
    # corre un programa y devuelve (salio_bien, lo_que_escribio).
    # LC_ALL=C hace que conteste en ingles, asi se puede entender en cualquier idioma del sistema
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, LC_ALL="C.UTF-8"))
        return r.returncode == 0, r.stdout
    except (OSError, subprocess.SubprocessError):
        return False, ""


def settings_row(program):
    # fila para abrir el programa completo de ajustes, solo si esta instalado
    if not shutil.which(program):
        return []

    def open_it():
        subprocess.Popen([program])
        return "close"  # la cajita se cierra al abrir otra ventana

    return [("Más ajustes…", open_it, False)]


# --- sonido

def parse_sinks(text):
    # de "pactl list sinks" saca (nombre interno, nombre bonito) de cada salida de sonido
    sinks, name = [], None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Name: "):
            name = line[6:]
        elif line.startswith("Description: ") and name:
            sinks.append((name, line[13:]))
            name = None
    return sinks


def sound_rows():
    volume, muted = get_volume()
    if volume is None:
        return [("No puedo leer el volumen", None, False)]
    rows = [("Volumen: %d%%%s" % (volume, " (en silencio)" if muted else ""), None, False),
            ("Subir volumen", lambda: volume_step(5), False),
            ("Bajar volumen", lambda: volume_step(-5), False),
            ("Quitar silencio" if muted else "Silenciar", toggle_mute, muted)]
    # por donde sale el sonido (parlantes, audifonos...)
    default = command(["pactl", "get-default-sink"], 3)[1].strip()
    for name, pretty in parse_sinks(command(["pactl", "list", "sinks"], 3)[1]):
        rows.append((pretty, lambda n=name: command(["pactl", "set-default-sink", n]) and None,
                     name == default))
    return rows + settings_row("pavucontrol")


# --- wifi

def split_nmcli(line):
    # nmcli separa con ":" y si un nombre trae ":" lo escribe como "\:"
    parts, current, escaped = [], "", False
    for ch in line:
        if escaped:
            current, escaped = current + ch, False
        elif ch == "\\":
            escaped = True
        elif ch == ":":
            parts.append(current)
            current = ""
        else:
            current += ch
    return parts + [current]


def parse_wifi(text, limit=8):
    # devuelve [(nombre, señal, tiene_clave, en_uso)], la mas importante primero
    best = {}
    for line in text.splitlines():
        parts = split_nmcli(line)
        if len(parts) < 4 or not parts[3]:  # sin nombre = red oculta
            continue
        used = parts[0] == "*"
        signal = int(parts[1]) if parts[1].isdigit() else 0
        net = (parts[3], signal, parts[2] not in ("", "--"), used)
        old = best.get(parts[3])
        # la misma red puede salir varias veces (varios routers): se deja la mejor
        if old is None or (used, signal) > (old[3], old[1]):
            best[parts[3]] = net
    return sorted(best.values(), key=lambda n: (not n[3], -n[1]))[:limit]


def connect_wifi(name, locked, password=None):
    cmd = ["nmcli", "device", "wifi", "connect", name]
    if password:
        # la clave viaja como argumento del programa: otro usuario de esta misma compu podria
        # verla por un instante. para una compu personal se acepta
        cmd += ["password", password]
    if command(cmd, 40)[0]:
        return None
    # fallo: si la red tiene clave, se le pide (o se le vuelve a pedir) al usuario
    return ("password", name) if locked else ("error", "No pude conectar")


def wifi_rows(rescan=False):
    if not shutil.which("nmcli"):
        return [("Falta nmcli (NetworkManager)", None, False)]
    on = command(["nmcli", "radio", "wifi"], 5)[1].strip() == "enabled"
    rows = [("Apagar Wi-Fi" if on else "Encender Wi-Fi",
             lambda: command(["nmcli", "radio", "wifi", "off" if on else "on"]) and None, False)]
    if on:
        out = command(["nmcli", "-t", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "device", "wifi",
                       "list", "--rescan", "yes" if rescan else "auto"])[1]
        for name, signal, locked, used in parse_wifi(out):
            text = "%s  %d%%%s" % (name, signal, "  con clave" if locked else "")
            # tocar la red que ya estas usando no hace nada
            action = None if used else (lambda n=name, k=locked: connect_wifi(n, k))
            rows.append((text, action, used))
        rows.append(("Buscar otra vez", lambda: "rescan", False))
    return rows + settings_row("nm-connection-editor")


# --- bluetooth

def parse_devices(text):
    # lineas como "Device AA:BB:CC:DD:EE:FF Nombre del aparato"
    found = []
    for line in text.splitlines():
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[0] == "Device":
            found.append((parts[1], parts[2]))
    return found


def bt_rows():
    on = get_bt()
    if on is None:
        return [("No encontré bluetooth", None, False)]

    def power():
        ok = command(["bluetoothctl", "power", "off" if on else "on"], 10)[0]
        return None if ok else ("error", "No pude cambiar el bluetooth")

    rows = [("Apagar bluetooth" if on else "Encender bluetooth", power, False)]
    if on:
        # solo aparatos ya emparejados. para emparejar uno nuevo esta "más ajustes"
        for mac, name in parse_devices(command(["bluetoothctl", "devices", "Paired"], 5)[1]):
            used = "Connected: yes" in command(["bluetoothctl", "info", mac], 5)[1]

            def toggle(m=mac, u=used):
                ok = command(["bluetoothctl", "disconnect" if u else "connect", m], 20)[0]
                return None if ok else ("error", "No pude con ese aparato")

            rows.append((("Desconectar " if used else "Conectar ") + name, toggle, used))
    return rows + settings_row("blueman-manager")
