# kronnet/sni.py - bandeja del sistema (StatusNotifierItem): los iconitos que dejan
# strawberry, discord, etc. kronnet hace de "watcher" y de "host" a la vez.
# solo usa gio; los widgets estan en traywidget.py

from gi.repository import Gio, GLib

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
ITEM_IFACE = "org.kde.StatusNotifierItem"
MENU_IFACE = "com.canonical.dbusmenu"

WATCHER_XML = """
<node>
  <interface name="org.kde.StatusNotifierWatcher">
    <method name="RegisterStatusNotifierItem"><arg type="s" name="service" direction="in"/></method>
    <method name="RegisterStatusNotifierHost"><arg type="s" name="service" direction="in"/></method>
    <property name="RegisteredStatusNotifierItems" type="as" access="read"/>
    <property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
    <property name="ProtocolVersion" type="i" access="read"/>
    <signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
    <signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
    <signal name="StatusNotifierHostRegistered"/>
    <signal name="StatusNotifierHostUnregistered"/>
  </interface>
</node>
"""


def split_service(service, sender):
    # el item se registra con "bus", "bus/ruta" o solo "/ruta" (el bus es quien llamo)
    if service.startswith("/"):
        return sender, service
    if "/" in service:
        bus, rest = service.split("/", 1)
        return bus, "/" + rest
    return service, "/StatusNotifierItem"


def parse_layout(layout):
    # (id, propiedades, hijos) -> dict con el arbol del menu
    mid, props, children = layout
    return {"id": mid, "props": props, "children": [parse_layout(c) for c in children]}


class Item:
    def __init__(self, tray, bus, path):
        self.tray, self.bus, self.path = tray, bus, path
        self.id = bus + path
        self.props = {}
        self.ready = False
        self.sub_id = None
        self.watch_id = None
        self.reload_pending = False

    # propiedades del item
    @property
    def title(self):
        return self.props.get("Title") or self.props.get("Id") or ""

    @property
    def icon_name(self):
        return self.props.get("IconName", "")

    @property
    def attention_icon_name(self):
        return self.props.get("AttentionIconName", "")

    @property
    def status(self):
        return self.props.get("Status", "Active")

    @property
    def icon_pixmaps(self):
        return self.props.get("IconPixmap", [])

    @property
    def menu_path(self):
        return self.props.get("Menu", "")

    @property
    def item_is_menu(self):
        return bool(self.props.get("ItemIsMenu", False))

    @property
    def icon_theme_path(self):
        return self.props.get("IconThemePath", "")

    # --- vida del item

    def start(self):
        conn = self.tray.conn
        self.watch_id = Gio.bus_watch_name_on_connection(
            conn, self.bus, Gio.BusNameWatcherFlags.NONE,
            lambda c, n, o: None, self.on_vanished)
        self.sub_id = conn.signal_subscribe(
            self.bus, ITEM_IFACE, None, self.path, None,
            Gio.DBusSignalFlags.NONE, self.on_signal)
        self.load()

    def stop(self):
        conn = self.tray.conn
        if self.sub_id is not None:
            conn.signal_unsubscribe(self.sub_id)
            self.sub_id = None
        if self.watch_id is not None:
            Gio.bus_unwatch_name(self.watch_id)
            self.watch_id = None

    def on_vanished(self, _conn, _name):
        self.tray.remove_item(self.id)

    def on_signal(self, _conn, _sender, _path, _iface, signal, _params, *_):
        if signal.startswith("New") and not self.reload_pending:
            self.reload_pending = True
            GLib.timeout_add(50, self.reload_now)

    def reload_now(self):
        self.reload_pending = False
        self.load()
        return False

    def load(self):
        self.tray.conn.call(
            self.bus, self.path, "org.freedesktop.DBus.Properties", "GetAll",
            GLib.Variant("(s)", (ITEM_IFACE,)), GLib.VariantType("(a{sv})"),
            Gio.DBusCallFlags.NONE, 3000, None, self.on_props)

    def on_props(self, conn, res):
        try:
            result = conn.call_finish(res)
        except GLib.Error as err:
            print("kronnet: no pude leer el icono de la bandeja (%s): %s" % (self.bus, err.message))
            if not self.ready:
                self.tray.remove_item(self.id)
            return
        (self.props,) = result.unpack()
        if not self.ready:
            self.ready = True
            self.tray.on_added(self)
        else:
            self.tray.on_changed(self)

    # --- acciones

    def call(self, method, params=None):
        self.tray.conn.call(self.bus, self.path, ITEM_IFACE, method, params, None,
                            Gio.DBusCallFlags.NONE, -1, None, None)

    def activate(self, x, y):
        self.call("Activate", GLib.Variant("(ii)", (x, y)))

    def secondary_activate(self, x, y):
        self.call("SecondaryActivate", GLib.Variant("(ii)", (x, y)))

    def context_menu(self, x, y):
        self.call("ContextMenu", GLib.Variant("(ii)", (x, y)))

    def scroll(self, delta, orientation="vertical"):
        self.call("Scroll", GLib.Variant("(is)", (delta, orientation)))

    # --- menu (dbusmenu)

    def get_menu(self):
        # el arbol del menu del icono, o None si no tiene o no responde
        if not self.menu_path:
            return None
        conn = self.tray.conn
        try:
            conn.call_sync(self.bus, self.menu_path, MENU_IFACE, "AboutToShow",
                           GLib.Variant("(i)", (0,)), None, Gio.DBusCallFlags.NONE, 500, None)
        except GLib.Error:
            pass
        try:
            res = conn.call_sync(
                self.bus, self.menu_path, MENU_IFACE, "GetLayout",
                GLib.Variant("(iias)", (0, -1, [])), GLib.VariantType("(u(ia{sv}av))"),
                Gio.DBusCallFlags.NONE, 1000, None)
        except GLib.Error:
            return None
        _revision, layout = res.unpack()
        return parse_layout(layout)

    def menu_event(self, menu_id, timestamp=0):
        self.tray.conn.call(
            self.bus, self.menu_path, MENU_IFACE, "Event",
            GLib.Variant("(isvu)", (menu_id, "clicked", GLib.Variant("i", 0), timestamp & 0xFFFFFFFF)),
            None, Gio.DBusCallFlags.NONE, -1, None, None)


