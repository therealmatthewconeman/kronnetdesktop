# kronnet/anim.py - animaciones simples

from ._gi import GLib


class Anim:
    # animacion simple: llama step(t) con t de 0 a 1 (suavizado) durante 'ms' milisegundos
    def __init__(self, cfg):
        self.cfg = cfg
        self.id = None

    def run(self, ms, step, done=None):
        self.stop()
        if not self.cfg["animations"]:
            step(1.0)
            if done:
                done()
            return
        start = GLib.get_monotonic_time()

        def tick():
            t = min(1.0, (GLib.get_monotonic_time() - start) / (ms * 1000))
            step(1 - (1 - t) ** 3)  # arranca rapido y frena al final
            if t >= 1.0:
                self.id = None
                if done:
                    done()
                return False
            return True

        self.id = GLib.timeout_add(16, tick)

    def stop(self):
        if self.id is not None:
            GLib.source_remove(self.id)
            self.id = None
