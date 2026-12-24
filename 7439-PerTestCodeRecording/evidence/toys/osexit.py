"""B8. A plain os.fork() child that leaves through os._exit writes nothing under the RFC's exit hooks.

Mirrors the RFC: the child inherits ctx ["test", nodeid]; _at_exit flushes only child/before contexts and runs
from atexit; multiprocessing's Finalize is registered only via multiprocessing.util.register_after_fork, which
plain os.fork does not trigger. torch_spyre's parallel_precompile and sa_cooptimizer fork and os._exit.
Run: python3.12+ osexit.py [wrap]
"""

import atexit
import os
import sys
import tempfile

out = tempfile.mkdtemp()
ctx = ["test", "tests/test_x.py::test_y"]
wrap = len(sys.argv) > 1 and sys.argv[1] == "wrap"


def flush():
    with open(os.path.join(out, f"{os.getpid()}.jsonl"), "a") as fh:
        fh.write(f'{{"t": "{ctx[1]}", "k": "{ctx[0]}"}}\n')


def _at_exit():  # as in the RFC
    if ctx[0] in ("child", "before"):
        flush()


atexit.register(_at_exit)

if wrap:  # the fix: flush before os._exit, in every recorded process
    _real = os._exit

    def _exit(code):
        try:
            flush()
        finally:
            _real(code)

    os._exit = _exit

pid = os.fork()
if pid == 0:
    os._exit(0)  # what parallel_precompile.py and sa_cooptimizer.py do
os.waitpid(pid, 0)
child = os.path.join(out, f"{pid}.jsonl")
print(f"{'wrapped' if wrap else 'as RFC'}: child record written: {os.path.exists(child)}")
