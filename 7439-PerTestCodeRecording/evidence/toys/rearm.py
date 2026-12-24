"""Does the RFC's "local re-arm" (set_local_events off then on) re-enable a PY_START that returned DISABLE?

Mirrors RFC 7439's recorder: tool FIRST (global PY_START, DISABLE once), tool AGAIN (local PY_START on in-root code,
DISABLE per context), re-armed between contexts either by local toggle or by restart_events().
Prints, per context, which in-root functions were seen, and how many times FIRST fired on out-of-root code.
"""

import sys

mon = sys.monitoring
E = mon.events
FIRST, AGAIN = 3, 4
seen = set()
first_calls = {"in": 0, "out": 0}
armed = {}


def in_root(code):
    return code.co_name.startswith("root_")


def _first(code, offset):
    if in_root(code):
        first_calls["in"] += 1
        mon.set_local_events(AGAIN, code, E.PY_START)
        armed[id(code)] = code
        seen.add(code.co_name)
    else:
        first_calls["out"] += 1
    return mon.DISABLE


def _again(code, offset):
    seen.add(code.co_name)
    return mon.DISABLE


def root_a():
    return 1


def root_b():
    return 2


def other():
    return 3


def rearm(how):
    if how == "restart":
        mon.restart_events()
    else:
        for code in armed.values():
            ev = mon.get_local_events(AGAIN, code)
            mon.set_local_events(AGAIN, code, 0)
            mon.set_local_events(AGAIN, code, ev)


def run(how):
    mon.use_tool_id(FIRST, "first")
    mon.use_tool_id(AGAIN, "again")
    mon.register_callback(FIRST, E.PY_START, _first)
    mon.register_callback(AGAIN, E.PY_START, _again)
    mon.set_events(FIRST, E.PY_START)
    out = []
    for ctx in range(3):
        seen.clear()
        root_a()
        root_b()
        other()
        out.append(sorted(seen))
        rearm(how)
    mon.set_events(FIRST, 0)
    for code in armed.values():
        mon.set_local_events(AGAIN, code, 0)
    mon.free_tool_id(FIRST)
    mon.free_tool_id(AGAIN)
    return out


how = sys.argv[1]
res = run(how)
print(f"{sys.version.split()[0]} rearm={how}: per context {res}; FIRST fired in-root={first_calls['in']} out-of-root={first_calls['out']}")
