# prueba sin pantalla: buscar archivos y que el autorun corra una sola vez por sesion
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kronnet import autorun, filesearch

d = tempfile.mkdtemp()
os.makedirs(d + "/Documentos/.oculta")
for name in ("Documentos/tarea final.txt", "Documentos/.oculta/tarea final 2.txt", "foto.png"):
    open(os.path.join(d, name), "w").close()
assert filesearch.search("TAREA fin", d) == [d + "/Documentos/tarea final.txt"]
assert filesearch.search("ta", d) == []
mark = d + "/marca"
assert autorun.should_run("1", mark) and not autorun.should_run("1", mark)
assert autorun.should_run("2", mark) and not autorun.should_run(None, mark)
print("busqueda y autorun: TODO BIEN")
