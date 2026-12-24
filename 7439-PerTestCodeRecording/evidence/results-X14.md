# X14: nightly scope, regressions outside it, and the test-identity join

Labels: [M] measured here; [V] checked against code or data; [I] inferred.
Raw output: `evidence/out/x14.txt`. Scripts and SQL: `evidence/data/x14_*`.

## Questions

- A. Which `tests/configs` does the torch-spyre nightly (`runtests_nightly.yaml`) run, out of all of them?
  The RFC records only the nightly. Configs outside it get no recording.
- B. How many real regressions on `main` since 2026-09-21 are in configs the nightly does not run?
- C. What systematic differences exist between nightly JUnit `(classname, name)` and v2 `test_cases`,
  after the RFC's three fallback rules (RFC lines 712-747 at a72bed7)?

## Data

- torch-spyre clone at origin/main `138377ae` (2026-12-24), with history back to the window start.
- Nightly run 50951408824 (sha `c5e4ebea`, 2026-12-22): 139 JUnit files, 36,824 test cases.
- Push-to-main runs at the same sha, downloaded from public GHA artifacts: `tests` 50894512640
  (122 files, 34,196 cases) and `model-ops-tests` 50894512706 (24 files, 2,955 cases).
- ClickHouse prod `spyre_v2`, read-only: `pipeline_runs`, `test_case_runs`, `test_cases`,
  `run_case_counters`, `artifact_results`.

## A. Configs the nightly runs

Method. `x14_configs.py` runs the repo's matrix generator (`tests/oot_framework/utils/filter_configs.py`)
with the arguments the `generate_matrix` job passes. It reads the fixed suite lists (`test_multi_spyre`,
`model_ops`, upstream-beta) from the workflow YAML. Nightly = `run-tests` call (test_type `regression`,
torch_spyre_tests only) + `test_multi_spyre` (fires for `regression`) + `model-ops` call (`capability`,
fixed list). Push to main = `tests` (`trunk`, whole tree minus the dedicated directories) + `test_multi_spyre`
+ `model-ops-tests` + `upstream-pytorch-tests` + `upstream-pytorch-tests-beta`.

Result at HEAD [M]:

| Directory | Total | Nightly | Push to main | Push only | Neither |
|---|---:|---:|---:|---:|---:|
| torch_spyre_tests | 297 | 294 | 296 | 2 | 1 |
| distributed_tests | 23 | 23 | 23 | 0 | 0 |
| model_ops_tests | 24 | 19 | 24 | 5 | 0 |
| upstream_tests | 5 | 0 | 5 | 5 | 0 |
| upstream_tests_beta | 53 | 0 | 43 | 43 | 10 |
| (top) example config | 1 | 0 | 0 | 0 | 1 |
| **Total** | **403** | **336** | **391** | **55** | **12** |

- Push only, torch_spyre_tests: `test_spyre_profiler_config.yaml` (labels `[trunk]`) and
  `inductor/test_frontend_timing_workloads_config.yaml` (`[integration, trunk]`) [V].
- Push only, model ops: `bert-base-uncased`, `bert-large-uncased`, `granite-3.3-8b-instruct-with-device-layout`,
  `granite-embedding-278m-multilingual`, `roberta-base-squad2` (config files with no entry in the nightly's
  `model_ops` list) [V].
- The nightly selects torch_spyre_tests configs by the `regression` label. PRs and the merge queue use the
  same label (`torch_spyre_tests.yaml`: `push` -> `trunk`, else `regression`). A config without
  `regression` is therefore gated by neither PRs nor the nightly. Only push-to-main runs it [V].
- The scope moves over time. Example: the `test_span_overflow_*` and `test_loop_index_advance` configs
  were labelled `[unit, trunk]` until PR #6570 (2026-11-21, "run the loop unit tests in the regression
  tier") [V].
- The nightly's own results never reach v2. `push-to-clickhouse.yaml` triggers on `tests`,
  `model-ops-tests`, `upstream-pytorch-tests`, `model-module-tests` and `integration-tests`, not on
  `tests-nightly` [V]. None of the 68 nightly runs since 2026-10-09 has case rows under any tier [M].

## B. Regressions outside the nightly

### Definitions

- Runs: push-to-main GHA runs of `tests`, `model-ops-tests` and `upstream-pytorch-tests`, tier `trunk`,
  started on or after 2026-09-21. `upstream-pytorch-tests-beta` is not ingested, so it is not measurable [V].
- Run to v2: `run_id = uuid5(NS, 'gha|<gha run id>|x86_64|<tier>')`, from `identity.py`
  `RunId.derive`, rebuilt in SQL. Checked against `artifact_results` for run 50955598154 [V].
