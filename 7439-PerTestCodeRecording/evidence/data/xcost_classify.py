"""Xcost: what share of torch-spyre PRs (and of their PR CI card time) can a per-test code recording not
speak for, so that a selector that follows the RFC rule "missing evidence means may reach" must run everything?

Method. Each PR's changed files (from xcost_fetch.py: REST pulls/<n>/files, with status and patch) get a
category. File categories reuse classify_commits.py (ci, test_config, build, runner_sh, docs, cxx, py_*), with
these changes: everything under docs/ and tests/docs/ is docs (as CI's detect-doc-only-change); images count as
docs; tests/oot_framework/** is runner even when .py; build_backend.py and _versioning.py are build; non-Python
files under extensions/ are their own reason (extensions_non_py). A PR is
  docs-only   : every file is docs (docs/**, *.md, *.rst, images).
  speakable   : every non-docs file is a modified (not added/deleted/renamed) .py under torch_spyre/ or tests/,
                or a modified C++ file under torch_spyre/csrc whose patch is body-only by the classify_cxx.py
                heuristic (no header, no added function-like definition line).
  unspeakable : anything else; every reason that applies is counted.
Speakable PRs that add a Python def/class whose name is not removed in the same file are reported apart
(new code a recording has never seen).
Card time: xcost_cardtime.sql (ClickHouse prod) gives card-hours per (head_branch, sha) of pull_request runs.
A (branch, sha) goes to the PR whose headRefName is the branch and whose [created, closed] holds its first
start; if 2+ PRs fit, the one whose headRefOid is the sha, else it is counted ambiguous and dropped.
Usage: python3 xcost_classify.py <scratch>     (reads <scratch>/prs_all.json, files/, ch_pr_runs.json if present)
"""
import collections, json, re, sys

scratch = sys.argv[1]
prs = {p["number"]: p for p in json.load(open(f"{scratch}/prs_all.json"))}

CXX = re.compile(r"\.(c|cc|cpp|cxx|h|hh|hpp|cu)$")
IMG = (".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp")
# classify_cxx.py's FN, with one fix: there "\s*" can backtrack so the keyword lookahead sees " for" and
# indented "for (...) {" / "if (...) {" lines count as new functions. Here the lookahead follows all whitespace.
FN = re.compile(r"^\+[ \t]*(?![ \t])(?!(?:if|for|while|switch|return|else|do|catch)\b)[\w:<>,*&~\s]+\b[\w:~]+\s*\([^;]*\)\s*(const)?\s*(noexcept)?\s*(override)?\s*\{?\s*$")
PYDEF = re.compile(r"^([+-])\s*(?:async\s+)?(def|class)\s+(\w+)")


def cls(f):  # classify_commits.py's cls, with the changes in the docstring
    if f.startswith(("docs/", "tests/docs/")): return "docs"
    if f.startswith("tests/oot_framework/"): return "runner_sh"
    if f in ("build_backend.py", "_versioning.py"): return "build"
    if f.startswith("torch_spyre/csrc/") and CXX.search(f): return "cxx"
    if CXX.search(f): return "cxx_other"
    if f in ("setup.py",): return "build"
    if f.endswith(".py"):
        if f.startswith("torch_spyre/"): return "py_product"
        if f.startswith("tests/"): return "py_tests"
        if f.startswith("extensions/"): return "py_ext"
        if f.startswith(".github/"): return "ci"
        return "py_other"
    if f.startswith(".github/"): return "ci"
    if f.startswith("tests/configs/") or (f.startswith("tests/") and f.endswith((".yaml", ".yml"))): return "test_config"
    if f.endswith(".sh"): return "runner_sh"
    if f.endswith((".md", ".rst")) or f.lower().endswith(IMG): return "docs"
    if f in ("Makefile", "pyproject.toml", "uv.lock", "requirements.txt") or f.endswith(("CMakeLists.txt", ".toml", ".lock", ".cfg", ".mk", ".cmake")) or f.startswith(("requirements", "mk/")): return "build"
    if f.startswith("extensions/"): return "ext_other"
    return "other"


REASON = {"ci": "ci", "test_config": "test_config", "build": "build", "runner_sh": "runner",
          "cxx_other": "cxx_outside_csrc", "other": "other_non_py", "py_ext": "py_extensions", "ext_other": "extensions_non_py", "py_other": "py_elsewhere"}


