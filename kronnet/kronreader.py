# kronnet/kronreader.py - kronreader: el lector de pantalla de kronnet (voz y sonidos)
#
# corre en su propio proceso ("kronnet --reader" o el comando "kronreader") y recibe
# mensajes de kronnet por un socket: say <texto>, say! <texto> (corta lo anterior),
# sound <nombre>, stop, repeat, reload, quit. la voz es espeak-ng.

import atexit
import html
import os
import re
import shutil
import signal
import socket
import subprocess
import sys

from gi.repository import GLib

from .config import Config
from .earcons import Earcons
from .paths import READER_PIDFILE, READER_SOCKET
from .procs import running

MAX_QUEUE = 5    # si se acumulan mas, se olvidan los mas viejos
MAX_CHARS = 400  # los textos largos se cortan
TAG = re.compile(r"<[^>]+>")


def clean(text):
    # deja el texto listo para hablarlo: sin etiquetas, sin saltos de linea, no muy largo
    text = html.unescape(TAG.sub(" ", text))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit(" ", 1)[0] + "…"
    return text


class Speaker:
    def __init__(self, cfg):
        self.cfg = cfg
        self.exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if self.exe is None:
            print("kronreader: no encuentro espeak-ng; instala el paquete espeak-ng", file=sys.stderr)
        self.proc = None
        self.urgent = None  # lo ultimo que pidio interrumpir (navegacion): pasa antes que la fila
        self.queue = []
        self.last = ""
        self.on_idle = None  # se llama cuando ya no queda nada por decir

    def speak(self, text, interrupt=False):
        text = clean(text)
        if not text or self.exe is None:
            return
        self.last = text
        if interrupt:
            self.cut()
            self.urgent = text
        else:
            self.queue.append(text)
            del self.queue[:-MAX_QUEUE]
        self.next()

    def cut(self):
        # corta lo que se esta diciendo (lo que esta en la fila se queda)
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass

    def stop(self):
        # callarse del todo
        self.queue.clear()
        self.urgent = None
        proc, self.proc = self.proc, None
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass

    def next(self):
        if self.proc is not None:
            return
        if self.urgent is not None:
            text, self.urgent = self.urgent, None
        elif self.queue:
            text = self.queue.pop(0)
        else:
            if self.on_idle is not None:
                self.on_idle()
            return
        cmd = [self.exe, "-v", str(self.cfg["reader_voice"]), "-s", str(int(self.cfg["reader_rate"])),
               "-a", str(int(self.cfg["reader_volume"])), "--", text]
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as err:
            print("kronreader: no pude hablar:", err, file=sys.stderr)
            self.proc = None
            return
        GLib.child_watch_add(self.proc.pid, self.on_done)

    def on_done(self, pid, _status):
        if self.proc is not None and self.proc.pid == pid:  # (si fue una voz cortada, se ignora)
            self.proc = None
            self.next()


class Reader:
    def __init__(self):
        self.cfg = Config()
        self.speaker = Speaker(self.cfg)
        self.sounds = Earcons(self.cfg)
        self.loop = GLib.MainLoop()
        self.sock = None
        self.atspi = None

    def start(self):
        try:
            os.remove(READER_SOCKET)
        except OSError:
            pass
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(READER_SOCKET)
        os.chmod(READER_SOCKET, 0o600)
        self.sock.setblocking(False)
        GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_ready)
        self.sounds.play("ok")
        self.speaker.speak("KronReader activado", True)
        self.start_atspi()

    def on_ready(self, _fd, _cond):
        try:
            while True:
                self.handle(self.sock.recv(4096).decode(errors="replace").strip())
        except BlockingIOError:
            pass
        return True

    def handle(self, msg):
        cmd, _, arg = msg.partition(" ")
        if cmd == "say":
            self.speaker.speak(arg, False)
        elif cmd == "say!":
            self.speaker.speak(arg, True)
        elif cmd == "sound":
            self.sounds.play(arg.strip())
        elif cmd == "stop":
            self.speaker.stop()
        elif cmd == "repeat":
            if self.speaker.last:
                self.speaker.speak(self.speaker.last, True)
        elif cmd == "reload":
            self.cfg.reload()
            if self.atspi is not None:
                self.atspi.configure()
            if self.cfg["reader_atspi"]:
                self.start_atspi()
            elif self.atspi is not None:
                self.atspi.stop()
                self.atspi = None
        elif cmd == "adjust":
            what, _, way = arg.partition(" ")
            self.adjust(what, way.strip())
        elif cmd == "quit":
            self.speaker.on_idle = self.loop.quit  # termina cuando acabe de hablar
            self.speaker.next()

    def start_atspi(self):
        if self.atspi is not None or not self.cfg["reader_atspi"]:
            return
        try:
            from .atspi_reader import AtspiReader
        except ImportError as err:
            print("kronreader: no pude cargar AT-SPI:", err, file=sys.stderr)
            return
        reader = AtspiReader(self.cfg, lambda text: self.speaker.speak(text, True))
        if reader.start():
            self.atspi = reader
        else:
            print("kronreader: no hay AT-SPI (instala at-spi2-core o gir1.2-atspi-2.0); "
                  "solo anuncio lo de kronnet", file=sys.stderr)

    def adjust(self, what, way):
        # sube o baja el volumen o la velocidad de la voz
        key, step, lo, hi = {"volume": ("reader_volume", 20, 20, 200),
                             "rate": ("reader_rate", 20, 80, 400)}.get(what, (None, 0, 0, 0))
        if key is None:
            return
        value = max(lo, min(hi, int(self.cfg[key]) + (step if way == "up" else -step)))
        self.cfg[key] = value
        if what == "volume":
            self.speaker.speak("Volumen de la voz, %d por ciento" % value, True)
        else:
            self.speaker.speak("Velocidad de la voz, %d palabras por minuto" % value, True)

    def cleanup(self):
        if self.atspi is not None:
            self.atspi.stop()
        self.speaker.stop()
        for path in (READER_SOCKET, READER_PIDFILE):
            try:
                os.remove(path)
            except OSError:
                pass


def main():
    if running(READER_PIDFILE, "kronnet", "--reader"):
        print("kronreader ya esta corriendo", file=sys.stderr)
        return 0
    reader = Reader()
    with open(READER_PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    atexit.register(reader.cleanup)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, reader.loop.quit)
    reader.start()
    reader.loop.run()
    return 0