- Unit: (test_case_id, commit). State at a commit: F = failed or error and never passed there;
  X = failed and passed there (flaky); P = passed. Other statuses are ignored.
- Regression at commit C: state F at C, the previous commit that ran the test is P or X, and the message
  is not infra.
- Pre-existing: the previous state is F. These are excluded (2,873 pairs).
- Flaky: X at C. These are never F. A pass after pod retry (`result.retried`) counts as a pass.
- Infra message patterns (regex, case-insensitive):
  - device: `no spyre device`, `device (not available|unavailable|busy)`, `aiu.*not (found|available)`,
    `failed to (open|acquire) device`, `senlib.*(open|init)`, `card unavailable`
  - calibration: `calibrat`, `cal err`, `mrr_pass`, `lpddr_fail`
  - device RAS: `"RAS":`
  - timeout: `job cancelled`, `timed out`, `timeout`, `deadline exceeded`, `stall`
  - OOM: `oomkilled`, `out of memory`, `cannot allocate memory`, `memoryerror`, `killed by signal 9`,
    `exit code 137`, `sigkill`
  - network: `connection (refused|reset|aborted)`, `temporary failure in name resolution`,
    `network is unreachable`, `name or service not known`, `remote end closed`, `read timed out`,
    `http 5xx`, `ssl error`, `max retries exceeded`, `could not resolve host`
  - runner: `runner died|lost`, `lost communication with the server`, `no space left on device`
  - reported separately, not excluded: `worker 'gwN' crashed` (an xdist worker crash can be a real segfault)
- Recurring: a regression on a test that already failed at an earlier main commit (it went
  fail, pass, fail). It is counted, but shown apart from first failures.
- Config: the JUnit source file name is the config stem. Nightly membership is checked at the regression
  commit (labels and lists read with `git show <sha>:<path>`) and at HEAD.

### Coverage of the data [M]

- `tests` push runs since 2026-10-09: 679. 426 were cancelled (`cancel-in-progress` on main). Only 307
  of 717 main commits have `trunk` case rows. A regression is therefore found at the first tested commit
  after it landed, not always at the commit that caused it.
- No v2 rows exist before 2026-10-09 for these workflows. The effective window is 2026-10-09 to 2026-12-24.

### Result [M]

423 (test, commit) pairs failed after a pass. Breakdown:

| Class | Tests | Events (commit, config) | Outside nightly at that commit | Outside nightly at HEAD |
|---|---:|---:|---:|---:|
| Real, first failure | 42 | 10 | 31 tests, 4 events | 5 tests, 2 events |
| Real incl. recurring | 49 | 17 | 37 tests, 10 events | 5 tests, 2 events |
| xdist worker crash (not excluded) | 4 | 2 | 4 tests, 2 events | 4 tests, 2 events |
| Infra (excluded) | 370 | 6 | 3 tests, 1 event | 3 tests, 1 event |

The real first-failure events outside the nightly at the time:

| Commit | Date | Config | Tests | Why the nightly missed it |
|---|---|---|---:|---|
| `2f567224` | 2026-10-23 | `upstream_tests/test_view_ops_config.yaml` | 4 | upstream_tests is never in the nightly |
| `9a222947` | 2026-11-11 | `torch_spyre_tests/inductor/test_span_overflow_gate_config.yaml` | 1 | labels `[unit, trunk]` then |
| `9a45265b` | 2026-11-18 | `torch_spyre_tests/inductor/test_span_overflow_loop_terms_config.yaml` | 1 | labels `[unit, trunk]` then |
| `ef9133f8` | 2026-11-20 | `torch_spyre_tests/inductor/test_loop_index_advance_config.yaml` | 25 | labels `[unit, trunk]` then |

- 4 of 10 first-failure events (31 of 42 tests) were in configs the nightly did not run at the time.
- 6 recurring events were all `test_span_overflow_gate` / `_loop_terms`. The first five were outside the
  nightly. The last (`1beaa06f`, 2026-11-22) came after #6570 and was inside.
- At HEAD, the label gap above is closed. The remaining HEAD gap is `upstream_tests` (one real event,
  4 tests), `test_spyre_profiler_config` (two xdist-crash events and one calibration event), plus configs
  with no measurable history (upstream-beta, the 5 push-only model-ops configs).
- Inside the nightly, real first-failure events: `inductor/test_coarse_tile_e2e` (config deleted since),
  `test_inductor_ops_misc_shape_b` (6), `fp8/test_fp8_quantize_dequantize`, `test_scaled_bmm_shapes`,
  model ops `gpt-oss-20b` and `gemma-4-26B-A4B-it` (1 each).

## C. Nightly JUnit names vs v2 test identity

### Method

