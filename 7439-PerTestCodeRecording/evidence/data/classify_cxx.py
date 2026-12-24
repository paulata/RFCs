"""R7. What do torch_spyre/csrc commits change? Heuristic, from diffs.

header : touches a .h/.hpp under csrc
new_file / deleted_file : adds or removes a csrc file
new_fn : adds a line that looks like a function definition start (returns-type name(...) {  or  ) {)
body_only : none of the above (every change inside existing function bodies, per this heuristic)
Usage: python3 classify_cxx.py <repo> [since]
"""

import collections
import re
import subprocess
import sys

repo = sys.argv[1]
since = sys.argv[2] if len(sys.argv) > 2 else "2026-09-21"
log = subprocess.run(
    ["git", "-C", repo, "log", "--first-parent", f"--since={since}", "-p", "-U0", "--format=@@C %h %s",
     "origin/main", "--", "torch_spyre/csrc"],
    capture_output=True, text=True, check=True,
).stdout

FN = re.compile(r"^\+\s*(?=\S)(?!(?:if|for|while|switch|return|else|do)\b)[\w:<>,*&~\s]+\b[\w:~]+\s*\([^;]*\)\s*(const)?\s*(noexcept)?\s*(override)?\s*\{?\s*$")
commits = []
cur = None
for line in log.splitlines():
    if line.startswith("@@C "):
        cur = {"id": line[4:], "files": set(), "header": False, "new_file": False, "deleted_file": False,
               "new_fn": False}
        commits.append(cur)
    elif cur is None:
        continue
    elif line.startswith("diff --git"):
        path = line.split(" b/")[-1]
        cur["files"].add(path)
        if path.endswith((".h", ".hpp")):
            cur["header"] = True
    elif line.startswith("new file mode"):
        cur["new_file"] = True
    elif line.startswith("deleted file mode"):
        cur["deleted_file"] = True
    elif line.startswith("+") and not line.startswith("+++") and FN.match(line):
        cur["new_fn"] = True

kinds = collections.Counter()
for c in commits:
    tags = [k for k in ("header", "new_file", "deleted_file", "new_fn") if c[k]]
    kinds["body_only" if not tags else "more_than_bodies"] += 1
    for t in tags:
        kinds[t] += 1
print(f"{len(commits)} commits touching torch_spyre/csrc since {since}")
for k, v in kinds.most_common():
    print(f"  {k}: {v}")
