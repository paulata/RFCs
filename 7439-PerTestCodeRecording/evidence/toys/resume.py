"""Function-entry recording (PY_START only, as RFC 7439) vs code that resumes in a later context.

A generator (or a yield fixture, an iterator, a coroutine) started in context 1 and resumed in context 2 runs its
code in context 2 without a PY_START there. Lines grain (LINE events) would see it; PY_START alone does not.
"""

import sys

mon = sys.monitoring
E = mon.events
T = 4
seen = set()
armed = {}
events = int(sys.argv[1]) if len(sys.argv) > 1 else E.PY_START


def cb(code, *a):
    if code.co_name.startswith("root_"):
        seen.add(code.co_name)
    return mon.DISABLE


def root_gen():
    yield 1
    yield 2  # runs in context 2


def root_helper():
    return 0


def run():
    mon.use_tool_id(T, "t")
    for ev in (E.PY_START, E.PY_RESUME, E.LINE):
        if events & ev:
            mon.register_callback(T, ev, cb)
    mon.set_events(T, events)
    out = []
    g = root_gen()
    seen.clear()
    next(g)
    root_helper()
    out.append(sorted(seen))
    mon.restart_events()
    seen.clear()
    next(g)  # context 2: the generator's second half
    out.append(sorted(seen))
    mon.set_events(T, 0)
    mon.free_tool_id(T)
    return out


names = {E.PY_START: "PY_START", E.PY_START | E.PY_RESUME: "PY_START|PY_RESUME", E.LINE: "LINE"}
print(f"{sys.version.split()[0]} {names.get(events, events)}: context1 {run()[0] if False else ''}", end="")
res = run()
print(f"context1={res[0]} context2={res[1]}")
