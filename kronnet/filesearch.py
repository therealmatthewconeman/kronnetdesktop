# kronnet/filesearch.py - buscar archivos en tu carpeta personal, para la lista de apps.
#
# no guarda indices ni corre nada de fondo: busca solo cuando escribes, y se rinde
# despues de un ratito para no ahogar una compu lenta.

import os
import time

# carpetas enormes que casi nunca tienen lo que buscas
SKIP = {"node_modules", "__pycache__", "venv", "build", "target", "snap"}
MIN_LETTERS = 3   # con menos letras saldria casi todo
LIMIT = 12        # cuantos archivos mostrar como mucho
SECONDS = 1.5     # tiempo maximo buscando


def search(query, root=None, limit=LIMIT, seconds=SECONDS, cancelled=lambda: False):
    # devuelve rutas de archivos y carpetas cuyo nombre tiene todas las palabras de "query"
    words = query.lower().split()
    if len("".join(words)) < MIN_LETTERS:
        return []
    root = root or os.path.expanduser("~")
    found, deadline = [], time.monotonic() + seconds
    pending = [root]
    while pending:
        # se recorre por niveles: primero lo que esta mas a la mano
        next_level = []
        for folder in pending:
            if cancelled() or time.monotonic() > deadline:
                return found
            try:
                entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
            except OSError:  # carpeta sin permiso
                continue
            for entry in entries:
                if entry.name.startswith("."):  # los ocultos no
                    continue
                name = entry.name.lower()
                if all(w in name for w in words):
                    found.append(entry.path)
                    if len(found) >= limit:
                        return found
                try:
                    if entry.is_dir(follow_symlinks=False) and entry.name not in SKIP:
                        next_level.append(entry.path)
                except OSError:
                    pass
        pending = next_level
    return found
