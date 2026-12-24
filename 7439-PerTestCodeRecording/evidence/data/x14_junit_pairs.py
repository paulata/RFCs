"""X14 part C: extract (classname, name, file, tags) from the nightly JUnit XML.
Usage: python -I x14_junit_pairs.py <nightly xml dir> <out.tsv>
"""
import sys, glob, os, xml.etree.ElementTree as ET
src, out = sys.argv[1:3]
rows = []
for f in sorted(glob.glob(os.path.join(src, "*", "*.xml"))):
    for tc in ET.parse(f).iter("testcase"):
        tags = sorted(p.get("value", "") for p in tc.iter("property") if p.get("name") == "tag")
        st = "passed"
        for k in ("failure", "error", "skipped"):
            if tc.find(k) is not None:
                st = k
        rows.append((tc.get("classname", ""), tc.get("name", ""), os.path.basename(f), st, ",".join(tags)))
with open(out, "w") as fh:
    for r in rows:
        fh.write("\t".join(x.replace("\t", " ").replace("\n", " ") for x in r) + "\n")
pairs = {(r[0], r[1]) for r in rows}
print(f"testcases {len(rows)}  distinct (classname,name) {len(pairs)}  classnames {len({r[0] for r in rows})}  files {len({r[2] for r in rows})}")
