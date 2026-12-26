# kronnet/system.py - estado del sistema: volumen, red, bluetooth, bateria, brillo, teclado

import os
import time

from .util import run


def get_volume():
    out = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    try:
        return int(round(float(out.split()[1]) * 100)), "[MUTED]" in out
    except (IndexError, ValueError):
        return None, False


def get_network():
    for line in run(["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device"]).splitlines():
        parts = line.split(":")
        if len(parts) >= 3 and parts[1] == "connected":
            if parts[0] == "wifi":
                return "network-wireless-symbolic", parts[2]
            if parts[0] == "ethernet":
                return "network-wired-symbolic", parts[2]
    return "network-offline-symbolic", "sin red"


def get_bt():
    out = run(["bluetoothctl", "show"])
    if not out or "No default controller" in out:
        return None
    return "Powered: yes" in out


def get_battery():
    base = "/sys/class/power_supply"
    try:
        names = sorted(n for n in os.listdir(base) if n.startswith("BAT"))
        if not names:
            return None
        d = os.path.join(base, names[0])
        with open(d + "/capacity") as f:
            pct = int(f.read())
        with open(d + "/status") as f:
            charging = f.read().strip() == "Charging"
        return pct, charging
    except (OSError, ValueError):
        return None


def get_brightness():
    out = run(["brightnessctl", "-m"])
    try:
        return int(out.split(",")[3].strip().rstrip("%"))
    except (IndexError, ValueError):
        return None


def get_layout():
    for line in run(["setxkbmap", "-query"]).splitlines():
        if line.startswith("layout:"):
            return line.split(":")[1].strip()
    return ""


def volume_icon(volume, muted):
    if muted or volume == 0:
        return "audio-volume-muted-symbolic"
    if volume < 34:
        return "audio-volume-low-symbolic"
    if volume < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"


def volume_step(delta):
    # sube o baja el volumen delta% (sin pasar de 100%)
    run(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@",
         "%d%%%s" % (abs(delta), "+" if delta > 0 else "-")])


def toggle_mute():
    run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])


def brightness_step(delta):
    # sube o baja el brillo delta% (sin llegar a apagar la pantalla)
    run(["brightnessctl", "--min-value=1", "set",
         "%d%%%s" % (abs(delta), "+" if delta > 0 else "-")])


def volume_message(before, after, delta, muted):
    # lo que kronreader dice al cambiar el volumen (delta 0 = se pulso silencio)
    if after is None:
        return "No puedo leer el volumen"
    if muted:
        return "Volumen silenciado"
    if delta == 0:
        return "Sonido activado, %d de 100" % after
    if before is not None and after == before:
        return "Volumen al %s, %d de 100" % ("máximo" if delta > 0 else "mínimo", after)
    return "Volumen %s por %d%%, %d de 100" % ("aumentado" if delta > 0 else "reducido", abs(delta), after)


def brightness_message(before, after, delta):
    if after is None:
        return "No puedo cambiar el brillo"
    if before is not None and after == before:
        return "Brillo al %s, %d de 100" % ("máximo" if delta > 0 else "mínimo", after)
    return "Brillo %s por %d%%, %d de 100" % ("aumentado" if delta > 0 else "reducido", abs(delta), after)


def status_text():
    # el resumen que kronreader dice con "kronnet --reader-status"
    parts = [time.strftime("Son las %H:%M")]
    bat = get_battery()
    if bat is not None:
        parts.append("Batería, %d por ciento%s" % (bat[0], ", cargando" if bat[1] else ""))
    v, muted = get_volume()
    if v is not None:
        parts.append("Volumen silenciado" if muted else "Volumen, %d de 100" % v)
    name = get_network()[1]
    parts.append("Sin conexión de red" if name == "sin red" else "Red, " + name)
    bt = get_bt()
    if bt is not None:
        parts.append("Bluetooth " + ("encendido" if bt else "apagado"))
    return ". ".join(parts)
