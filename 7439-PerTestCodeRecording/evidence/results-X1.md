# X1: in-root code on CI's layout

## Question

On CI's layout (`<checkout>/.venv` inside the git root), how many code objects does the RFC's tool `FIRST` hand to `AGAIN`?

- (a) Roots as the RFC writes them.
- (b) Roots fixed: realpaths compared, `*/site-packages/*` excluded except the named root packages.

What does the per-test re-arm cost in each case?

## Environment

- Image: an internal torch-spyre development image (`amd64-dev`), not publicly pullable; the measured code is CI's public wheel below. CI's runner image (`image_spyre_backend`) is not named in the job log, and its pool cannot be reached, so the dev image stands in. [V]
- Python 3.12.16, torch 2.14.1+cpu, pytest 9.1.1. [M]
- torch-spyre checkout at `c5e4ebea`. The wheel is CI's own artifact, `torch_spyre-0.6.0.dev1047+main.gc5e4ebea.b254` from run 50951408824, the same file that job 157320583848 installed. [V]
- Layout copied from `install-prebuilt-torch-spyre`. [M]
  - Checkout at `/home/senuser/torch-spyre/torch-spyre/torch-spyre`, the same path as CI.
  - `uv sync --frozen --all-extras --no-install-project` creates `.venv` inside the checkout.
  - The wheel is installed with `uv pip install --no-deps --reinstall`.
  - The source `torch_spyre/` is moved out of the checkout. CI deletes it; the effect here is the same.
- Two pods, deleted after use:
  - Card run: 1 Spyre card (`ibm.com/spyre_pf: 1`), 8 CPU.
  - Cardless run: 0 cards, 8 CPU.

## What ran

- Script: `data/x1_inroot.py`, loaded as a pytest plugin.
  - It uses the RFC's `_first` / `_again` and its local-toggle re-arm.
  - Each code object is classified under both rule sets, so one run gives the (a) and (b) counts.
  - `X1_MODE` picks which rule set arms `AGAIN`. `off` is the baseline with no monitoring.
- **Card run (main result).** CI's own leg, 1 card, once per mode, in the order off, (a), (b):
  ```
  PYTHONPATH=<x1 dir> X1_MODE=<off|rfc|fixed> X1_OUT=card-<mode>.json PYTEST_ADDOPTS="-p x1_inroot" \
    bash tests/run_test.sh tests/configs/torch_spyre_tests/inductor/test_building_blocks_config.yaml --parallel --cpu-compile -vvv -s
  ```
  - This is the exact command of CI job 157320583848, minus `--junit-xml`. With 1 card, `run_test.sh` falls back to serial, so there is one pytest process.
  - Each run had a fresh `TMPDIR` and `TORCHINDUCTOR_CACHE_DIR`, so no compile cache carried over between runs.
  - Every run had 72 passed and 2 skipped, the same result as CI. [M]
  - Each run took 323–324 s. CI took 329.5 s. Card time: 0.27 card-hours. [M]
- **Cardless run (proxy).** `python -m pytest -p x1_inroot -q test_building_blocks.py --cpu-compile`, run in `tests/inductor`, 3 repeats per mode.
  - All 74 tests collect. Every test then errors in setup, because device init fails without a card (`AIU_UNDEFINED_PCIe_ADDRESS`; `FLEX_DEVICE=MOCK` gives the same error).
  - So no compiles and no kernels ran: imports, collection and setup only.

## Results: card run (1 card, CI config)

| | off | (a) RFC roots | (b) fixed roots |
|---|---|---|---|
| Code objects seen by `FIRST` | – | 44,702 | 44,699 |
| Handed to `AGAIN` (in-root) | – | **24,510** (55%) | **3,809** (8.5%) |
| Files in-root | – | 3,031 | 152 |
| Re-armed per test, median / max | – | 6,735 / 8,298 | 1,871 / 2,374 |
| Re-armed, sum over 74 tests | – | 454,703 | 131,383 |
| Re-arm time per test, median | – | 10.7 ms | 3.6 ms |
| Re-arm time, total | – | 1.01 s | 0.24 s |
| Test phase total, 74 tests | 313.1 s | 311.4 s | 313.4 s |
| `run_test.sh` wall time | 324 s | 323 s | 323 s |

