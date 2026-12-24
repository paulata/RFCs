"""1.2.7. A child Python started with -I (or -E, -S, or its own env) skips sitecustomize and records nothing.
An audit hook in the parent sees the child start and can mark the test weak.

Run: python3.12 weak_child.py
"""

import os
import subprocess
import sys
import tempfile

d = tempfile.mkdtemp()
out = os.path.join(d, "rec")
os.makedirs(out)
# the RFC's mechanism: a sitecustomize on PYTHONPATH starts the recorder in every Python
open(os.path.join(d, "sitecustomize.py"), "w").write(
    "import os\nopen(os.path.join(os.environ['REC'], str(os.getpid())), 'w').write('recorded')\n"
)
env = dict(os.environ, PYTHONPATH=d, REC=out)

weak = []


def audit(event, args):
    """Mark the running test weak when it starts a Python that cannot record."""
    if event == "subprocess.Popen":
        exe, argv = args[0], list(args[1] or [])
        child_env = args[3]
        flags = {a for a in argv[1:] if a.startswith("-") and not a.startswith("--")}
        if "python" in os.path.basename(str(exe or argv[0])) and (
            flags & {"-I", "-E", "-S"} or (child_env is not None and "REC" not in child_env)
        ):
            weak.append(argv)


sys.addaudithook(audit)
for argv in ([sys.executable, "-c", "pass"], [sys.executable, "-I", "-c", "pass"]):
    p = subprocess.Popen(argv, env=env)
    p.wait()
    print(f"{' '.join(argv[1:]):12} child recorded: {os.path.exists(os.path.join(out, str(p.pid)))}")
print("children the audit hook flagged weak:", [a[1:] for a in weak])
