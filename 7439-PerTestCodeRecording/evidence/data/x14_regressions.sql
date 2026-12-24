-- x14 part B: regressions on push-to-main torch-spyre GHA runs (tests / model-ops-tests /
-- upstream-pytorch-tests, tier trunk), 2026-09-21 onward. Unit = (test_case_id, sha).
-- state per (case, sha): F = failed/error and never passed at that sha; X = failed and passed
-- (flaky); P = passed. regression = F at C, previous observed state (earlier main sha that ran the
-- case with P/F/X) is P or X, message not infra. {SELECT_TAIL} is replaced by the caller:
--   counts:  SELECT prev, infra, earlier_fails>0 ef, count() n, uniqExact(test_case_id) cases, uniqExact(sha) shas FROM cls GROUP BY prev, infra, ef
--   groups:  SELECT substring(sha,1,8) sha8, toDate(min(t)) d, any(wf) wf, src, infra, max(earlier_fails>0) recur, count() n, any(name) ex
--            FROM cls WHERE prev IN ('P','X') GROUP BY sha, src, infra ORDER BY min(t), src
WITH gh AS (
  SELECT toUInt64(extract(run_key, 'gha:torch-spyre/torch-spyre/(\\d+)#')) gid,
         any(replaceRegexpOne(job_name, '.*/', '')) wf, any(sha) sha, min(started_at) t0
  FROM spyre_v2.pipeline_runs FINAL
  WHERE component='torch-spyre' AND source='gha' AND pipeline_type='gha-workflow'
    AND props['head_branch']='main' AND started_at>='2026-09-21' AND trigger_kind='push'
    AND match(job_name, '(torch_spyre_tests|model_ops_tests|upstream_tests)\\.yaml$')
  GROUP BY gid
), cand AS (
  SELECT gid, wf, sha, t0,
    substring(SHA1(concat(unhex('cb0af9bf28585eab9211f51190531bf3'), concat('gha|', toString(gid), '|x86_64|trunk'))),1,16) AS h,
    lower(concat(hex(substring(h,1,6)), hex(char(bitOr(bitAnd(reinterpretAsUInt8(substring(h,7,1)),15),80))), hex(substring(h,8,1)),
      hex(char(bitOr(bitAnd(reinterpretAsUInt8(substring(h,9,1)),63),128))), hex(substring(h,10,7)))) AS x,
    toUUID(concat(substring(x,1,8),'-',substring(x,9,4),'-',substring(x,13,4),'-',substring(x,17,4),'-',substring(x,21,12))) AS run_id
  FROM gh
), rows AS (
  SELECT r.test_case_id, c.sha, c.t0, c.wf, r.status, r.fail_message, r.props
  FROM spyre_v2.test_case_runs r INNER JOIN cand c ON c.run_id = r.run_id
  WHERE r.component='torch-spyre' AND r.ts>='2026-09-20' AND r.run_id IN (SELECT run_id FROM cand)
    AND r.status IN ('passed','failed','error')
    AND r.test_case_id IN (SELECT DISTINCT test_case_id FROM spyre_v2.test_case_runs
        WHERE component='torch-spyre' AND ts>='2026-09-20' AND status IN ('failed','error') AND run_id IN (SELECT run_id FROM cand))
), per AS (
  SELECT test_case_id, sha, min(t0) t, any(wf) wf,
    max(status IN ('failed','error')) anyfail, max(status='passed') anypass,
    if(anyfail AND NOT anypass, 'F', if(anyfail, 'X', 'P')) st,
    anyIf(substring(fail_message,1,400), status IN ('failed','error')) msg,
    anyIf(status, status IN ('failed','error')) fstatus,
    any(props['source_file']) src
  FROM rows GROUP BY test_case_id, sha
), seq AS (
  SELECT *, lagInFrame(st, 1, '') OVER (PARTITION BY test_case_id ORDER BY t ROWS BETWEEN 1 PRECEDING AND CURRENT ROW) prev,
    countIf(st IN ('F','X')) OVER (PARTITION BY test_case_id ORDER BY t ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) earlier_fails
  FROM per
), cls AS (
  SELECT s.*, tc.classname, tc.name,
    multiIf(
      match(msg, '(?i)(no spyre device|device (is )?(not available|unavailable|busy)|aiu.*not (found|available)|failed to (open|acquire) (the )?device|senlib.*(open|init)|card (is )?unavailable)'), 'infra:device',
      match(msg, '(?i)(calibrat|cal err|mrr_pass|lpddr_fail)'), 'infra:calibration',
      match(msg, '"RAS"\\s*:'), 'infra:device-ras',
      match(msg, '(?i)worker \'gw\\d+\' crashed'), 'infra?:xdist-worker-crash',
      match(msg, '(?i)(job (was )?cancelled|timed? ?out|timeout|deadline exceeded|stall)'), 'infra:timeout',
      match(msg, '(?i)(oomkilled|out of memory|cannot allocate memory|memoryerror|killed by signal 9|exit code 137|sigkill)'), 'infra:oom',
      match(msg, '(?i)(connection (refused|reset|aborted)|temporary failure in name resolution|network is unreachable|name or service not known|remote end closed|read timed out|http(error)? ?5\\d\\d|ssl(error)?:|max retries exceeded|could not resolve host)'), 'infra:network',
      match(msg, '(?i)(runner (has )?(died|lost)|lost communication with the server|no space left on device)'), 'infra:runner',
      '') infra
  FROM seq s LEFT JOIN (SELECT test_case_id, any(classname) classname, any(name) name FROM spyre_v2.test_cases WHERE component='torch-spyre' GROUP BY test_case_id) tc USING test_case_id
  WHERE s.st='F'
)
{SELECT_TAIL}
