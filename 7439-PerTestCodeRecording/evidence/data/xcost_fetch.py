"""Xcost step 1: fetch the changed-file list (status, patch) of each torch-spyre PR.

Question: input for xcost_classify.py (what share of PRs a per-test recording cannot speak for).
Method: list PRs created 2026-09-01..2026-12-24 with `gh pr list` (split by date range, the search caps at
1000), keep those open on or after 2026-10-05 (the start of v2 PR test results), then call the REST
endpoint `pulls/<n>/files` (paginated) for each. Responses are cached as JSON, one file per PR.
Usage: python3 xcost_fetch.py <scratch dir> [k/m shard]     (writes <scratch>/prs_all.json and <scratch>/files/<n>.json)
"""
import glob, json, os, subprocess, sys, time

REPO = "torch-spyre/torch-spyre"
scratch = sys.argv[1]
os.makedirs(f"{scratch}/files", exist_ok=True)
RANGES = ["2026-09-01..2026-10-15", "2026-10-16..2026-10-31", "2026-11-01..2026-11-15",
          "2026-11-16..2026-11-30", "2026-12-01..2026-12-12", "2026-12-13..2026-12-24"]
FIELDS = "number,state,createdAt,mergedAt,closedAt,headRefName,headRefOid,isCrossRepository,title,baseRefName,changedFiles"
if not os.path.exists(f"{scratch}/prs_all.json"):
    prs = {}
    for r in RANGES:
        out = subprocess.run(["gh", "pr", "list", "-R", REPO, "--state", "all", "--search", f"created:{r}",
                              "--limit", "1000", "--json", FIELDS], capture_output=True, text=True, check=True).stdout
        for p in json.loads(out):
            prs[p["number"]] = p
    keep = sorted((p for p in prs.values() if (p["closedAt"] or "9") >= "2026-10-05"), key=lambda p: p["number"])
    json.dump(keep, open(f"{scratch}/prs_all.json", "w"))
prs = json.load(open(f"{scratch}/prs_all.json"))
shard = tuple(map(int, sys.argv[2].split("/"))) if len(sys.argv) > 2 else (0, 1)
for i, p in enumerate(prs):
    n = p["number"]
    if i % shard[1] != shard[0]:
        continue
    path = f"{scratch}/files/{n}.json"
    if os.path.exists(path):
        continue
    r = subprocess.run(["gh", "api", "--paginate", "--slurp", f"repos/{REPO}/pulls/{n}/files?per_page=100"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("fail", n, r.stderr[:200], file=sys.stderr)
        time.sleep(5)
        continue
    files = [f for page in json.loads(r.stdout) for f in page]
    json.dump([{k: f.get(k) for k in ("filename", "status", "previous_filename", "additions", "deletions", "patch")}
               for f in files], open(path, "w"))
    if i % 100 == 0:
        print(i, n, len(files), file=sys.stderr)
print(len(prs), "PRs;", len(glob.glob(f"{scratch}/files/*.json")), "cached")
