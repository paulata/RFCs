"""R9. One recording in one order under-reports cached code.

Two tests call an lru_cache'd in-root function. The RFC recorder (PY_START, DISABLE, local re-arm per test)
credits the cached body only to whichever test runs first. Run: python3.12+ order.py
"""

import functools
import sys

mon = sys.monitoring
E = mon.events
FIRST, AGAIN = 3, 4
cur = {}


def root_body(n):  # the code a later test never reaches
    return n * 2


@functools.lru_cache(maxsize=None)
def root_cached(n):
    return root_body(n)


def test_a():
    return root_cached(1)


def test_b():
    return root_cached(1) + 1


def _first(code, off):
    if code.co_name.startswith("root_"):
        mon.set_local_events(AGAIN, code, E.PY_START)
        cur[id(code)] = code
    return mon.DISABLE


def _again(code, off):
    cur[id(code)] = code
    return mon.DISABLE


def rearm():
    for c in list(cur.values()):
        ev = mon.get_local_events(AGAIN, c)
        mon.set_local_events(AGAIN, c, 0)
        mon.set_local_events(AGAIN, c, ev)
    cur.clear()


mon.use_tool_id(FIRST, "f")
mon.use_tool_id(AGAIN, "a")
mon.register_callback(FIRST, E.PY_START, _first)
mon.register_callback(AGAIN, E.PY_START, _again)
mon.set_events(FIRST, E.PY_START)


def run(order):
    root_cached.cache_clear()
    rearm()
    out = {}
    for t in order:
        t()
        out[t.__name__] = sorted(c.co_name for c in cur.values())
        rearm()
    return out


print(sys.version.split()[0])
print("forward", run([test_a, test_b]))
print("reverse", run([test_b, test_a]))
