"""R5. Code that torch.compile traces but never calls is invisible to a PY_START recorder.

test_1 compiles f, which calls root_helper; Dynamo reads root_helper's bytecode and inlines it.
test_2 calls the compiled f again: the compiled graph runs, root_helper's Python never starts.
Run with CPU torch: python3.12 dynamo_inline.py
"""

import sys

import torch

mon = sys.monitoring
E = mon.events
FIRST, AGAIN = 3, 4
cur = {}
HERE = __file__


def root_helper(x):
    return x * 2 + 1


def root_f(x):
    return root_helper(x).sin()


def _first(code, off):
    if code.co_filename == HERE and code.co_name.startswith("root_"):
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

cf = torch.compile(root_f, backend="eager")
x = torch.ones(3)


def eager_test():
    root_f(x)


def compiled_test():
    cf(x)


if sys.argv[1:] == ["hook"]:
    # The fix to test: count the code Dynamo reads as run, by wrapping the translator's run().
    from torch._dynamo import symbolic_convert as sc

    _run = sc.InstructionTranslatorBase.run

    def run(self):
        code = getattr(self, "f_code", None)
        if code is not None and code.co_filename == HERE:
            cur[id(code)] = code
        return _run(self)

    sc.InstructionTranslatorBase.run = run
    print("with the Dynamo read hook")

for name, t in [("eager", eager_test), ("compiled 1st", compiled_test), ("compiled 2nd", compiled_test)]:
    rearm()
    t()
    print(f"{name}: {sorted(c.co_name for c in cur.values())}")
