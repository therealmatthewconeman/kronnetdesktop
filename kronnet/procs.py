# kronnet/procs.py - saber si un proceso nuestro sigue vivo (sin importar gtk)

import os


def running(pidfile, *needles):
    # True si el pid guardado en pidfile existe y su comando contiene todas las palabras
    try:
        with open(pidfile) as f:
            pid = int(f.read())
        if pid == os.getpid():
            return False
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            cmd = f.read().decode(errors="replace")
        return all(n in cmd for n in needles)
    except (OSError, ValueError):
        return False
