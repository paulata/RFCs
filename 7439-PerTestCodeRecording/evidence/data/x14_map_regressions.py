"""X14 part B: map each regression group (sha, JUnit source file) to its tests/configs file and
say whether the nightly runs that config -- at HEAD (x14_configs.py output) and at the regression
commit itself (labels / static lists read with `git show <sha>:<path>`).
Usage: python x14_map_regressions.py <repo> <configs.json> <regr_groups.tsv>
"""
import csv, json, re, subprocess, sys
from collections import defaultdict

import yaml

repo, cj, tsv = sys.argv[1:4]
C = json.load(open(cj))
by_stem = defaultdict(list)
for c in C["all_configs"]:
    by_stem[c.rsplit("/", 1)[-1].removesuffix(".yaml")].append(c)
nightly = set(C["nightly_configs"])


def show(sha, path):
    r = subprocess.run(["git", "-C", repo, "show", f"{sha}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def nightly_at(sha, cfg):
    """Nightly membership at commit `sha` by the same rules as x14_configs.py (labels + static lists)."""
    top = cfg.split("/")[0]
    if top == "torch_spyre_tests":
        t = show(sha, f"tests/configs/{cfg}")
        if t is None:
            return "absent"
        labels = (yaml.safe_load(t) or {}).get("test_suite_config", {}).get("labels", []) or []
        return "yes" if "regression" in labels else f"no (labels {labels})"
    wf = show(sha, ".github/workflows/_test_matrix.yaml") or ""
    if top == "distributed_tests":
        return "yes" if f"config: {cfg}" in wf else "no"
    if top == "model_ops_tests":
        night = show(sha, ".github/workflows/runtests_nightly.yaml") or ""
        listed = f"config: {cfg.split('/', 1)[1]}" in wf
        if "capability" in night and listed:
            return "yes"
        return "no (nightly has no model-ops call at this sha)" if "capability" not in night else "no"
    return "no (directory never in the nightly)"


rows = list(csv.DictReader(open(tsv), delimiter="\t"))
full = {}
for r in rows:
    sha = r["sha8"]
    full_sha = subprocess.run(["git", "-C", repo, "rev-parse", sha], capture_output=True, text=True).stdout.strip() or sha
    stem = r["src"].removesuffix(".xml")
    cands = by_stem.get(stem, [])
    if not cands:  # config gone at HEAD: find it in the tree at the regression commit
        ls = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", full_sha, "tests/configs"],
                            capture_output=True, text=True).stdout.split()
        cands = [x.removeprefix("tests/configs/") for x in ls if x.endswith(f"/{stem}.yaml")]
    if len(cands) > 1:  # same stem in two dirs: the workflow that ran it decides
        want = "upstream_tests/" if r["wf"].startswith("upstream_tests") else None
        cands = [c for c in cands if (c.startswith(want) if want else not c.startswith("upstream_tests/"))]
    cfg = cands[0] if len(cands) == 1 else (";".join(cands) or "?")
    r["config"] = cfg
    r["nightly_head"] = "yes" if cfg in nightly else "no"
    r["nightly_at_sha"] = nightly_at(full_sha, cfg) if cfg != "?" and ";" not in cfg else "?"
    r["kind"] = ("infra" if r["infra"].startswith("infra:") else
                 "ambiguous" if r["infra"].startswith("infra?") else
                 "recurring" if r["recur"] == "1" else "new")

print(f"{'sha8':9}{'date':11}{'kind':10}{'n':>4}  {'config':72}{'nightly@HEAD':13}{'nightly@sha'}")
for r in rows:
    print(f"{r['sha8']:9}{r['date']:11}{r['kind']:10}{r['n']:>4}  {r['config']:72}{r['nightly_head']:13}{r['nightly_at_sha']}")

print("\nSummary (tests = (test, commit) pairs; events = (commit, config) groups)")
for kinds, label in [(("new",), "real, first failure"), (("new", "recurring"), "real incl. recurring"),
                     (("ambiguous",), "xdist worker crash"), (("infra",), "infra (excluded)")]:
    sel = [r for r in rows if r["kind"] in kinds]
    out = [r for r in sel if r["nightly_at_sha"] != "yes"]
    out_h = [r for r in sel if r["nightly_head"] != "yes"]
    t = lambda xs: sum(int(x["n"]) for x in xs)
    print(f"  {label:24} tests {t(sel):4} events {len(sel):3} | outside nightly @sha: tests {t(out):3} events {len(out):2}"
          f" | @HEAD: tests {t(out_h):3} events {len(out_h):2}")
print("  all rows with prev=pass:", sum(int(r["n"]) for r in rows))
