# kronnet

una shell para x11 inspirada en sugar (la de las laptops xo). no trae su propio gestor de
ventanas: corre sobre uno normal (openbox por defecto) y funciona con apps normales.

- **rueda de favoritos** como escritorio, con un muñequito al centro que abre bloquear,
  suspender, cerrar sesión, reiniciar, apagar y ajustes
- **modo lista** de todas las apps, con búsqueda (como j4-dmenu-desktop), y estrella para
  meter apps a la rueda. si instalas o quitas una app, la lista se actualiza sola
- **dock que se esconde:** aparece al tocar el borde de la pantalla o con la tecla super.
  trae menú, cambiar de ventana, cerrar, ventanas abiertas, bandeja del sistema, volumen,
  red, bluetooth, batería y hora
- **notificaciones propias** (sin dunst ni nada externo)
- **bandeja del sistema:** los iconitos de apps como strawberry o discord
- **teclas de volumen y brillo**, con un cuadrito en pantalla (osd)
- **kronreader**, un lector de pantalla propio (voz y sonidos) para usar kronnet sin ver la pantalla
- **manejo completo con el teclado:** el dock, la rueda y la lista se usan sin mouse
- **bloqueo de pantalla** que pide tu contraseña, en todas las pantallas
- **panel de control** (fondo de pantalla, colores, dock, volumen, brillo, teclado)
- animaciones suaves (se pueden apagar)

## requisitos

python 3, gtk 3, libwnck 3 y python3-gobject. para la sesión, openbox (u otro wm).
para los botones y teclas del dock: `wpctl` (volumen), `brightnessctl` (brillo), `nmcli`
(red) y `bluetoothctl`. para kronreader: `espeak-ng` (la voz) y `pw-play`, `paplay` o `aplay` (los sonidos). el bloqueo de pantalla usa pam (ya viene en casi todas las distros).

```
# fedora
sudo dnf install python3-gobject gtk3 libwnck3 openbox brightnessctl espeak-ng
# debian / ubuntu
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 openbox brightnessctl espeak-ng
# arch
sudo pacman -S python-gobject gtk3 libwnck3 openbox brightnessctl espeak-ng
```

## probarlo sin instalar

dentro de una ventana, sin tocar tu sesión (necesita `Xephyr`: en fedora
`xorg-x11-server-Xephyr`):

```
Xephyr :1 -screen 1280x720 &
DISPLAY=:1 ./bin/kronnet-session
```

ojo: apagar y reiniciar son de verdad, aunque estés dentro de Xephyr. la sesión de prueba
tiene su propio dock y sus propias teclas.

## instalar y actualizar

```
sudo ./install.sh
```

instala el comando `kronnet`, la sesión `kronnet-session`, una entrada "Kronnet" para el
login (`/usr/share/xsessions/kronnet.desktop`) y el servicio de pam del bloqueo de pantalla
(`/etc/pam.d/kronnet`). cierra sesión y elige Kronnet en el login. tu login tiene que mostrar
sesiones de x11 (algunas versiones nuevas de gdm las esconden; sddm y lightdm las muestran).

**para actualizar** no hace falta desinstalar: descomprime la versión nueva y corre otra vez
`sudo ./install.sh`. el instalador ve lo que tienes, te dice "actualizando 0.3.0 -> 0.4.0",
reemplaza los archivos (sin dejar basura de la versión anterior) y no toca tu configuración
ni tus favoritos. si ya tienes kronnet abierto, corre `kronnet --restart` (sin sudo) para
usar la versión nueva sin cerrar sesión. si el paquete es más viejo que lo instalado, se
niega a menos que uses `--force`.

para otra carpeta: `sudo PREFIX=/opt/kronnet ./install.sh`.
para quitarlo: `sudo ./uninstall.sh` (tu config en `~/.config/kronnet` no se borra).

## teclas

con openbox, la sesión deja estas teclas listas. con otro wm, liga tú las teclas al comando
que está al lado.

