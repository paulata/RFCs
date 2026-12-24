"""Per-context cost: local re-arm vs restart_events(), with many out-of-root functions called in every context.

N_OUT out-of-root functions (stand-in for torch) and N_IN in-root ones, all called once per context, CTX contexts.
"""

import sys
import time

mon = sys.monitoring
E = mon.events
FIRST, AGAIN = 3, 4
N_OUT, N_IN, CTX = int(sys.argv[2]), int(sys.argv[3]), 200
how = sys.argv[1]
armed = {}
ns = {}
exec("\n".join(f"def out_{i}(): return {i}" for i in range(N_OUT)), ns)
exec("\n".join(f"def root_{i}(): return {i}" for i in range(N_IN)), ns)
outs = [ns[f"out_{i}"] for i in range(N_OUT)]
ins = [ns[f"root_{i}"] for i in range(N_IN)]
seen = set()


def _first(code, offset):
    if code.co_name.startswith("root_"):
        mon.set_local_events(AGAIN, code, E.PY_START)
        armed[id(code)] = code
        seen.add(id(code))
    return mon.DISABLE


def _again(code, offset):
    seen.add(id(code))
    return mon.DISABLE


mon.use_tool_id(FIRST, "first")
mon.use_tool_id(AGAIN, "again")
mon.register_callback(FIRST, E.PY_START, _first)
mon.register_callback(AGAIN, E.PY_START, _again)
mon.set_events(FIRST, E.PY_START)
t0 = time.perf_counter()
for _ in range(CTX):
    seen.clear()
    for f in outs:
        f()
    for f in ins:
        f()
    assert len(seen) == N_IN
    if how == "restart":
        mon.restart_events()
    else:
        for code in armed.values():
            ev = mon.get_local_events(AGAIN, code)
            mon.set_local_events(AGAIN, code, 0)
            mon.set_local_events(AGAIN, code, ev)
dt = time.perf_counter() - t0
mon.set_events(FIRST, 0)
# baseline: same calls, no monitoring
t1 = time.perf_counter()
for _ in range(CTX):
    for f in outs:
        f()
    for f in ins:
        f()
base = time.perf_counter() - t1
print(f"{how:8s} out={N_OUT} in={N_IN}: {1e3 * dt / CTX:.2f} ms/context, unmonitored {1e3 * base / CTX:.2f} ms/context")
