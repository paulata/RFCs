"""RFC 7439's _after_fork clears the context but does not re-arm. Does a forked child see a function the parent
already ran (and DISABLEd) in the same context?"""

import os
import sys

mon = sys.monitoring
E = mon.events
T = 4
seen = set()
rearm_in_child = sys.argv[1] == "rearm"


def cb(code, offset):
    if code.co_name.startswith("root_"):
        seen.add(code.co_name)
    return mon.DISABLE


def root_shared():
    return 1


def after_fork():
    seen.clear()
    if rearm_in_child:
        mon.restart_events()


mon.use_tool_id(T, "t")
mon.register_callback(T, E.PY_START, cb)
mon.set_events(T, E.PY_START)
os.register_at_fork(after_in_child=after_fork)
root_shared()  # parent runs it in this context: DISABLEd
r, w = os.pipe()
pid = os.fork()
if pid == 0:
    root_shared()  # the child runs it too, inside the same test
    os.write(w, repr(sorted(seen)).encode())
    os._exit(0)
os.waitpid(pid, 0)
print(f"{sys.version.split()[0]} child {'re-armed' if rearm_in_child else 'as RFC (no re-arm)'}: child saw {os.read(r, 200).decode()}")
