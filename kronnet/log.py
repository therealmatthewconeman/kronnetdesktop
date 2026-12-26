# kronnet/log.py - mensajes de depuracion: se ven con KRONNET_DEBUG=1 en el entorno

import os
import sys


def debug(*args):
    if os.environ.get("KRONNET_DEBUG"):
        print("kronnet:", *args, file=sys.stderr, flush=True)