| tecla | comando |
|---|---|
| super | `kronnet --toggle-dock` |
| super + espacio | `kronnet --toggle-menu` |
| ctrl + alt + l, super + l | `kronnet --lock` |
| volumen (subir, bajar, silencio) | `kronnet --volume-up`, `--volume-down`, `--volume-mute` |
| brillo (subir, bajar) | `kronnet --brightness-up`, `--brightness-down` |
| super + d | `kronnet --keyboard-dock` (el dock con el teclado) |
| super + r | `kronnet --keyboard-wheel` (la rueda con el teclado) |
| super + 1 ... 9 | `kronnet --launch N` (abre el favorito N de la rueda) |
| super + shift + r | `kronnet --reader-toggle` (enciende o apaga kronreader) |
| super + shift + espacio | `kronnet --reader-repeat` (repite lo último que dijo) |
| super + shift + s | `kronnet --reader-status` (hora, batería, volumen, red) |
| super + shift + w | `kronnet --reader-window` (la ventana activa) |
| super + shift + x | `kronnet --reader-stop` (se calla) |
| super + shift + arriba, abajo | `kronnet --reader-volume-up`, `--reader-volume-down` (volumen de la voz) |
| super + shift + derecha, izquierda | `kronnet --reader-rate-up`, `--reader-rate-down` (velocidad de la voz) |

## manejo con el teclado

kronnet se puede usar sin mouse. al entrar a un modo, kronnet toma el teclado hasta que
sales con escape (con kronreader encendido, dice cada paso en voz alta).

para que nunca se quede con el teclado de más, kronnet lo suelta solo: con escape, con un clic
del mouse, cuando se abre o se activa otra ventana, con alt+tab (que además cambia de ventana)
y otros atajos con alt o super, o si pasan 15 segundos sin apretar nada (se cambia o se apaga
con `keyboard_timeout` en `~/.config/kronnet/config.json`; 0 = nunca).

- **dock** (super + d): izquierda y derecha para moverte (también tab), enter para elegir,
  menú o la tecla `m` para el menú del icono de la bandeja, arriba y abajo cambian el
  volumen cuando estás en él, escape para salir
- **rueda** (super + r): flechas para moverte, enter para abrir, el muñequito abre el menú del
  sistema (bloquear, suspender, cerrar sesión, reiniciar, apagar, ajustes). escribir una
  letra, tab o `/` pasan a la lista; escape sale
- **lista** (super + espacio): escribes para buscar, flechas para elegir, enter abre,
  ctrl + d añade o quita la app de la rueda, tab vuelve a la rueda, escape borra la búsqueda
  y luego sale
- **panel de control**: tab y shift + tab para moverte, escape vuelve al inicio y luego lo cierra

## kronreader, el lector de pantalla

kronreader habla con la voz de `espeak-ng` y usa sonidos cortos. corre aparte
(`kronreader`, o `kronnet --reader`) y kronnet le manda lo que pasa. se enciende y apaga con
super + shift + r, o en el panel de control, en "accesibilidad" (ahí también eliges la voz,
la velocidad y si lee las notificaciones). si queda encendido, arranca solo con kronnet.

dice, por ejemplo: "ventana activa: Wikipedia - Chromium", "el dock está visible en la
pantalla", "volumen aumentado por 5%, 50 de 100", "Tux Paint, elemento en la rueda" y
"nueva notificación, de Discord: usuario: mensaje". también dice lo que hay bajo el mouse en
las ventanas de kronnet (botones, listas, menús de la bandeja y ajustes) y lo que pasa en el
bloqueo de pantalla.

**otras apps (at-spi):** kronreader también lee las demás apps, como orca: dice donde cae el
foco (botones, campos, menús, listas, enlaces), cada letra que escribes y la línea o la letra
cuando mueves el cursor en un texto. nunca lee contraseñas. en ajustes, "accesibilidad", se
puede activar también leer lo que hay bajo el mouse (gasta más). necesita la librería de
at-spi para python (`at-spi2-core` en fedora y arch, `gir1.2-atspi-2.0` en debian). las apps ya
abiertas no muestran sus controles hasta que las cierres y las abras de nuevo; chromium a veces
pide la opción `--force-renderer-accessibility`. con `KRONNET_DEBUG=1 kronreader` se ven los
eventos en la consola. no uses orca al mismo tiempo: hablarían los dos.

**voz:** el volumen y la velocidad se cambian en ajustes o con super + shift + flechas.

## notificaciones y bandeja del sistema

kronnet es el servidor de notificaciones (`org.freedesktop.Notifications`). solo puede haber
uno por sesión: si tienes dunst, mako u otro corriendo, ese gana y kronnet avisa en la
consola. con la pantalla bloqueada no se muestran.

la bandeja usa el protocolo moderno (StatusNotifierItem), que es el que usan casi todas las
apps actuales. las apps tienen que abrirse después de kronnet para que lo usen; las apps
muy viejas, que solo conocen la bandeja antigua (xembed), no van a aparecer.

## bloqueo de pantalla

