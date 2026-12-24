"""1.1.7. "Fail open" (try/except in every callback) does not cover a crash inside the recorder.

Runs a two-test pytest file three times: plain; with a recorder callback that raises (caught, as the RFC does);
with a recorder callback that segfaults. Prints pytest's exit code and outcome line for each.
Run: python3.12 fault.py   (needs pytest)
"""

import os
import subprocess
import sys
import tempfile
import textwrap

d = tempfile.mkdtemp()
open(os.path.join(d, "test_x.py"), "w").write("def test_a():\n    assert 1\n\ndef test_b():\n    assert 2\n")
plugin = textwrap.dedent(
    """
    import ctypes, os, sys
    mon = sys.monitoring
    MODE = os.environ["FAULT"]
    def cb(code, off):
        try:
            if code.co_name == "test_b":
                if MODE == "raise":
                    raise RuntimeError("recorder bug")
                if MODE == "segv":
                    ctypes.string_at(0)  # a native fault: no except clause sees it
        except Exception:
            pass  # the RFC's fail-open
        return mon.DISABLE
    mon.use_tool_id(3, "rec")
    mon.register_callback(3, mon.events.PY_START, cb)
    mon.set_events(3, mon.events.PY_START)
    """
)
open(os.path.join(d, "recplug.py"), "w").write(plugin)
for mode in ("off", "raise", "segv"):
    env = dict(os.environ, FAULT=mode, PYTHONPATH=d)
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_x.py"]
    if mode != "off":
        args[3:3] = ["-p", "recplug"]
    p = subprocess.run(args, cwd=d, env=env, capture_output=True, text=True)
    last = (p.stdout.strip().splitlines() or ["<no output>"])[-1]
    print(f"{mode:5}: exit {p.returncode:4}  {last}")
