# kronnet/notifyd.py - servidor de notificaciones propio (org.freedesktop.Notifications)
# no depende de dunst ni de nada externo; solo se encarga del protocolo, la interfaz
# (popups.py) se le pasa como "ui" con los metodos show(nota), dismiss(id)

from gi.repository import Gio, GLib

from . import __version__

NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"

XML = """
<node>
  <interface name="org.freedesktop.Notifications">
    <method name="GetCapabilities"><arg type="as" direction="out"/></method>
    <method name="Notify">
      <arg type="s" name="app_name" direction="in"/>
      <arg type="u" name="replaces_id" direction="in"/>
      <arg type="s" name="app_icon" direction="in"/>
      <arg type="s" name="summary" direction="in"/>
      <arg type="s" name="body" direction="in"/>
      <arg type="as" name="actions" direction="in"/>
      <arg type="a{sv}" name="hints" direction="in"/>
      <arg type="i" name="expire_timeout" direction="in"/>
      <arg type="u" name="id" direction="out"/>
    </method>
    <method name="CloseNotification"><arg type="u" name="id" direction="in"/></method>
    <method name="GetServerInformation">
      <arg type="s" name="name" direction="out"/>
      <arg type="s" name="vendor" direction="out"/>
      <arg type="s" name="version" direction="out"/>
      <arg type="s" name="spec_version" direction="out"/>
    </method>
    <signal name="NotificationClosed">
      <arg type="u" name="id"/>
      <arg type="u" name="reason"/>
    </signal>
    <signal name="ActionInvoked">
      <arg type="u" name="id"/>
      <arg type="s" name="action_key"/>
    </signal>
  </interface>
</node>
"""

DEFAULT_TIMEOUT = 5000  # ms, cuando la app no pide uno
# razones de cierre de la especificacion: 1 expiro, 2 la cerro el usuario, 3 la cerro la app


class NotificationServer:
    def __init__(self, ui, enabled=lambda: True):
        self.ui = ui
        self.enabled = enabled  # si devuelve False (modo no molestar, pantalla bloqueada) no se muestran
        self.conn = None
        self.next_id = 1

    def start(self):
        Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE,
                         self.on_bus, None, self.on_name_lost)

    def on_bus(self, conn, _name):
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        conn.register_object(PATH, node.interfaces[0], self.on_call, None, None)
        self.conn = conn

    def on_name_lost(self, _conn, _name):
        print("kronnet: ya hay otro servidor de notificaciones corriendo; "
              "las notificaciones las mostrara ese")

    # --- lo que la interfaz nos avisa

    def closed(self, nid, reason):
        self.emit("NotificationClosed", GLib.Variant("(uu)", (nid, reason)))

    def invoke(self, nid, key):
        self.emit("ActionInvoked", GLib.Variant("(us)", (nid, key)))

    def emit(self, signal, params):
        if self.conn is not None:
            self.conn.emit_signal(None, PATH, NAME, signal, params)

    # --- llamadas por dbus

    def on_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        if method == "GetCapabilities":
            invocation.return_value(GLib.Variant(
                "(as)", (["body", "body-markup", "actions", "icon-static"],)))
        elif method == "GetServerInformation":
            invocation.return_value(GLib.Variant(
                "(ssss)", ("Kronnet", "kronnet", __version__, "1.2")))
        elif method == "CloseNotification":
            (nid,) = params.unpack()
            self.ui.dismiss(nid)
            self.closed(nid, 3)
            invocation.return_value(None)
        elif method == "Notify":
            nid = self.notify(*params.unpack())
            invocation.return_value(GLib.Variant("(u)", (nid,)))
        else:
            invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)

    def notify(self, app, replaces_id, icon, summary, body, actions, hints, timeout):
        if replaces_id > 0:
            nid = replaces_id
        else:
            nid = self.next_id
            self.next_id += 1
        urgency = int(hints.get("urgency", 1))
        if timeout < 0:
            timeout = DEFAULT_TIMEOUT
        if urgency >= 2:
            timeout = 0  # las criticas se quedan hasta que las cierres
        note = {
            "id": nid,
            "app": app,
            "icon": icon,
            "summary": summary,
            "body": body,
            "actions": list(zip(actions[0::2], actions[1::2])),
            "urgency": urgency,
            "timeout": timeout,
            "image": hints.get("image-data") or hints.get("image_data") or hints.get("icon_data"),
            "image_path": hints.get("image-path") or hints.get("image_path") or "",
            "desktop_entry": hints.get("desktop-entry", ""),
        }
        if self.enabled():
            self.ui.show(note)
        return nid
