"""How many torch_spyre modules does `import torch` load, by static imports alone?

torch loads torch_spyre through the `torch.backends` entry point `torch_spyre:_autoload`. Start from
torch_spyre/__init__.py's module-level imports plus the imports inside `_autoload`, then follow every
module-level import (including under `if`/`try`, excluding function bodies) through torch_spyre.
A static lower bound: lazy imports inside functions that run at import time are not followed.
Usage: python3 import_closure.py <torch-spyre checkout>
"""

import ast
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
pkg = root / "torch_spyre"
mods = {}
for p in pkg.rglob("*.py"):
    rel = p.relative_to(root).with_suffix("")
    name = ".".join(rel.parts[:-1] if rel.name == "__init__" else rel.parts)
    mods[name] = p


def resolve(cur, node):
    """Names a node imports, as torch_spyre module names that exist."""
    out = []
    if isinstance(node, ast.Import):
        out = [a.name for a in node.names]
    elif isinstance(node, ast.ImportFrom):
        base = node.module or ""
        if node.level:
            parts = cur.split(".")
            is_pkg = mods[cur].name == "__init__.py"
            parts = parts if is_pkg else parts[:-1]
            parts = parts[: len(parts) - (node.level - 1)]
            base = ".".join(parts + ([base] if base else []))
        out = [base] + [f"{base}.{a.name}" for a in node.names]
    res = []
    for n in out:
        while n and n not in mods:  # `import a.b.c` loads a, a.b, a.b.c
            n = n.rpartition(".")[0]
        while n:
            if n in mods:
                res.append(n)
            n = n.rpartition(".")[0]
    return res


def module_level(tree):
    """Import nodes executed at import time: skip function and lambda bodies."""
    stack = list(tree.body)
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            yield n
        stack.extend(ast.iter_child_nodes(n))


trees = {m: ast.parse(p.read_text()) for m, p in mods.items()}
start = set()
init = trees["torch_spyre"]
for n in module_level(init):
    start.update(resolve("torch_spyre", n))
# _autoload and the functions of __init__.py it calls, transitively (_load, _autoload_impl, ...)
funcs = {f.name: f for f in init.body if isinstance(f, ast.FunctionDef)}
todo_f, done_f = ["_autoload"], set()
while todo_f:
    name = todo_f.pop()
    if name in done_f or name not in funcs:
        continue
    done_f.add(name)
    for n in ast.walk(funcs[name]):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            start.update(resolve("torch_spyre", n))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            todo_f.append(n.func.id)
print("functions followed in __init__.py:", sorted(done_f))
seen = {"torch_spyre"}
todo = list(start)
while todo:
    m = todo.pop()
    if m in seen:
        continue
    seen.add(m)
    for n in module_level(trees[m]):
        todo.extend(resolve(m, n))
print(f"torch_spyre modules: {len(mods)}; loaded by `import torch` (static, module-level): {len(seen)}")
