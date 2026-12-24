"""X14 part C: nightly JUnit (classname, name) vs the push-to-main run at the same sha (whose v2
test_cases rows equal its JUnit pairs exactly -- checked by fingerprint in x14.txt), then the RFC's
fallback rules on what is left, then a pattern breakdown.
Usage: python -I x14_name_diff.py <nightly_pairs.tsv> <push_pairs.tsv[,more.tsv]> <out_prefix>
"""
import re, sys
from collections import Counter, defaultdict

nt, pt, outp = sys.argv[1:4]
def load(ps):
    rows = [l.rstrip("\n").split("\t") for p in ps.split(",") for l in open(p)]
    return rows, {(r[0], r[1]) for r in rows}
nrows, N = load(nt)
prows, P = load(pt)
nfile = {(r[0], r[1]): r[2] for r in nrows}
pfile = {(r[0], r[1]): r[2] for r in prows}

def strip_params(n): return n.split("[", 1)[0]
def device_suffix(c): return c[: -len("SPYRE")] + "PRIVATEUSE1" if c.endswith("SPYRE") else c

# Rule (b): classname suffix match (ids with no directory). Index push pairs by (last 2 dotted parts, name).
def tail(c, k): return ".".join(c.split(".")[-k:])
P_by_name = defaultdict(set)
for c, n in P:
    P_by_name[n].add(c)

def rfc_match(c, n, target):
    if (c, n) in target: return "a:exact"
    # (b) classname suffix: some target classname ends with ".<c>" or c ends with ".<target>"
    for tc in P_by_name.get(n, ()):
        if tc.endswith("." + c) or c.endswith("." + tc): return "b:suffix"
    # (c) SPYRE -> PRIVATEUSE1 (either direction)
    for c2 in {device_suffix(c), c.replace("PRIVATEUSE1", "SPYRE")}:
        if (c2, n) in target: return "c:device"
    return ""

res = Counter(); left = []
for c, n in sorted(N):
    m = rfc_match(c, n, P)
    res[m or "unmatched"] += 1
    if not m: left.append((c, n))
only_push = sorted(P - N)

def pattern(c, n, other):
    """Why a nightly pair has no push counterpart."""
    others_same_class = {x for x in other if x[0] == c}
    if not others_same_class:
        mod = c.split(".")[:3]
        if any(x[0].startswith(".".join(mod)) for x in other):
            return "class not in push run (module present)"
        return "module not in push run"
    base = strip_params(n)
    if any(strip_params(x[1]) == base for x in others_same_class):
        return "same test, different params"
    return "test name not in push run (class present)"

pat = Counter(); ex = defaultdict(list)
for c, n in left:
    p = pattern(c, n, P); pat[p] += 1
    if len(ex[p]) < 4: ex[p].append(f"{c} :: {n}  [{nfile[(c, n)]}]")
by_file = Counter(nfile[x] for x in left)
pat2 = Counter(); ex2 = defaultdict(list)
for c, n in only_push:
    p = pattern(c, n, N); pat2[p] += 1
    if len(ex2[p]) < 4: ex2[p].append(f"{c} :: {n}  [{pfile[(c, n)]}]")

# systematic naming forms present in both runs
def forms(S):
    f = Counter()
    for c, n in S:
        if "__oot_wrapper" in c: f["classname has __oot_wrapper"] += 1
        if c.endswith("SPYRE"): f["classname ends SPYRE"] += 1
        if c.endswith("PRIVATEUSE1"): f["classname ends PRIVATEUSE1"] += 1
        if "[" in n: f["name has [params]"] += 1
        if "::" in n: f["name has '::' (in params)"] += 1
        if not c.startswith("tests."): f["classname not under tests."] += 1
        if len(c.split(".")) == 2 or (c.count(".") >= 1 and not c.split(".")[-1][:1].isupper()): f["no class (module-level test)"] += 1
    return f

with open(outp + "_unmatched.tsv", "w") as fh:
    for c, n in left: fh.write(f"{c}\t{n}\t{nfile[(c, n)]}\t{pattern(c, n, P)}\n")
with open(outp + "_push_only.tsv", "w") as fh:
    for c, n in only_push: fh.write(f"{c}\t{n}\t{pfile[(c, n)]}\t{pattern(c, n, N)}\n")

print(f"nightly pairs {len(N)}  push pairs {len(P)}  both {len(N & P)}  nightly-only {len(N - P)}  push-only {len(only_push)}")
print("RFC rules on nightly pairs vs push run:", dict(res))
print("nightly-only patterns:"); [print(f"  {k:45} {v:6}  e.g. {ex[k][0]}") for k, v in pat.most_common()]
print("nightly-only by JUnit file (top 15):"); [print(f"  {f:60} {v}") for f, v in by_file.most_common(15)]
print("push-only patterns:"); [print(f"  {k:45} {v:6}  e.g. {ex2[k][0]}") for k, v in pat2.most_common()]
print("naming forms in nightly:", dict(forms(N)))
print("duplicate (classname,name) rows in nightly XML:", len(nrows) - len(N))