def cxx_body_only(f):
    if f["filename"].endswith((".h", ".hh", ".hpp")): return False
    if f.get("patch") is None: return False  # patch too large for the API: cannot check
    return not any(l.startswith("+") and FN.match(l) for l in f["patch"].splitlines())


def new_py_defs(f):
    added, removed = set(), set()
    for l in (f.get("patch") or "").splitlines():
        m = PYDEF.match(l)
        if m: (added if m.group(1) == "+" else removed).add(m.group(3))
    return sorted(added - removed)


def classify(files):
    reasons, newdefs, other_ex = set(), [], []
    nondoc = [f for f in files if cls(f["filename"]) != "docs"]
    if files and not nondoc:
        return "docs_only", reasons, newdefs, other_ex
    if not files:
        return "empty", reasons, newdefs, other_ex
    for f in nondoc:
        c = cls(f["filename"])
        if f["status"] != "modified":
            r = {"added": "file_added", "removed": "file_deleted", "renamed": "file_renamed"}.get(f["status"], "file_" + f["status"])
            reasons.add(r)
            if r == "file_added": reasons.add("file_added:" + ("test_py" if c == "py_tests" else "product_py" if c == "py_product" else "other"))
        if c in REASON:
            reasons.add(REASON[c])
            if c in ("other", "ext_other"): other_ex.append(f["filename"])
        elif c == "cxx":
            if not cxx_body_only(f): reasons.add("cxx_beyond_bodies")
        elif c in ("py_product", "py_tests"):
            newdefs += [(c, d) for d in new_py_defs(f)]
    return ("unspeakable" if reasons else "speakable"), reasons, newdefs, other_ex


res = {}
for n in prs:
    try:
        files = json.load(open(f"{scratch}/files/{n}.json"))
    except FileNotFoundError:
        continue
    res[n] = classify(files) + (files,)

card, extra = collections.Counter(), collections.Counter()
try:
    ch = json.loads(json.load(open(f"{scratch}/ch_pr_runs.json"))["result"])["rows"]
except FileNotFoundError:
    ch = []
bybr = collections.defaultdict(list)
for n, p in prs.items():
    bybr[p["headRefName"]].append(n)
for br, sha, t, h, jh, runs in ch:
    t = t[:19].replace(" ", "T")
    fit = [n for n in bybr.get(br, []) if prs[n]["createdAt"][:19] <= t <= (prs[n]["closedAt"] or "9")[:19]]
    if len(fit) > 1:
        fit = [n for n in fit if prs[n]["headRefOid"] == sha] or fit
    extra["total"] += h
    if len(fit) == 1 and fit[0] in res: card[fit[0]] += h; extra["matched"] += h
    elif len(fit) == 1: extra["matched_no_files"] += h
    elif fit: extra["ambiguous"] += h
    else: extra["unmatched"] += h


def table(title, pick, weight):
    tot = sum(weight(n) for n in res if pick(n))
    if not tot: return
    cats, reas, only = collections.Counter(), collections.Counter(), collections.Counter()
    for n in res:
        if not pick(n): continue
        c, r, nd, _, _ = res[n]
        w = weight(n)
        cats[c] += w
        if c == "speakable" and nd: cats["speakable_with_new_defs"] += w
        if c == "speakable" and any(k == "py_product" for k, _ in nd): cats["speakable_new_product_defs"] += w
        for x in r: reas[x] += w
        core = {x for x in r if not x.startswith("file_added:")}
        if len(core) == 1: only[next(iter(core))] += w
    print(f"\n== {title}: total {tot:.1f}")
    for c in ("docs_only", "speakable", "speakable_with_new_defs", "speakable_new_product_defs", "unspeakable", "empty"):
        print(f"  {c:26s} {cats[c]:9.1f} {cats[c]/tot:6.1%}")
    print("  unspeakable reasons (a PR counts under every reason; 'sole' = the only reason):")
    for x, v in reas.most_common():
        print(f"    {x:22s} {v:9.1f} {v/tot:6.1%}   sole {only[x]:8.1f} {only[x]/tot:6.1%}")
    e = sum(weight(n) for n in res if pick(n) and res[n][0] == "unspeakable" and res[n][1] - {"file_added", "file_added:other", "file_deleted", "file_renamed"} <= {"py_extensions", "extensions_non_py"})
    print(f"  of unspeakable: every non-docs file under extensions/ (plus added/deleted there): {e:.1f} {e/tot:.1%}")
    # sensitivity: Python anywhere in the checkout (git root = RFC default root) counted as speakable
    soft = {"py_extensions", "py_elsewhere"}
    s = sum(weight(n) for n in res if pick(n) and res[n][0] == "unspeakable" and res[n][1] <= soft)
    print(f"  sensitivity: unspeakable only through py_extensions/py_elsewhere: {s:.1f} {s/tot:.1%}")
    s = sum(weight(n) for n in res if pick(n) and res[n][0] == "unspeakable" and res[n][1] <= {"file_added", "file_added:test_py"})
    print(f"  sensitivity: unspeakable only through added test .py files: {s:.1f} {s/tot:.1%}")


