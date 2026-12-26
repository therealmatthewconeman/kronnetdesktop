# kronnet/windows.py - ventanas abiertas (ewmh via wnck)

import time

from ._gi import Gtk, Wnck


Wnck.set_client_type(Wnck.ClientType.PAGER)
wscreen = Wnck.Screen.get_default()
wscreen.force_update()


def normal_windows():
    # solo ventanas "normales": sin el anillo (desktop) ni el dock
    return [
        w for w in wscreen.get_windows()
        if w.get_window_type() == Wnck.WindowType.NORMAL
        and not w.is_skip_tasklist()
    ]


def activate(win):
    now = Gtk.get_current_event_time()
    if win.is_minimized():
        win.unminimize(now)
    win.activate(now)


def cycle(step):
    wins = normal_windows()
    if not wins:
        return
    active = wscreen.get_active_window()
    ids = [w.get_xid() for w in wins]
    if active is not None and active.get_xid() in ids:
        target = wins[(ids.index(active.get_xid()) + step) % len(wins)]
    else:
        target = wins[0] if step > 0 else wins[-1]
    activate(target)


def go_home():
    wscreen.toggle_showing_desktop(True)


def close_active():
    active = wscreen.get_active_window()
    if active is not None and active.get_xid() in [w.get_xid() for w in normal_windows()]:
        active.close(Gtk.get_current_event_time())


def wait_for_wm(timeout=10.0):
    # al iniciar la sesion, kronnet puede arrancar antes que el gestor de ventanas
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        wscreen.force_update()
        if wscreen.get_window_manager_name():
            return True
        time.sleep(0.2)
    return False