class Tray:
    # on_added(item), on_removed(item), on_changed(item): los llama cuando cambia la bandeja
    def __init__(self, on_added, on_removed, on_changed):
        self.on_added, self.on_removed, self.on_changed = on_added, on_removed, on_changed
        self.items = {}
        self.conn = None

    def start(self):
        Gio.bus_own_name(Gio.BusType.SESSION, WATCHER_NAME, Gio.BusNameOwnerFlags.NONE,
                         self.on_bus, self.on_name, self.on_name_lost)

    def on_bus(self, conn, _name):
        node = Gio.DBusNodeInfo.new_for_xml(WATCHER_XML)
        conn.register_object(WATCHER_PATH, node.interfaces[0],
                             self.on_call, self.on_get_property, None)
        self.conn = conn

    def on_name(self, conn, _name):
        self.emit("StatusNotifierHostRegistered", None)

    def on_name_lost(self, _conn, _name):
        print("kronnet: ya hay otra bandeja del sistema corriendo; kronnet no mostrara la suya")

    def emit(self, signal, params):
        if self.conn is not None:
            self.conn.emit_signal(None, WATCHER_PATH, WATCHER_NAME, signal, params)

    def on_get_property(self, _conn, _sender, _path, _iface, prop):
        if prop == "RegisteredStatusNotifierItems":
            return GLib.Variant("as", list(self.items))
        if prop == "IsStatusNotifierHostRegistered":
            return GLib.Variant("b", True)
        if prop == "ProtocolVersion":
            return GLib.Variant("i", 0)
        return None

    def on_call(self, _conn, sender, _path, _iface, method, params, invocation):
        if method == "RegisterStatusNotifierItem":
            (service,) = params.unpack()
            bus, path = split_service(service, sender)
            self.add_item(bus, path)
        invocation.return_value(None)

    def add_item(self, bus, path):
        item = Item(self, bus, path)
        if item.id in self.items:
            return
        self.items[item.id] = item
        item.start()
        self.emit("StatusNotifierItemRegistered", GLib.Variant("(s)", (item.id,)))

    def remove_item(self, item_id):
        item = self.items.pop(item_id, None)
        if item is None:
            return
        item.stop()
        if item.ready:
            self.on_removed(item)
        self.emit("StatusNotifierItemUnregistered", GLib.Variant("(s)", (item_id,)))
