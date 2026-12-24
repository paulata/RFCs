-- Xcost: CI card time of torch-spyre pull_request runs per (head_branch, sha), ClickHouse prod spyre_v2, read-only.
-- Card time = job duration x cards; cards from the runner label spyre_pf_x0/x1/x2 (no label = 0 cards).
-- pull_request rows carry pr_number = 0, so xcost_classify.py matches (head_branch, start time) to a PR.
-- Run through the ClickHouse query tool; save its JSON result as <scratch>/ch_pr_runs.json.
WITH jobs AS (SELECT parent_run_key, duration_ms * multiIf(has(splitByChar(',', props['labels']), 'spyre_pf_x2'), 2, has(splitByChar(',', props['labels']), 'spyre_pf_x1'), 1, 0) card_ms, duration_ms
  FROM spyre_v2.pipeline_runs FINAL WHERE repo='torch-spyre' AND pipeline_type='gha-job' AND started_at>='2026-10-05' AND trigger_kind='pull_request'),
wfc AS (SELECT parent_run_key, sum(card_ms) card_ms, sum(duration_ms) job_ms FROM jobs GROUP BY parent_run_key),
wf AS (SELECT run_key, props['head_branch'] br, sha, started_at FROM spyre_v2.pipeline_runs FINAL WHERE repo='torch-spyre' AND pipeline_type='gha-workflow' AND trigger_kind='pull_request' AND started_at>='2026-10-05')
SELECT br, sha, toString(min(started_at)) t, round(sum(card_ms)/3.6e6,4) card_h, round(sum(job_ms)/3.6e6,4) job_h, count() runs FROM wf INNER JOIN wfc ON wfc.parent_run_key=wf.run_key GROUP BY br, sha ORDER BY br, t;

-- merge_group (merge queue) card time, these rows carry pr_number:
-- SELECT pr_number, round(sum(duration_ms * <cards as above>)/3.6e6,3) card_h FROM spyre_v2.pipeline_runs FINAL
-- WHERE repo='torch-spyre' AND pipeline_type='gha-job' AND started_at>='2026-10-05' AND trigger_kind='merge_group' GROUP BY pr_number