1. Check that the v2 ingest stores JUnit `(classname, name)` verbatim. Compare an order-independent
   fingerprint (sum of the first 8 bytes of MD5 over distinct pairs) of each push run's JUnit with its
   v2 rows.
2. Compare nightly JUnit pairs with the pairs of the push runs at the same sha. Then apply the RFC rules:
   (a) exact, (b) classname suffix, (c) `SPYRE` to `PRIVATEUSE1`.
3. Count prod `test_case_id`s per pair over all history. The RFC resolves ids through
   `test_case_runs` on `(component, classname, name)`.

### Results

- The ingest keeps names verbatim. `tests` push run: 34,196 pairs, fingerprints equal. `model-ops-tests`
  push run: 2,292 pairs, fingerprints equal [M].
- Nightly vs push at the same sha: all 36,221 nightly pairs match exactly under rule (a). Rules (b) and
  (c) never fire. There are no nightly-only names [M].
  - Same pattern in the other direction: 267 push-only pairs, all from push-only configs (A).
    These are 202 tests from the 5 push-only model-ops configs, 49 from `test_spyre_profiler_config`
    and 16 from `test_frontend_timing_workloads` [M].
- pytest's `mangle_test_address` builds the JUnit classname from the node id (path to dotted module,
  `.py` dropped, params kept as one bracket). That is the RFC's rule (a) [V]. So the node id
  carries the `__oot_wrapper` module name, as the JUnit does.
- Naming forms the join must keep verbatim [M]:

  | Form | Nightly pairs |
  |---|---:|
  | classname has `__oot_wrapper` | 20,770 |
  | classname ends `SPYRE` | 21,630 |
  | module-level test (no class) | 6,261 |
  | name has `[params]` | 9,366 |
  | `::` inside params | 61 |

- Rule (c) is for history only. `PRIVATEUSE1` classnames (49,283 ids) were last written on 2026-11-03.
  `SPYRE` classnames first appear on 2026-09-22 and are the current form [M].
- The remaining mismatch is not the name. It is one name mapping to several ids [M]:
  - Model ops: the same `(classname, name)` is in several model files. In the nightly, 321 pairs appear
    in 2 to 12 files (924 rows). In prod, 1,957 of 2,299 model-ops pairs have more than one id, up to 12.
    The `model__` identity tag is the only thing that tells them apart. A node id does not carry it.
  - Other tests: 1,249 of 34,189 pairs (3.7%) have two ids in prod history, because the identity tags
    changed. Example: `test_cmp_mixed_dtype_lt_fp16_int32_1d256_spyre` has tags `''` and
    `ops__inductor-pointwise`.
- The RFC's layer 1 ("the ingest joins by node id read from the same run's XML") has no v2 rows to join
  to. The nightly's XML is never ingested (A). Without a change, the join must go through other runs'
  rows, and that is where the ambiguity above appears [I].

### What this implies for the RFC [I]

- The fallback rules are not needed for same-day joins. Exact match on the triple is enough.
- Joining on `(component, classname, name)` alone is not enough. Either ingest the nightly JUnit (add
  `tests-nightly` to `push-to-clickhouse.yaml`) and join on the same run's rows, or carry the identity
  tags (at least `model__`) with each recorded test.

## Limits

- One nightly / one sha for C. Names that differ across shas (renames, new params) are not measured
  here. A daily recording joins same-day rows, so this matters less [I].
- B depends on `trunk` data for 307 of 717 commits. Regressions on untested commits are found at a
  later commit. Regressions that were fixed before the next tested commit are missed.
- B ordering uses run start time, which is close to main order.
- The infra patterns are hand-written. Some infra may remain among the "real" events, and some real
  failures may be excluded. All excluded infra events are listed in `x14.txt` (B3/B4).
- xdist worker crashes (4 tests) are reported, not classified.
- `upstream-pytorch-tests-beta` (53 configs) has no v2 data. Its regressions cannot be counted.
- Nightly membership at a past commit uses the labels and lists at that commit, with the current
  selection rules (test_type default `regression`, `capability` call). Both were checked at four sample
  commits across the window.
- A uses the generator at HEAD. Bucketing and runner placement do not affect membership.

## Files

- `evidence/data/x14_configs.py` (A), `x14_runs.sql` and `x14_runmap_cte.sql` (run-id mapping and tier coverage),
  `x14_regressions.sql` (B), `x14_map_regressions.py` (B to configs), `x14_junit_pairs.py`,
  `x14_pairhash.py` and `x14_name_diff.py` (C).
- `evidence/out/x14.txt` (raw output), `x14_configs.json` (config lists), `x14_regressions_groups.tsv`,
  `x14_push_only_pairs.tsv`.
- Downloads: `dl/push-50894512640/`, `dl/push-50894512706/` (public GHA JUnit artifacts).
