# Xcost: PRs a per-test recording cannot speak for

## Question

For real torch-spyre PRs, what share can a per-test code recording not speak for? For those, a selector that
follows the RFC rule "missing evidence means may reach" must run everything. Shares of PRs and of PR CI card time.

## Data

- PRs: torch-spyre/torch-spyre, created 2026-09-01..2026-12-24 and open on or after 2026-10-05: 1,521 PRs
  (1,013 merged, 281 closed, 227 open). Changed files with status and patch from REST `pulls/<n>/files`. [M]
- Card time: ClickHouse prod `spyre_v2.pipeline_runs`, `gha-job` rows of `pull_request` runs since 2026-10-05.
  Card-hours = job duration x cards; cards from the runner label `spyre_pf_x0/x1/x2` (no label = 0). [M]
  - These rows carry `pr_number = 0`. A run is matched to a PR by `head_branch` = PR `headRefName` and start
    time within the PR's open window; ties broken by head sha. [M]
  - 123,478 card-h in all; 120,120 (97.3%) matched, 3,224 (2.6%) unmatched, 134 (0.1%) ambiguous. [M]
- Not counted: merge-queue runs (1,891 card-h) and `workflow_dispatch` integration runs tagged with a PR number
  (8,493 card-h). [M]
- torch-spyre `main` at 138377ae for the CI doc filter and the C++ check. [V]

## Definitions as applied

File categories are those of `data/classify_commits.py`, with these changes:
- `docs/**` and `tests/docs/**` are docs, as in CI's `detect-doc-only-change`. Images are docs.
- `tests/oot_framework/**` is runner even when `.py`.
- `build_backend.py`, `_versioning.py` and `mk/**` are build.
- Non-Python files under `extensions/` get their own reason.

PR classes:
- **docs-only**: every file is docs.
- **speakable**: every non-docs file is a modified `.py` under `torch_spyre/` or `tests/`, or a modified
  `torch_spyre/csrc` C++ file that is body-only. Body-only means no header and no added line that looks like a
  function definition.
- **unspeakable**: anything else. Every reason that applies is counted.

Within speakable, PRs that add a Python `def`/`class` whose name is not removed in the same file are reported
apart. `new product defs` means such a name under `torch_spyre/`; new test functions alone do not count.

`extensions/**` Python: counted as unspeakable (`py_extensions`), to follow the brief's root list. The RFC's
default roots include the git root, so a recording would see these files. No torch-spyre test runs them, so the
recording would answer "no test reaches". The sensitivity row below counts them as speakable. [V: RFC
`default_roots`; I: no test runs them]

C++ heuristic: the function-definition regex is that of `classify_cxx.py` with one fix. There, `\s*` backtracks,
so an indented `for (...) {` or `if (...) {` line counts as a new function. With the fix, the R7 numbers on
`main` since 2026-09-21 change from 87/113 to 66/113 commits beyond bodies, and from 26 to 47 body-only. [M]

## Results

Shares by class. [M]

| Class | Merged PRs (1,013) | All PRs (1,521) | PR card-h, merged (82,677) | PR card-h, all (120,120) |
|---|---|---|---|---|
| docs-only | 2.0% | 1.8% | 0.1% | 0.1% |
| speakable | 50.8% | 47.7% | 45.0% | 45.4% |
|   of which new product defs | 22.5% | 22.6% | 25.3% | 23.4% |
| **unspeakable** | **47.2%** | **50.0%** | **54.9%** | **54.4%** |
| unspeakable + speakable with new product defs | 69.7% | 72.6% | 80.2% | 77.8% |

All PRs also include 7 with no files (0.5%). [M]

Unspeakable by reason. "Any" counts every PR with that reason; "sole" counts PRs where it is the only reason.
`file_added` sub-kinds are not counted as reasons of their own for "sole". [M]

