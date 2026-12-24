"""X14 part A: which tests/configs the nightly runs, vs the push-to-main workflows, vs all.

Runs the repo's own matrix generator (tests/oot_framework/utils/filter_configs.py) with the
arguments _test_matrix.yaml's generate_matrix job passes, and reads the static suite lists
(test_multi_spyre, model_ops, upstream-beta) from the workflow YAML.
Usage: python x14_configs.py <torch-spyre clone> <out.json>
"""
import json, re, subprocess, sys
from collections import Counter
from pathlib import Path

import yaml

repo = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
G = repo / ".github"
DEDICATED = "distributed_tests model_ops_tests upstream_tests upstream_tests_beta".split()


def gen(config_dir, test_type):
    cmd = [sys.executable, "tests/oot_framework/utils/filter_configs.py",
           "--config-dir", config_dir, "--test-type", test_type,
           "--runner-map", ".github/runner_overrides.yaml", "--flags-map", ".github/suite_test_flags.yaml",
           "--layout-policy", ".github/test_layout_policy.json", "--timings", ".github/test_timings.json",
           "--format", "matrix-json"]
    m = json.loads(subprocess.run(cmd, cwd=repo, check=True, capture_output=True, text=True).stdout)
    root = config_dir.removeprefix("tests/configs").strip("/")
    cfgs = []
    for s in m["suite"]:
        for c in (s.get("configs") or s["config"]).split():
            cfgs.append(f"{root}/{c}" if root else c)
    return m["suite"], cfgs


def static_list(wf, job_key):
    """config: entries under one job's strategy.matrix.suite in a workflow file."""
    doc = yaml.safe_load((G / "workflows" / wf).read_text())
    suite = doc["jobs"][job_key]["strategy"]["matrix"]["suite"]
    return [s["config"] for s in suite]


all_cfgs = sorted(str(p.relative_to(repo / "tests/configs")) for p in (repo / "tests/configs").rglob("*.yaml"))

# --- nightly (runtests_nightly.yaml): run-tests = default test_type regression, config_dir '' ->
#     torch_spyre_tests only; test_multi_spyre fires for regression; model-ops call = capability ->
#     static model_ops job list.
n_suites, n_ts = gen("tests/configs/torch_spyre_tests", "regression")
mspyre = static_list("_test_matrix.yaml", "test_multi_spyre")
mops = ["model_ops_tests/" + c for c in static_list("_test_matrix.yaml", "model_ops")]
nightly = sorted(set(n_ts) | set(mspyre) | set(mops))

# --- push to main: tests (trunk, whole tree minus dedicated dirs) + test_multi_spyre (trunk)
#     + model-ops-tests (trunk, config_dir model_ops_tests) + upstream-pytorch-tests (trunk,
#     config_dir upstream_tests) + upstream-pytorch-tests-beta (static list).
_, p_tr = gen("tests/configs", "trunk")
p_tr = [c for c in p_tr if c.split("/")[0] not in DEDICATED]
_, p_mo = gen("tests/configs", "trunk"); p_mo = [c for c in p_mo if c.startswith("model_ops_tests/")]
_, p_up = gen("tests/configs", "trunk"); p_up = [c for c in p_up if c.startswith("upstream_tests/")]
beta = ["upstream_tests_beta/" + c for c in static_list("_upstream_tests_beta_matrix.yaml",
        next(k for k in yaml.safe_load((G / "workflows/_upstream_tests_beta_matrix.yaml").read_text())["jobs"]
             if "strategy" in yaml.safe_load((G / "workflows/_upstream_tests_beta_matrix.yaml").read_text())["jobs"][k]))]
push = sorted(set(p_tr) | set(mspyre) | set(p_mo) | set(p_up) | set(beta))
# regression-labelled configs outside torch_spyre_tests (would be in a whole-tree regression scan)
_, r_all = gen("tests/configs", "regression")

def d(c):
    return c.split("/")[0] if "/" in c else "(top)"

rows = []
for top in sorted({d(c) for c in all_cfgs}):
    a = [c for c in all_cfgs if d(c) == top]
    rows.append({"dir": top, "total": len(a),
                 "nightly": sum(c in nightly for c in a),
                 "push_main": sum(c in push for c in a),
                 "push_not_nightly": sum(c in push and c not in nightly for c in a),
                 "neither": sum(c not in push and c not in nightly for c in a),
                 "regression_label": sum(c in r_all for c in a)})
missing = sorted(set(nightly) - set(all_cfgs))
res = {"repo_head": subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
       "nightly_matrix_jobs": len(n_suites), "rows": rows,
       "nightly_configs": nightly, "push_configs": push,
       "push_not_nightly": sorted(set(push) - set(nightly)),
       "neither": sorted(set(all_cfgs) - set(push) - set(nightly)),
       "listed_but_missing_file": missing,
       "nightly_bucket_report_to_configs": {s["report"]: s.get("configs", s["config"]).split() for s in n_suites if "report" in s},
       "all_configs": all_cfgs}
out.write_text(json.dumps(res, indent=1))
print(f"repo HEAD {res['repo_head'][:8]}; nightly matrix jobs (torch_spyre_tests, regression): {len(n_suites)}")
print(f"{'dir':22} {'total':>5} {'nightly':>7} {'push':>5} {'push-only':>9} {'neither':>7} {'regr-label':>10}")
for r in rows:
    print(f"{r['dir']:22} {r['total']:5} {r['nightly']:7} {r['push_main']:5} {r['push_not_nightly']:9} {r['neither']:7} {r['regression_label']:10}")
t = {k: sum(r[k] for r in rows) for k in rows[0] if k != "dir"}
print(f"{'TOTAL':22} {t['total']:5} {t['nightly']:7} {t['push_main']:5} {t['push_not_nightly']:9} {t['neither']:7} {t['regression_label']:10}")
print("listed in a workflow but no file:", missing)
print("torch_spyre_tests configs run on push but not nightly:", [c for c in res['push_not_nightly'] if c.startswith('torch_spyre_tests')])
print("torch_spyre_tests configs in neither:", [c for c in res['neither'] if c.startswith('torch_spyre_tests')])
