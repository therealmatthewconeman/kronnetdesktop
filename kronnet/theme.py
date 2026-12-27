# kronnet/theme.py - el color preferido: css que se pone encima del css de cada parte

DEFAULT = "#2a6fdb"  # azul
PRESETS = (("Azul", DEFAULT), ("Verde", "#2e8b57"), ("Rojo", "#c93c3c"),
           ("Morado", "#7b4fc9"), ("Naranja", "#e07b1f"), ("Rosa", "#d6458b"))


def rgb(text):
    # acepta "#rrggbb" y "rgb(r,g,b)"; si no entiende, azul
    try:
        if text.startswith("#") and len(text) == 7:
            return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
        parts = text[text.index("(") + 1:text.index(")")].split(",")
        return tuple(max(0, min(255, int(float(p)))) for p in parts[:3])
    except (ValueError, AttributeError):
        return rgb(DEFAULT)


def hexa(c):
    return "#%02x%02x%02x" % c


def mix(a, b, amount):
    return tuple(int(round(x * amount + y * (1 - amount))) for x, y in zip(a, b))


def luminance(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def text_on(c):
    # letras oscuras sobre colores claros, blancas sobre colores oscuros
    return "#111111" if luminance(c) > 0.179 else "#ffffff"


def css(accent):
    c = rgb(accent)
    v = {"a": hexa(c), "t": text_on(c), "dark": hexa(mix(c, (24, 24, 24), 0.22))}
    return ("""
.kronnet-dock { background-color: %(dark)s; border: 1px solid %(a)s; border-radius: 16px; }
.kronnet-dock button { border-radius: 12px; }
.kronnet-dock button.task-active { background-color: %(a)s; }
.kronnet-dock button.task-active label { color: %(t)s; }
.kronnet-dock button.kb-focus { box-shadow: inset 0 0 0 4px #ffd54f; background-color: rgba(255,213,79,0.40); }
.kronnet-dock .kb-focus { box-shadow: inset 0 0 0 4px #ffd54f; }
.kronnet-box { background-color: %(dark)s; border: 1px solid %(a)s; border-radius: 16px; }
.kronnet-box label { color: #f0f0f0; }
.kronnet-box label.title { font-weight: bold; }
.kronnet-box button { background-image: none; background-color: rgba(255,255,255,0.10); border: none;
                      box-shadow: none; border-radius: 8px; }
.kronnet-box button:hover { background-color: %(a)s; }
.kronnet-box button:hover label { color: %(t)s; }
.kronnet-box button.kb-focus { box-shadow: inset 0 0 0 3px #ffd54f; }
.kronnet-note { background-color: %(dark)s; border: 2px solid %(a)s; }
.kronnet-note.critical { border: 3px solid #d9534f; }
.kronnet-osd { background-color: %(dark)s; border: 2px solid %(a)s; }
.kronnet-osd progressbar progress { background-color: %(a)s; }
button.kronnet-pill { border: 2px solid %(a)s; }
""" % v).encode()
