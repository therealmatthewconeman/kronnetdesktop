# kronnet/paths.py - rutas de archivos (sin importar gtk)

import os

CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
CONFIG_DIR = os.path.join(CONFIG_HOME, "kronnet")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# un pid por pantalla (DISPLAY), asi se puede probar en Xephyr sin chocar con tu sesion
_display = os.environ.get("DISPLAY", "").replace(":", "_").replace("/", "_") or "default"
_runtime = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
PIDFILE = os.path.join(_runtime, "kronnet-%s.pid" % _display)
SOCKET = os.path.join(_runtime, "kronnet-%s.sock" % _display)          # comandos: kronnet --volume-up, etc.
LOCK_PIDFILE = os.path.join(_runtime, "kronnet-lock-%s.pid" % _display)  # existe mientras la pantalla esta bloqueada
READER_SOCKET = os.path.join(_runtime, "kronreader-%s.sock" % _display)    # mensajes para kronreader
READER_PIDFILE = os.path.join(_runtime, "kronreader-%s.pid" % _display)
