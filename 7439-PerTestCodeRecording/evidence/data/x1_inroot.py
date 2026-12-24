"""X1: how much code does RFC 7439's recorder treat as "in root" on CI's layout?

Question
    RFC 7439's recorder hands every code object whose ``co_filename.startswith(roots)``
    to tool AGAIN, which re-arms it after every test. ``default_roots`` is the git root
    of the cwd plus the install dirs of torch_spyre / hf_adapters / spyre_inference.
    CI creates its venv at ``<checkout>/.venv``, inside the git root. How many code
    objects, from which packages, become per-test (re-armed) code:
      (a) roots as the RFC writes them, and
      (b) roots fixed: compare realpaths, and drop anything under ``*/site-packages/*``
          except the named root packages?
    And what does the per-test re-arm cost in each case?

Method
    The RFC's tool FIRST logic (one PY_START per code object, then DISABLE) with
    counters. Every code object FIRST sees is classified under both rule sets, so one
    run gives the (a) and (b) counts. Tool AGAIN is armed under ONE rule set (X1_MODE),
    re-armed per test by the RFC's local toggle (off then on, for each code that ran in
    the test), and the re-arm is timed. X1_MODE=off records nothing (baseline wall time).
    Loaded as a pytest plugin, so it starts before conftest imports torch.
    Stdlib only (pytest is the workload, not a dependency of the counting).

Usage
    PYTHONPATH=<dir of this file> X1_MODE=rfc|fixed|off X1_OUT=<summary.json> \
        PYTEST_ADDOPTS="-p x1_inroot" bash tests/run_test.sh <config.yaml> [flags]
    The summary JSON is written at session end; a one-line digest goes to stderr.
"""

import importlib.util
import json
import os
import subprocess
import sys
import time

mon = sys.monitoring
E = mon.events
FIRST, AGAIN = 3, 4
MODE = os.environ.get("X1_MODE", "rfc")
OUT = os.environ.get("X1_OUT")
NAMED = ("torch_spyre", "hf_adapters", "spyre_inference")
SP = "/site-packages/"


def _git_root():
    try:
        return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def _pkg_dirs():
    out = []
    for name in NAMED:
        try:
            spec = importlib.util.find_spec(name)
        except Exception:
            spec = None
        if spec is None:
            continue
        locs = list(spec.submodule_search_locations or [])
        out.append(locs[0] if locs else os.path.dirname(spec.origin))
    return out


GIT = _git_root()
PKGS = _pkg_dirs()
ROOTS_A = tuple([GIT] if GIT else []) + tuple(PKGS)  # as the RFC writes them
REAL_ROOTS = tuple(os.path.realpath(r) for r in ROOTS_A)
REAL_PKGS = tuple(os.path.realpath(p) + os.sep for p in PKGS)

_real = {}


def _in_fixed(path):
    rp = _real.get(path)
    if rp is None:
        rp = _real[path] = os.path.realpath(path) if path.startswith("/") else path
    if not rp.startswith(REAL_ROOTS):
        return False
    return SP not in rp or rp.startswith(REAL_PKGS)


def _pkg(path):
    i = path.find(SP)
    if i >= 0:
        top = path[i + len(SP):].split("/", 1)[0]
        return "site-packages/" + top.split(".", 1)[0]
    if GIT and path.startswith(GIT + "/"):
        rel = path[len(GIT) + 1:]
        return "checkout/" + (rel.split("/", 1)[0] if "/" in rel else rel)
    return "other"


stats = {"seen": 0, "a": 0, "b": 0, "a_pkg": {}, "b_pkg": {}, "a_files": set(), "b_files": set(),
         "a_sp_lib": 0, "a_sp_lib64": 0}
_cur = {}
tests = []