| Reason | Merged PRs, any | Merged PRs, sole | Card-h all PRs, any | Card-h all PRs, sole |
|---|---|---|---|---|
| file added | 22.9% | 1.2% | 30.3% | 1.9% |
|   added test `.py` | 11.8% | | 19.5% | |
|   added product `.py` | 3.8% | | 10.4% | |
|   added other (configs, extensions, ...) | 19.9% | | 24.3% | |
| test config (`tests/configs/**`, test YAML) | 20.7% | 7.3% | 35.2% | 11.1% |
| `extensions/**` Python | 11.6% | 1.8% | 7.7% | 0.6% |
| CI (`.github/**`) | 8.8% | 3.9% | 5.4% | 1.5% |
| `extensions/**` non-Python | 7.9% | 0.5% | 5.5% | 0.0% |
| C++ beyond bodies (csrc) | 5.8% | 3.3% | 10.1% | 3.7% |
| other non-Python (`.pyi`, `.mlir`, `.bin`, CODEOWNERS, ...) | 3.8% | 1.0% | 4.8% | 0.1% |
| Python elsewhere (`tools/`, `benchmarks/`) | 3.0% | 0.6% | 5.8% | 0.6% |
| build | 2.6% | 0.3% | 2.8% | 0.7% |
| runner (`*.sh`, `tests/oot_framework/**`) | 2.1% | 0.8% | 2.1% | 0.5% |
| file deleted | 1.5% | 0.3% | 3.7% | 0.1% |
| file renamed | 0.8% | 0.0% | 3.7% | 0.3% |
| C++ outside csrc | 0.4% | 0.2% | 0.4% | 0.2% |

Sensitivity. [M]
- All non-docs files under `extensions/`: 8.9% of merged PRs, 5.4% of card-h.
- Unspeakable only through `extensions/` or other Python in the checkout: 2.5% of merged PRs, 1.2% of card-h.
  Counting that Python as speakable lowers unspeakable by at most this much.
- Unspeakable only through added test `.py` files: 0.4% of merged PRs, 0.4% of card-h.
- Four PRs are docs-only by this definition and still ran card CI (85 card-h). CI's doc filter is narrower:
  `.claude/**/*.md`, for example, triggers tests. [M]

## Examples (merged, the largest PR card time for each class or sole reason) [M]

- Speakable: #5701 (983 card-h). Modifies `tests/inductor/*.py`, `torch_spyre/_inductor/codegen/superdsc.py` and
  `pass_utils.py`, plus one doc.
- Speakable, new product defs: #5689 (823 card-h). Modifies `torch_spyre/_inductor/insert_restickify.py` and adds
  functions to it. The recording has never seen those functions.
- Test config, sole reason: #5804 (721 card-h). Modifies one leg config,
  `tests/configs/.../test_inductor_ops_misc_shape_a_config.yaml`, and test `.py` files.
- C++ beyond bodies, sole reason: #5511 (549 card-h). Adds functions to `torch_spyre/csrc/perm_layout_native.cpp`.
- Build, sole reason: #5712 (689 card-h). Changes only `pyproject.toml`, `requirements/dev.txt` and `uv.lock`.
  No Python or C++ changes, yet the full matrix ran.

## Limits

- File-level and syntactic only. A speakable PR is one the recording *can* answer for. It is not one the answer
  is right for: there may be stale records, inlined code, or caches, as in the other review points. [I]
- "Unspeakable" means "run everything" only under the RFC rule. Some reasons have a cheaper answer outside
  the recording. A test-config change names its own leg. An added test file names its own tests. A selector with
  such rules would run less than everything. [I]
- The C++ check is a regex over `-U0`-style API patches. It has false positives (for example a lambda passed to a
  call), and it misses multi-line signatures. If the API omits a patch because it is too large, the file counts
  as beyond bodies. [M]
- The new-def check matches names. A moved or renamed function counts as new, and a changed signature does not. [M]
- Card time covers only `pull_request` runs (about 60% of torch-spyre card time since 2026-10-05). Fork PRs and
  bot runs dispatched through `workflow_dispatch` are not matched. PRs created before 2026-09-01 are not in the
  list, which leaves the 2.6% unmatched. [M]
- Card time per PR depends on push count. A few long-lived PRs weigh heavily: #5701 alone has 29 runs. [M]
- Shares of PRs and of card time are weighted differently. Card time is the closer proxy for what selection
  could save. [I]

## Files

- `data/xcost_fetch.py`: PR list and changed files (cached in `tmp-xcost/`).
- `data/xcost_cardtime.sql`: card-h per (branch, sha), run through the ClickHouse query tool. The result is saved
  as `tmp-xcost/ch_pr_runs.json`.
- `data/xcost_classify.py`: classification, card-time join, tables.
- `out/xcost.txt`: raw output.
