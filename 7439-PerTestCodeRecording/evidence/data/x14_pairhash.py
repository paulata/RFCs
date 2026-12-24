"""Order-independent fingerprint of a set of (classname, name) pairs, matching the SQL
sum(reinterpretAsUInt64(substring(MD5(concat(classname, char(1), name)),1,8))) (UInt64 wraps).
Usage: python -I x14_pairhash.py <pairs.tsv from x14_junit_pairs.py>
"""
import hashlib, sys
pairs = {tuple(l.rstrip("\n").split("\t")[:2]) for l in open(sys.argv[1])}
s = sum(int.from_bytes(hashlib.md5(f"{c}\x01{n}".encode()).digest()[:8], "little") for c, n in pairs) % 2**64
print(len(pairs), s)
