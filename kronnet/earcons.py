# kronnet/earcons.py - sonidos cortos para kronreader (los genera solo, sin archivos de audio)

import math
import os
import shutil
import struct
import subprocess
import time
import wave

RATE = 22050

# nombre -> notas (frecuencia en hz, duracion en ms)
SOUNDS = {
    "tick": [(1400, 18)],
    "move": [(760, 30)],
    "ok": [(660, 60), (880, 90)],
    "error": [(180, 200)],
    "open": [(520, 50), (780, 80)],
    "close": [(780, 50), (520, 80)],
    "notify": [(988, 90), (1319, 140)],
    "lock": [(500, 70), (330, 120)],
    "unlock": [(600, 70), (900, 110)],
}

# reproductores que se prueban, en orden
PLAYERS = (("pw-play",), ("paplay",), ("aplay", "-q"), ("play", "-q"))


def cache_dir():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "kronnet", "sounds")


def make_wav(path, notes):
    frames = bytearray()
    for freq, ms in notes:
        n = int(RATE * ms / 1000)
        for i in range(n):
            env = min(1.0, i / (RATE * 0.004), (n - i) / (RATE * 0.010))  # sube y baja suave
            v = 0.35 * env * math.sin(2 * math.pi * freq * i / RATE)
            frames += struct.pack("<h", int(v * 32767))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))


class Earcons:
    def __init__(self, cfg):
        self.cfg = cfg
        self.dir = cache_dir()
        self.last = {}
        self.player = None
        for cmd in PLAYERS:
            exe = shutil.which(cmd[0])
            if exe:
                self.player = (exe,) + cmd[1:]
                break
        if self.player is None:
            print("kronreader: no encuentro con que reproducir sonidos (pw-play, paplay o aplay)")
        self.prepare()

    def path(self, name):
        return os.path.join(self.dir, name + ".wav")

    def prepare(self):
        try:
            os.makedirs(self.dir, exist_ok=True)
            for name, notes in SOUNDS.items():
                if not os.path.exists(self.path(name)):
                    make_wav(self.path(name), notes)
        except OSError as err:
            print("kronreader: no pude preparar los sonidos:", err)
            self.player = None

    def play(self, name):
        if not self.cfg["reader_sounds"] or self.player is None or name not in SOUNDS:
            return
        now = time.monotonic()
        if now - self.last.get(name, 0.0) < 0.04:  # sin repetir el mismo sonido pegado
            return
        self.last[name] = now
        try:
            subprocess.Popen([*self.player, self.path(name)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
