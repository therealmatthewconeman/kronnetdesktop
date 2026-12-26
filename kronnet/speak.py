# kronnet/speak.py - habla con kronreader (el lector de pantalla), sin importar gtk
# si kronreader no esta corriendo, todo esto no hace nada (y casi no cuesta)

import os
import shutil
import socket
import subprocess
import time

from .paths import READER_PIDFILE, READER_SOCKET
from .procs import running

_sock = None
_checked = 0.0
_present = False


def _available():
    # mira si existe el socket, pero a lo mucho una vez por segundo
    global _checked, _present
    now = time.monotonic()
    if now - _checked > 1.0:
        _checked = now
        _present = os.path.exists(READER_SOCKET)
    return _present


def _send(msg):
    global _sock
    if not _available():
        return False
    try:
        if _sock is None:
            _sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        _sock.sendto(msg.encode()[:3000], READER_SOCKET)
        return True
    except OSError:
        return False


def say(text, interrupt=True):
    # interrupt=True corta lo que esta diciendo; False lo pone en la fila
    if text:
        _send(("say! " if interrupt else "say ") + text)


def sound(name):
    _send("sound " + name)


def stop():
    _send("stop")


def repeat():
    _send("repeat")


def reload():
    _send("reload")


def quit():
    # kronreader termina cuando acabe de hablar
    _send("quit")


def reader_running():
    return running(READER_PIDFILE, "kronnet", "--reader")


def start_reader():
    exe = os.environ.get("KRONNET_BIN") or shutil.which("kronnet")
    if not exe:
        return False
    try:
        subprocess.Popen([exe, "--reader"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


def adjust(what, way):
    # what: "volume" o "rate"; way: "up" o "down"
    _send("adjust %s %s" % (what, way))