merged = lambda n: prs[n]["state"] == "MERGED"
allp = lambda n: True
print(f"PRs with files: {len(res)} of {len(prs)} listed (created 2026-09-01..2026-12-24, open on/after 2026-10-05)")
print("states:", dict(collections.Counter(prs[n]["state"] for n in res)))
table("merged PRs, count", merged, lambda n: 1)
table("all PRs, count", allp, lambda n: 1)
if card:
    ran = lambda n: card[n] > 0
    print(f"\nPRs with matched PR-trigger card time: {sum(1 for n in res if card[n] > 0)}")
    for k, h in extra.items(): print(f"  pull_request card-h {k}: {h:.1f} ({h/extra['total']:.1%})")
    table("PRs that ran card CI, count", ran, lambda n: 1)
    table("merged PRs that ran card CI, count", lambda n: ran(n) and merged(n), lambda n: 1)
    table("pull_request card-hours, all PRs", ran, lambda n: card[n])
    table("pull_request card-hours, merged PRs", lambda n: ran(n) and merged(n), lambda n: card[n])
    d = [n for n in res if res[n][0] == "docs_only" and card[n] > 0]
    print(f"\ndocs-only PRs (this definition) with PR card time: {len(d)}, {sum(card[n] for n in d):.1f} card-h")

ex = collections.Counter(x.rsplit(".", 1)[-1] if "." in x.rsplit("/", 1)[-1] else x.rsplit("/", 1)[-1] for n in res for x in res[n][3])
print("\nother_non_py + extensions_non_py file kinds:", ex.most_common(15))
print("py_elsewhere dirs:", collections.Counter(f["filename"].split("/")[0] for n in res for f in res[n][4] if cls(f["filename"]) == "py_other").most_common(10))
sp = [n for n in res if res[n][0] == "speakable"]
print(f"speakable PRs: {len(sp)}; touching csrc: {sum(1 for n in sp if any(cls(f['filename'])=='cxx' for f in res[n][4]))}; "
      f"tests-only: {sum(1 for n in sp if all(cls(f['filename']) in ('py_tests','docs') for f in res[n][4]))}")
print("\nexamples (number state category reasons newdefs[:3] files[:4]):")
for c in ("speakable", "unspeakable", "docs_only"):
    for n in sorted(n for n in res if res[n][0] == c)[-4:]:
        r = res[n]
        print(f"  #{n} {prs[n]['state']} {c} {sorted(r[1])} {[d for _, d in r[2]][:3]} {[f['filename'] for f in r[4]][:4]} :: {prs[n]['title'][:70]}")
if card:
    print("\nlargest merged PR by card-h per sole reason / category:")
    seen = set()
    for n in sorted((n for n in res if merged(n)), key=lambda n: -card[n]):
        c, r = res[n][0], {x for x in res[n][1] if not x.startswith("file_added:")}
        key = c if c != "unspeakable" else (next(iter(r)) if len(r) == 1 else None)
        if c == "speakable" and any(k == "py_product" for k, _ in res[n][2]): key = "speakable_new_product_defs"
        if key and key not in seen:
            seen.add(key)
            print(f"  {key}: #{n} {card[n]:.1f} card-h {sorted(res[n][1])} {[f['filename'] + ':' + f['status'][0] for f in res[n][4]][:5]} :: {prs[n]['title'][:60]}")