All rows are [M], from one run per mode. The (a) and (b) count columns are classified in the same process, so each run gives both. The two runs agree to within 3 code objects.

Breakdown of (a) by top-level package [M]:

| Package | Code objects |
|---|---|
| torch | 13,243 |
| torch_spyre | 3,406 |
| sympy | 2,761 |
| pandas | 784 |
| _pytest | 627 |
| networkx | 454 |
| jinja2 | 386 |
| pydantic | 369 |
| numpy | 358 |
| 23 other site-packages packages | 1,719 |
| checkout `tests/` + `conftest.py` | 403 |

- 24,107 of the 24,510 code objects in (a) (98.4%) are under `.venv/.../site-packages`, across 32 packages. [M]
- (b) is exactly torch_spyre (3,406), `tests/` (400) and `conftest.py` (3), which is what the RFC intends. [M]

## Results: cardless proxy (0 cards, 3 repeats)

| | off | (a) RFC roots | (b) fixed roots |
|---|---|---|---|
| Handed to `AGAIN` (of 23,975 seen) | – | 12,100 | 488 |
| Re-armed per test, median | – | 244 | 6 |
| Test phase total, 74 tests | 1.30 s | 1.58 s (+21%) | 1.31 s (+1%) |
| Session wall time | 7.33 s | 7.98 s (+9%) | 7.74 s (+6%) |

[M]. The counts were the same in all 3 repeats. Times are the mean of 3 repeats; the spread is ≤0.08 s.

## Findings

1. **Claim 1.1.4 holds** [M]. With the RFC's roots, all of the venv is in-root: 32 packages, with torch the largest. Each test then records and re-arms 6,735 code objects (median), against 1,871 with the fix: 3.6 times as many. Over the whole run, the in-root set is 6.4 times the size it should be.
2. **Cost on this config is small in both cases** [M]. Re-arm takes 1.0 s for (a) and 0.24 s for (b), out of 313 s. The wall-time differences (±2 s) are within run-to-run noise. This config's time goes to backend compile and the device, not to Python calls.
3. **Cost grows when Python dominates** [M][I]. In the cardless proxy, where only Python ran, (a) added 21% to the test phase and (b) added 1%. Configs with little device time should fall between the two results [I].
4. **The main harm of (a) is in the data, not the time** [I]. The RFC wants per-test sets of project code. Under (a), about 4,900 torch, sympy, pandas, ... functions are added to every test's record. That makes each record about 3.6 times larger, and every test looks as if it depends on torch internals. Any later selection step would have to filter them out.
5. **lib vs lib64** [M]. Every site-packages `co_filename` was in the `lib64/` form, because `sys.path` lists `lib64` first. The root from `find_spec` is also `lib64/`. So without realpaths, (a) does not miss torch_spyre on this layout. The fix still needs realpaths on both sides: `.venv/lib64` is a symlink to `lib`, and a realpathed `lib/` root never matches a `lib64/` file name. The job log shows both forms [V].

## Limits

- One config (`test_building_blocks_config.yaml`), one run per mode on the card. Other configs import other packages, so their counts will differ [I].
- Stand-in image. The dev image has the same Python, torch and layout as CI here. CI's own runner image was not used [V].
- The counter classifies every code object under both rule sets and calls `realpath` once per file. So its own overhead is in every monitored run. That affects the cardless session-wall numbers. It does not affect the card-run comparison, which is within noise [I].
- Record size was not measured: this counter does not write records. The 3.6 times in finding 4 is the ratio of per-test code counts [I].

## Repeat

Run the card command above once per mode, on a 1-card pod with the same layout. Raw output: `out/x1.txt`.

Labels: [M] measured here, [V] verified by reading logs or files, [I] inferred.
