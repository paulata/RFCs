-- x14: shared CTE. v2 run_id = uuid5(NS,'gha|<gha_run_id>|x86_64|<tier>') (identity.py RunId.derive)
WITH gh AS (
  SELECT toUInt64(extract(run_key, 'gha:torch-spyre/torch-spyre/(\\d+)#')) gid,
         any(replaceRegexpOne(job_name, '.*/', '')) wf, any(trigger_kind) trig, any(sha) sha,
         min(started_at) t0, argMax(result, attempt) result, max(attempt) attempts
  FROM spyre_v2.pipeline_runs FINAL
  WHERE component='torch-spyre' AND source='gha' AND pipeline_type='gha-workflow'
    AND props['head_branch']='main' AND started_at>='2026-09-21'
    AND ((trigger_kind='push' AND match(job_name, '(torch_spyre_tests|model_ops_tests|upstream_tests|upstream_tests_beta)\\.yaml$'))
      OR (trigger_kind='schedule' AND job_name LIKE '%runtests_nightly.yaml'))
  GROUP BY gid
), cand AS (
  SELECT gid, wf, trig, sha, t0, result, attempts, tier,
    substring(SHA1(concat(unhex('cb0af9bf28585eab9211f51190531bf3'), concat('gha|', toString(gid), '|x86_64|', tier))),1,16) AS h,
    lower(concat(hex(substring(h,1,6)), hex(char(bitOr(bitAnd(reinterpretAsUInt8(substring(h,7,1)),15),80))), hex(substring(h,8,1)),
      hex(char(bitOr(bitAnd(reinterpretAsUInt8(substring(h,9,1)),63),128))), hex(substring(h,10,7)))) AS x,
    toUUID(concat(substring(x,1,8),'-',substring(x,9,4),'-',substring(x,13,4),'-',substring(x,17,4),'-',substring(x,21,12))) AS run_id
  FROM gh ARRAY JOIN ['trunk','regression','capability','model_ops','integration','unit','smoke'] AS tier
)
