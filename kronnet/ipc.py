# kronnet/ipc.py - los comandos de "kronnet --algo" le llegan a la shell por un socket unix
# (el cliente no importa gtk: asi las teclas de volumen responden rapido)

import os
import socket

from .paths import SOCKET


def send_command(cmd):
    # manda un comando a la shell; devuelve False si no hay nadie escuchando
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.sendto(cmd.encode(), SOCKET)
        return True
    except OSError:
        return False
    finally:
        s.close()


class CommandServer:
    def __init__(self, handler):
        self.handler = handler
        self.sock = None

    def start(self):
        from gi.repository import GLib
        self.remove()
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(SOCKET)
        os.chmod(SOCKET, 0o600)
        self.sock.setblocking(False)
        GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_ready)

    def on_ready(self, _fd, _cond):
        try:
            while True:
                data = self.sock.recv(4096)
                self.handler(data.decode(errors="replace").strip())
        except BlockingIOError:
            pass
        return True

    def remove(self):
        try:
            os.remove(SOCKET)
        except OSError:
            pass
