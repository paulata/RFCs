"""1.1.5. How many nightly card jobs would a fixed per-job recording cost push past a 5% gate?

Input: a TSV of the nightly's jobs (id, name, conclusion, started_at, completed_at, labels), e.g. from
`gh api repos/torch-spyre/torch-spyre/actions/runs/<run>/jobs --paginate`. Card jobs: labels with
spyre_pf_x1 or spyre_pf_x2, excluding builds. Usage: python3 fixed_cost.py <jobs.tsv>
"""

import csv
import datetime as dt
import statistics
import sys


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


rows = [r for r in csv.reader(open(sys.argv[1]), delimiter="\t") if len(r) >= 6]
d = [(t(r[4]) - t(r[3])).total_seconds() for r in rows
     if ("spyre_pf_x1" in r[5] or "spyre_pf_x2" in r[5]) and "Build" not in r[1]]
d = [x for x in d if x > 0]
print(f"{len(d)} card jobs; median {statistics.median(d):.0f} s")
for fixed in (10, 20, 30):
    over = sum(1 for x in d if fixed > 0.05 * x)
    print(f"{fixed} s fixed: over 5% on {over} of {len(d)} jobs; {fixed * len(d) / sum(d):.1%} of all card-job time")