`kronnet --lock` tapa todas las pantallas, toma el teclado y el mouse, y pide la contraseña
de tu usuario (se revisa con pam). corre en su propio proceso: si la shell se cae, la
pantalla sigue bloqueada. antes de suspender desde el menú del muñequito también bloquea
(se puede apagar en ajustes).

si algún día te quedas afuera (por ejemplo, una mala configuración de pam), ctrl+alt+f2,
entra a la consola y corre `pkill -f 'kronnet.*--lock'`. kronnet no bloquea si no encuentra
pam, justo para no dejarte afuera.

## qué hace la sesión

`kronnet-session` arranca el gestor de ventanas y kronnet. con openbox genera una config
propia (`~/.config/kronnet/openbox-rc.xml`, a partir de la de tu sistema) donde:

- todas las ventanas normales se abren maximizadas y sin bordes
- hay un solo escritorio (workspace) y se quitan las teclas y el scroll que cambian de escritorio
- se agregan las teclas de arriba

esas teclas se vuelven a generar cada vez que arranca kronnet (por ejemplo después de
actualizar) y se recarga openbox solo. si algún día no se aplican, `kronnet --setup-keys` lo hace a mano.

si quieres tu propia config de openbox, copia ese archivo a
`~/.config/kronnet/openbox-rc.custom.xml` y edítalo: se usa tal cual.

### otros gestores de ventanas

crea `~/.config/kronnet/session.conf` (es un script de shell):

```
WM=mi-wm
# o, si necesita argumentos:
WM_CMD="mi-wm --opcion"
# comando del botón "cerrar sesión" (por defecto: openbox --exit)
LOGOUT_CMD="mi-wm --exit"
```

con otro wm tú tienes que dejar las ventanas maximizadas y sin bordes, y ligar las teclas.

### inicio y registro

- `~/.config/kronnet/autostart.sh` (si existe y es ejecutable) corre al iniciar la sesión
- lo que imprima la sesión queda en `~/.config/kronnet/session.log`
- si kronnet se cae, la sesión lo vuelve a abrir (hasta 5 veces)

## archivos

```
bin/kronnet            lanzador del programa
bin/kronreader         lanzador del lector de pantalla
bin/kronnet-session    la sesión (wm + kronnet)
data/kronnet.desktop.in  entrada para el login
kronnet/               el programa, en python
  shell.py             junta todo y arranca
  wheel.py ring.py     la rueda y el escritorio
  applist.py           la lista con búsqueda
  dock.py panel.py     el dock y el panel de control
  notifyd.py popups.py notificaciones (protocolo y ventanitas)
  sni.py traywidget.py bandeja del sistema (protocolo y widgets)
  kronreader.py earcons.py speak.py   el lector de pantalla, sus sonidos y como le habla kronnet
  atspi_reader.py      kronreader lee otras apps (at-spi)
  a11y.py keynav.py    voz en los widgets y modo teclado
  osd.py               el cuadrito de volumen y brillo
  lock.py pam_auth.py  bloqueo de pantalla y revisión de contraseña
  ipc.py               comandos "kronnet --algo" hacia la shell
  windows.py system.py ventanas abiertas y estado del sistema
  config.py            ajustes (~/.config/kronnet/config.json)
  openbox_cfg.py       arma la config de openbox
install.sh uninstall.sh dist.sh
```

## armar un paquete para repartir

```
./dist.sh
```

crea `kronnet-VERSION.tar.gz`; quien lo reciba lo descomprime y corre `sudo ./install.sh`.
para hacer un paquete de tu distro (rpm, deb...) usa `DESTDIR` y `PREFIX`, por ejemplo:
`PREFIX=/usr DESTDIR=$pkgdir ./install.sh --no-deps-check`.
la versión se cambia en `kronnet/__init__.py`.

## 0.5.0

color preferido (panel > apariencia), atajos mas rapidos (mensajero en c, necesita gcc para instalarse),
dock sin trabarse y el boton rueda/lista del dock pasa el teclado.

## git

`git log --oneline` muestra las partidas guardadas. guardar otra: `git add -A && git commit -m "que cambie"`.

## 26.12

cajitas de sonido, wifi y bluetooth en el dock (clic en el icono, o super+d y enter) y ventana
"acerca de" en el panel de control. usa `pactl` y `nmcli`.

## 26.12.2

buscar archivos desde la lista de apps, autorun (panel > Al prender; necesita cerrar sesion una vez),
textos con mayusculas y cajitas redondas.

## licencia

copyright (c) 2026 Matthew Coneman (brick). gpl versión 3.
