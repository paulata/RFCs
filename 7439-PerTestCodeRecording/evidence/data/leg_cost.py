"""1.6. CI runs a leg (a test config) whole, so a per-test selection saves far less card time than test counts.

For a selection that keeps each test with probability p (independently), a config runs if any of its tests
is kept. Expected share of configs run and of config minutes, from .github/test_timings.json
(per config: median minutes, number of cases). Independent selection is the worst case for legs; real
selections cluster within files and save more. Usage: python3 leg_cost.py <torch-spyre checkout>
"""

import json
import pathlib
import sys

t = json.loads((pathlib.Path(sys.argv[1]) / ".github/test_timings.json").read_text())
cfg = [(v["p50_min"], v["cases"]) for v in t["configs"].values() if v.get("cases")]
tests = sum(n for _, n in cfg)
mins = sum(m for m, _ in cfg)
print(f"{len(cfg)} configs, {tests} cases, {mins:.0f} min (generated {t['generated_at']})")
print("tests kept | configs run | config minutes run")
for p in (0.01, 0.05, 0.10, 0.25, 0.50):
    run = [1 - (1 - p) ** n for _, n in cfg]
    print(f"{p:10.0%} | {sum(run) / len(cfg):11.0%} | {sum(m * r for (m, _), r in zip(cfg, run)) / mins:17.0%}")
