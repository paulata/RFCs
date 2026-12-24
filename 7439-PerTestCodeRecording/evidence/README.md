# Evidence for the review of RFC 7439 (per-test code recording)

Every script here uses only public code and public CI data. Each one answers one review point.
Outputs are copied verbatim from `out/toys.txt` and `out/data.txt`.

**Environment.** Toys: CPython 3.12.13 on macOS (arm64), pytest 9.2.0, CPU torch 2.16.0 (for
`dynamo_inline.py` only). Data scripts: torch-spyre `main` at 138377ae (2026-12-24); tests-nightly run
50951408824 (2026-12-22). Nothing here needs a Spyre card.

**Run.** `python3.12 toys/<name>.py [arg]`; `python3 data/<name>.py <torch-spyre checkout>`.
`count_junit.py` reads the nightly's JUnit artifacts (`gh run download 50951408824 -R torch-spyre/torch-spyre`);
`fixed_cost.py` reads `inputs/nightly-50951408824-jobs.tsv`, the run's job list from the GitHub API.

## Toys: recorder mechanics

Each toy reproduces the RFC's recorder logic (`sys.monitoring`, `PY_START` returning `DISABLE`, re-arm per
context) in a few lines, then shows one behaviour. In each toy the in-root functions are named `root_*`.

| Toy | Review point | Command | Result |
|---|---|---|---|
| `fork.py` | 1.2.1: a fork child records nothing the parent already ran | `fork.py norearm`, `fork.py rearm` | As RFC: child saw `[]`. With `restart_events()` in the child: `['root_shared']` |
| `osexit.py` | 1.2.2: a plain fork child that calls `os._exit` writes no record | `osexit.py`, `osexit.py wrap` | As RFC: record written False. With `os._exit` wrapped: True |
| `resume.py` | 1.2.4: a generator resumed in a later context is missed | `resume.py`, `resume.py 3` (PY_START\|PY_RESUME) | PY_START: context 2 `[]`. With PY_RESUME: `['root_gen']` |
| `dynamo_inline.py` | 1.2.5: code `torch.compile` inlines never fires PY_START | `dynamo_inline.py`, `dynamo_inline.py hook` | Eager: `root_f, root_helper`. Compiled, 1st and 2nd call: `root_f` only. With a hook on Dynamo's `InstructionTranslatorBase.run`: 1st call sees `root_helper`; 2nd call (cached graph) still does not |
| `order.py` | 1.2.6: code behind a cache is credited only to the first test | `order.py` | Forward: `test_b: []`. Reverse: `test_a: []` |
| `weak_child.py` | 1.2.7: a child started with `-I` skips the recorder; an audit hook sees it | `weak_child.py` | `-c pass`: recorded True. `-I -c pass`: recorded False. Audit hook flagged `['-I', '-c', 'pass']` |
| `fault.py` | 1.1.7: try/except does not cover a native crash in the recorder | `fault.py` | No recorder: exit 0, 2 passed. Callback raises (caught): exit 0, 2 passed. Callback segfaults: exit -11, run ends after the first test |
| `rearm.py` | Local re-arm is correct | `rearm.py local`, `rearm.py restart` | Same sets in all 3 contexts. Out-of-root FIRST callbacks: local 2, restart 6 |
| `rearm_cost.py` | Local re-arm is cheap | `rearm_cost.py {local,restart} {10000,50000} 1000` | Per context, minus unmonitored: local +0.16 ms (10k out-of-root) and +0.20 ms (50k); restart +0.89 ms and +3.61 ms |

## Data: torch-spyre code and CI

| Script | Review point | Result |
|---|---|---|
| `data/classify_commits.py` | 1.4: share of commits the recording cannot speak for | 1,146 commits on `main` since 2026-09-21. 372 (32.5%) touch CI, build, the runner script or test configs; 242 (21.1%) touch test configs. 123 (10.7%) touch no Python or C++ at all |
| `data/classify_cxx.py` | 1.2.10: what C++ commits change (heuristic over `-U0` diffs) | 113 commits touch `torch_spyre/csrc`. 66 (58%) change a header (52), add a function-like definition (36) or add a file (3). 47 (42%) change existing bodies only |
| `data/import_closure.py` | 1.4: how far a plain import graph reaches | `import torch` loads `torch_spyre` through its `torch.backends` entry point. Following module-level imports from it reaches at least 79 of 148 `torch_spyre` modules (static lower bound) |
| `data/leg_cost.py` | 1.6: CI runs a config whole, so per-test selection saves little card time | From `.github/test_timings.json` (275 configs, 29,018 cases). Keeping 5% of tests at random runs 69% of configs and 93% of config minutes; 10% runs 97% of minutes. Random selection is the worst case; real selections cluster |
| `data/count_junit.py` | 1.3.3: share of nightly test cases not passed | 36,824 test cases: 1,625 skipped, 32 failed: 1,657 (4.5%) not passed |
| `data/fixed_cost.py` (input `inputs/nightly-50951408824-jobs.tsv`) | 1.1.5: fixed cost per leg against a 5% gate | 140 card jobs in nightly 50951408824, median 334 s. A 10 s fixed cost exceeds 5% on 48 of them; 20 s on 80. 10 s is 2.6% of total card-job time |

## Limits

- The toys show that a behaviour exists. They do not measure how often it matters on real torch-spyre tests;
  experiments X2, X5 and X6 in the review do that.
- `classify_cxx.py` is a regex heuristic. It can count a multi-line call as a new function, and misses multi-line signatures. (An earlier version also counted indented `if (...) {` lines as new functions: 87 of 113 instead of 66.)
- `import_closure.py` is a lower bound: it does not follow imports inside functions that run at import time
  (other than the `_autoload` chain).
- `leg_cost.py` assumes 1 card per config and independent selection.
