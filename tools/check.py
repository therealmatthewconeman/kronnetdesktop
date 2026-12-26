import os
import ast, builtins, glob, os
bad = 0
for path in sorted(glob.glob(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/kronnet/*.py")):
    tree = ast.parse(open(path, encoding="utf-8").read())
    defined = set(dir(builtins)) | {"__file__", "__name__", "__version__"}
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)): defined.add(n.name)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store): defined.add(n.id)
        elif isinstance(n, ast.arg): defined.add(n.arg)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names: defined.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name: defined.add(n.name)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    missing = sorted(used - defined)
    if missing: bad += 1; print(os.path.basename(path), "usa nombres sin definir:", missing)
print("nombres sin definir:", "ninguno" if not bad else "REVISAR")
