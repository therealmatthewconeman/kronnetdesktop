# kronnet/config.py - ajustes, guardados en ~/.config/kronnet/config.json

import copy
import json
import os

from .paths import CONFIG_DIR, CONFIG_FILE

DEFAULTS = {
    "version": 2,
    "autorun": [],             # apps que se abren solas al iniciar sesion
    "favorites": [],           # ids de .desktop, ej: "firefox.desktop"
    "bg": "#ececec",           # color de fondo del escritorio
    "ring": "",                # color del anillo ("" = el color preferido)
    "accent": "#2a6fdb",       # color preferido de la interfaz (azul)
    "icon_size": 64,
    "wallpaper": "",           # ruta de la imagen de fondo
    "wallpaper_mode": "fill",  # fill | fit | stretch
    "animations": True,
    "notifications": True,     # mostrar las notificaciones
    "lock_on_suspend": True,   # bloquear la pantalla antes de suspender
    "ring_mode": "wheel",      # wheel | list
    "dock_edge": "bottom",     # bottom | top
    "dock_height": 52,
    "hide_delay": 2500,        # ms antes de esconder el dock
    "edge_px": 2,              # pixeles del borde que activan el dock
    "any_edge": True,          # mostrar el dock al tocar cualquier borde
    "reader_enabled": False,   # kronreader (el lector de pantalla) encendido
    "reader_voice": "es-419",  # voz de espeak-ng
    "reader_rate": 170,        # palabras por minuto
    "reader_notifications": True,  # leer las notificaciones en voz alta
    "reader_sounds": True,     # sonidos cortos al navegar
    "reader_volume": 100,      # volumen de la voz (20 a 200)
    "reader_atspi": True,      # leer otras apps con AT-SPI
    "reader_hover": False,     # leer lo que hay bajo el mouse (gasta mas)
    "keyboard_timeout": 15,    # segundos sin teclas para soltar el modo teclado (0 = nunca)
}


class Config:
    def __init__(self):
        self.reload()

    @staticmethod
    def read_file():
        try:
            with open(CONFIG_FILE) as f:
                loaded = json.load(f)
            return loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            return {}

    def reload(self):
        self.data = dict(DEFAULTS)
        self.data.update(self.read_file())
        self.snapshot = copy.deepcopy(self.data)  # para saber que cambio desde la ultima vez

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def save(self):
        # guarda solo lo que cambio aqui, mezclado con lo que haya en el archivo: asi otro
        # proceso (kronnet --reader-toggle, por ejemplo) no pierde sus cambios
        changed = {k: v for k, v in self.data.items() if v != self.snapshot.get(k)}
        if not changed and os.path.exists(CONFIG_FILE):
            return
        current = self.read_file()
        current.update(changed)
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(current, f, indent=2)
        os.replace(tmp, CONFIG_FILE)  # asi un corte de luz no deja el archivo a medias
        self.snapshot = copy.deepcopy(self.data)
