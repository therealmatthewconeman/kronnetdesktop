# prueba sin pantalla: que se entienda bien lo que contestan nmcli, pactl y bluetoothctl
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stubs; stubs.install()  # gtk de mentira
from kronnet import netinfo as n

nets = n.parse_wifi(" :40:WPA2:casa\n*:30:WPA2:casa\n :90::cafe\\:libre\n :50:--:\n")
assert nets == [("casa", 30, True, True), ("cafe:libre", 90, False, False)], nets
sinks = n.parse_sinks("Sink #1\n\tName: alsa.a\n\tDescription: Parlantes\n")
assert sinks == [("alsa.a", "Parlantes")], sinks
devs = n.parse_devices("Device AA:BB:CC:DD:EE:FF Mis audifonos\nbasura\n")
assert devs == [("AA:BB:CC:DD:EE:FF", "Mis audifonos")], devs
n.command = lambda cmd, timeout=30: (False, "")
assert n.connect_wifi("x", True) == ("password", "x") and n.connect_wifi("x", False)[0] == "error"
print("cajitas: TODO BIEN")
