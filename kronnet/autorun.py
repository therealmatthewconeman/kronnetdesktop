# kronnet/autorun.py - abrir al prender las apps que elegiste en el panel.
#
# solo se abren una vez por sesion: si haces "kronnet --restart" no se abren de nuevo.
# kronnet-session pone KRONNET_SESSION_ID (un numero distinto en cada inicio de sesion)
# y aqui se anota en un archivo cual fue la ultima sesion en la que ya se abrieron.

import os

from .paths import PIDFILE

MARK_FILE = PIDFILE + ".autorun"


def should_run(session_id, mark_file=MARK_FILE):
    # True la primera vez en cada sesion. sin session_id (kronnet a mano) nunca
    if not session_id:
        return False
    try:
        with open(mark_file) as f:
            if f.read() == session_id:
                return False
    except OSError:
        pass
    try:
        with open(mark_file, "w") as f:
            f.write(session_id)
    except OSError:
        return False  # si no se puede anotar, mejor no abrir cosas repetidas
    return True


def run_autorun(cfg, find_app, launch):
    if should_run(os.environ.get("KRONNET_SESSION_ID")):
        for app_id in cfg["autorun"]:
            app = find_app(app_id)
            if app is not None:  # puede que ya la hayas desinstalado
                launch(app)
    return False  # para GLib: no repetir