def _first(code, offset, _D=mon.DISABLE):
    try:
        path = code.co_filename
        stats["seen"] += 1
        a = path.startswith(ROOTS_A)
        b = _in_fixed(path)
        if a:
            stats["a"] += 1
            k = _pkg(path)
            stats["a_pkg"][k] = stats["a_pkg"].get(k, 0) + 1
            stats["a_files"].add(path)
            if SP in path:
                stats["a_sp_lib64" if "/lib64/" in path else "a_sp_lib"] += 1
        if b:
            stats["b"] += 1
            k = _pkg(path)
            stats["b_pkg"][k] = stats["b_pkg"].get(k, 0) + 1
            stats["b_files"].add(path)
        if (MODE == "rfc" and a) or (MODE == "fixed" and b):
            mon.set_local_events(AGAIN, code, E.PY_START)
            _cur[id(code)] = code
    except Exception:
        pass
    return _D  # bound at def time: module globals are None during interpreter teardown


def _again(code, offset, _D=mon.DISABLE):
    try:
        _cur[id(code)] = code
    except Exception:
        pass
    return _D


def _rearm():
    codes = list(_cur.values())
    for code in codes:  # RFC's local toggle
        ev = mon.get_local_events(AGAIN, code)
        mon.set_local_events(AGAIN, code, 0)
        mon.set_local_events(AGAIN, code, ev)
    _cur.clear()
    return len(codes)


T0 = time.perf_counter()
if MODE in ("rfc", "fixed") and not mon.get_tool(FIRST) and not mon.get_tool(AGAIN):
    mon.use_tool_id(FIRST, "x1 first")
    mon.use_tool_id(AGAIN, "x1 again")
    mon.register_callback(FIRST, E.PY_START, _first)
    mon.register_callback(AGAIN, E.PY_START, _again)
    mon.set_events(FIRST, E.PY_START)
    ACTIVE = True
else:
    ACTIVE = False

try:
    import pytest

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_protocol(item, nextitem):
        if ACTIVE:
            _rearm()  # setup/collection code before this test is not this test's
        t = time.perf_counter()
        yield
        dt = time.perf_counter() - t
        n, r = 0, 0.0
        if ACTIVE:
            r0 = time.perf_counter()
            n = _rearm()
            r = time.perf_counter() - r0
        tests.append({"t": item.nodeid, "dur_s": round(dt, 6), "rearmed": n, "rearm_s": round(r, 7)})

    def pytest_sessionfinish(session, exitstatus):
        _write(exitstatus)
except ImportError:
    pass


def _write(exitstatus=None):
    rs = sorted(t["rearmed"] for t in tests)
    rt = sorted(t["rearm_s"] for t in tests)

    def med(v):
        return v[len(v) // 2] if v else None

    s = {
        "mode": MODE, "active": ACTIVE, "exitstatus": int(exitstatus) if exitstatus is not None else None,
        "git_root": GIT, "pkg_dirs": PKGS, "roots_a": ROOTS_A, "real_roots": REAL_ROOTS,
        "sys_path": sys.path, "py": sys.version.split()[0],
        "codes_seen_by_first": stats["seen"],
        "a_codes": stats["a"], "b_codes": stats["b"],
        "a_files": len(stats["a_files"]), "b_files": len(stats["b_files"]),
        "a_site_packages_lib_vs_lib64": [stats["a_sp_lib"], stats["a_sp_lib64"]],
        "a_by_pkg": dict(sorted(stats["a_pkg"].items(), key=lambda kv: -kv[1])),
        "b_by_pkg": dict(sorted(stats["b_pkg"].items(), key=lambda kv: -kv[1])),
        "n_tests": len(tests),
        "rearmed_per_test_median": med(rs), "rearmed_per_test_max": rs[-1] if rs else None,
        "rearm_s_per_test_median": med(rt), "rearm_s_total": round(sum(rt), 6),
        "test_dur_s_total": round(sum(t["dur_s"] for t in tests), 3),
        "session_wall_s": round(time.perf_counter() - T0, 3),
        "tests": tests,
    }
    if OUT:
        with open(OUT, "w") as fh:
            json.dump(s, fh, indent=1)
    print(f"[x1] mode={MODE} seen={s['codes_seen_by_first']} a={s['a_codes']} b={s['b_codes']} "
          f"tests={s['n_tests']} rearmed_med={s['rearmed_per_test_median']} "
          f"rearm_total_s={s['rearm_s_total']} wall_s={s['session_wall_s']}", file=sys.stderr)
