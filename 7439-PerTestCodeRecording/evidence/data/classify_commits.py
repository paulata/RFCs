"""Commit mix on torch-spyre main since 2026-09-21: which commits touch CI, build, runner or test configs,
which touch no Python or C++ at all. Usage: python3 classify_commits.py <torch-spyre checkout>
"""
import subprocess, sys, collections, re
repo = sys.argv[1]
out = subprocess.run(["git","-C",repo,"log","--first-parent","--since=2026-09-21","--format=@@%H","--name-only","origin/main"],capture_output=True,text=True).stdout
commits=[]; cur=None
for line in out.splitlines():
    if line.startswith("@@"):
        cur=[line[2:],[]]; commits.append(cur)
    elif line.strip(): cur[1].append(line.strip())
CXX=re.compile(r'\.(c|cc|cpp|cxx|h|hh|hpp|cu)$')
def cls(f):
    if f.startswith("torch_spyre/csrc/") and CXX.search(f): return "cxx"
    if CXX.search(f): return "cxx_other"
    if f in ("setup.py",): return "build"
    if f.endswith(".py"):
        if f.startswith("torch_spyre/"): return "py_product"
        if f.startswith("tests/"): return "py_tests"
        if f.startswith("extensions/"): return "py_ext"
        if f.startswith(".github/"): return "ci"
        return "py_other"
    if f.startswith(".github/"): return "ci"
    if f.startswith("tests/configs/") or (f.startswith("tests/") and f.endswith((".yaml",".yml"))): return "test_config"
    if f.startswith("tests/oot_framework/") or f.endswith(".sh"): return "runner_sh"
    if f.startswith("docs/") or f.endswith((".md",".rst")): return "docs"
    if f in ("Makefile","pyproject.toml","uv.lock","requirements.txt") or f.endswith(("CMakeLists.txt",".toml",".lock",".cfg")) or f.startswith("requirements"): return "build"
    return "other"
n=len(commits)
cats=collections.Counter(); only=collections.Counter(); anyc=collections.Counter()
mappable={"py_product","py_tests","py_ext","py_other","cxx"}
only_unmappable=0; touches_unmappable=0; only_docs=0; only_tests_py=0; product_py=0
other_examples=collections.Counter()
for h,fs in commits:
    c={cls(f) for f in fs}
    for x in c: anyc[x]+=1
    if not fs: continue
    if c.isdisjoint(mappable): only_unmappable+=1
    if c - mappable: touches_unmappable+=1
    if c <= {"docs"}: only_docs+=1
    if "py_product" in c: product_py+=1
    for f in fs:
        if cls(f)=="other": other_examples[f.rsplit('/',1)[-1] if '.' not in f.rsplit('/',1)[-1] else '*.'+f.rsplit('.',1)[-1]]+=1
print("commits",n)
print("touch category (commits):", dict(anyc.most_common()))
print("only non-py/non-cxx files:", only_unmappable, f"{only_unmappable/n:.1%}")
print("touch >=1 non-py/non-cxx file:", touches_unmappable, f"{touches_unmappable/n:.1%}")
print("docs-only:", only_docs, f"{only_docs/n:.1%}")
print("touch torch_spyre/*.py:", product_py, f"{product_py/n:.1%}")
print("other file kinds:", other_examples.most_common(12))
risky={"ci","build","runner_sh","test_config","cxx_other"}
r=sum(1 for h,fs in commits if {cls(f) for f in fs}&risky)
print("touch CI/build/runner/test-config:", r, f"{r/n:.1%}")
po=sum(1 for h,fs in commits if fs and {cls(f) for f in fs}<= {"py_product","py_tests","docs"})
print("only torch_spyre py + tests py + docs:", po, f"{po/n:.1%}")
cx=sum(1 for h,fs in commits if "cxx" in {cls(f) for f in fs} and "py_product" not in {cls(f) for f in fs})
print("cxx without product py:", cx)
