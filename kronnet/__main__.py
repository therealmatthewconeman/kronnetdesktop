# kronnet/__main__.py - punto de entrada: python3 -m kronnet (o el comando "kronnet")

import os
import shutil
import subprocess
import sys
import time

from . import __version__, speak
from .ipc import send_command
from .paths import CONFIG_DIR, PIDFILE
from .procs import running

USAGE = """uso: kronnet [opcion]

  (sin opciones)             arranca la shell
  --toggle-dock              muestra u oculta el dock (tecla super)
  --toggle-menu              va al menu en modo lista, con la busqueda lista
  --keyboard-dock            abre el dock para manejarlo con el teclado
  --keyboard-wheel           maneja la rueda de favoritos con el teclado
  --launch N                 abre el favorito numero N de la rueda
  --volume-up/--volume-down  sube o baja el volumen y muestra el cuadrito
  --volume-mute              silencia o activa el sonido
  --brightness-up/-down      sube o baja el brillo y muestra el cuadrito
  --lock                     bloquea la pantalla (pide tu contraseña)
  --reader                   arranca kronreader, el lector de pantalla (tambien: comando kronreader)
  --reader-toggle            enciende o apaga kronreader
  --reader-repeat            kronreader repite lo ultimo que dijo
  --reader-stop              kronreader se calla
  --reader-status            kronreader dice la hora, la bateria, el volumen y la red
  --reader-window            kronreader dice cual es la ventana activa
  --reader-volume-up/down    sube o baja el volumen de la voz de kronreader
  --reader-rate-up/down      sube o baja la velocidad de la voz
  --setup-keys               vuelve a generar las teclas de openbox y las recarga
  --restart                  reinicia la shell (para usar una version recien instalada)
  --quit                     cierra la shell
  --write-openbox-config F   genera en F una config de openbox para kronnet
  --version                  muestra la version
"""

# opcion -> comando que entiende la shell
COMMANDS = {
    "--toggle-dock": "toggle-dock",
    "--toggle-menu": "toggle-menu",
    "--keyboard-dock": "keyboard-dock",
    "--keyboard-wheel": "keyboard-wheel",
    "--volume-up": "volume-up",
    "--volume-down": "volume-down",
    "--volume-mute": "volume-mute",
    "--brightness-up": "brightness-up",
    "--brightness-down": "brightness-down",
    "--reader-status": "reader-status",
    "--reader-window": "reader-window",
    "--quit": "quit",
}

MISSING = """kronnet: faltan dependencias ({err}).
necesitas gtk3, libwnck3 y python3-gobject (en fedora: sudo dnf install python3-gobject gtk3 libwnck3)
"""


def send(cmd):
    if send_command(cmd):
        return 0
    print("la shell no esta corriendo", file=sys.stderr)
    return 1


def run_gtk(entry):
    # importa la parte con gtk (o glib) y la corre; si faltan dependencias avisa claro
    try:
        if entry == "shell":
            from .shell import main as run
        elif entry == "reader":
            from .kronreader import main as run
        else:
            from .lock import main as run
    except (ImportError, ValueError) as err:
        print(MISSING.format(err=err), file=sys.stderr)
        return 1
    return run() or 0


def restart():
    exe = os.environ.get("KRONNET_BIN") or shutil.which("kronnet")
    if not exe:
        print("no encuentro el comando kronnet", file=sys.stderr)
        return 1
    if send_command("quit"):
        for _ in range(40):  # espera hasta 4 segundos a que cierre
            if not running(PIDFILE, "kronnet"):
                break
            time.sleep(0.1)
    else:
        print("la shell no estaba corriendo; la inicio")
    subprocess.Popen([exe], start_new_session=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


def setup_keys():
    # regenera las teclas de kronnet en la config de openbox y la recarga
    from .openbox_cfg import update_config
    if os.path.exists(os.path.join(CONFIG_DIR, "openbox-rc.custom.xml")):
        print("usas openbox-rc.custom.xml: las teclas de ese archivo las pones tu (mira el README)")
        return 1
    rc = os.environ.get("KRONNET_RC") or os.path.join(CONFIG_DIR, "openbox-rc.xml")
    update_config(rc)
    try:
        subprocess.run(["openbox", "--reconfigure"], check=False)
    except OSError:
        print("no pude correr openbox --reconfigure; reinicia la sesion", file=sys.stderr)
    print("teclas actualizadas en", rc)
    return 0


def reader_toggle():
    from .config import Config
    cfg = Config()
    on = not cfg["reader_enabled"]
    cfg["reader_enabled"] = on
    if on:
        if speak.reader_running():
            speak.say("KronReader activado")
        elif not speak.start_reader():
            print("no pude arrancar kronreader", file=sys.stderr)
            return 1
    else:
        speak.say("KronReader desactivado")
        speak.quit()
    return 0


def reader_enabled():
    from .config import Config
    return 0 if Config()["reader_enabled"] else 1


def main(argv):
    if not argv:
        return run_gtk("shell")

    opt = argv[0]
    if opt in ("-h", "--help"):
        print(USAGE)
        return 0
    if opt == "--version":
        print("kronnet", __version__)
        return 0
    if opt in COMMANDS:
        return send(COMMANDS[opt])
    if opt == "--launch" and len(argv) > 1 and argv[1].isdigit():
        return send("launch " + argv[1])
    if opt == "--lock":
        send_command("settle")  # si el super acaba de abrir el dock, lo deshace
        return run_gtk("lock")
    if opt == "--reader":
        return run_gtk("reader")
    if opt == "--reader-toggle":
        return reader_toggle()
    if opt == "--reader-enabled":
        return reader_enabled()
    if opt == "--reader-repeat":
        speak.repeat()
        return 0
    if opt == "--reader-stop":
        speak.stop()
        return 0
    if opt.startswith("--reader-volume-") or opt.startswith("--reader-rate-"):
        parts = opt.split("-")  # ['', '', 'reader', 'volume', 'up']
        speak.adjust(parts[3], parts[4])
        return 0
    if opt == "--setup-keys":
        return setup_keys()
    if opt == "--restart":
        return restart()
    if opt == "--write-openbox-config" and len(argv) > 1:
        from .openbox_cfg import write_config
        write_config(argv[1])
        return 0

    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
