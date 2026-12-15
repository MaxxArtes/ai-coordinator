"""NEW-02 lab: ReDoS in ToolBroker workspace search and candidate engines.

python -I new02_redos_lab.py --json OUT
Measures: (1) real broker function blocked + heartbeat starvation; (2) engines re / re2 / regex(timeout)
/ subprocess deadline on adversarial and benign patterns; (3) compatibility over a pattern corpus.
"""
from __future__ import annotations
import argparse, json, multiprocessing as mp, os, resource, statistics, sys, tempfile, threading, time
import re
import ai_coordinator
from ai_coordinator import tool_broker as tb

ADVERSARIAL = [r"(a+)+$", r"(a|aa)+$", r"(a|a?)+$", r"^(\w+\s?)*$", r"(.*a){12}$"]
BENIGN = [r"def \w+\(", r"TODO|FIXME", r"^import (os|sys)$", r"\bclass\s+[A-Z]\w*", r"[0-9a-f]{40}",
          r"(?i)error", r"foo.*bar", r"^\s*#", r"\d{4}-\d{2}-\d{2}", r"(?P<k>\w+)=(?P<v>\w+)"]
RE2_UNSUPPORTED_PROBES = [r"(\w)\1", r"foo(?=bar)", r"(?<!x)y", r"(?>a+)b", r"a++b", r"(?(1)a|b)"]


def heartbeat_gap(fn, budget_s: float) -> dict:
    gaps, stop = [], threading.Event()
    def beat():
        last = time.perf_counter()
        while not stop.is_set():
            time.sleep(0.005)
            now = time.perf_counter(); gaps.append(now - last); last = now
    t = threading.Thread(target=beat, daemon=True); t.start()
    t0 = time.perf_counter(); err = None
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        err = type(e).__name__
    dur = time.perf_counter() - t0
    stop.set(); t.join(1)
    return {"duration_s": round(dur, 4), "max_heartbeat_gap_s": round(max(gaps) if gaps else dur, 4), "error": err}


def _sub_search(q, pat, text):
    q.put(bool(re.compile(pat).search(text)))


def search_subprocess(pat, text, deadline):
    ctx = mp.get_context("spawn"); q = ctx.Queue(); p = ctx.Process(target=_sub_search, args=(q, pat, text))
    t0 = time.perf_counter(); p.start(); p.join(deadline)
    if p.is_alive():
        p.kill(); p.join(); return "TIMEOUT", time.perf_counter() - t0
    return q.get(), time.perf_counter() - t0


def engines(n: int, reps: int) -> list:
    import re2, regex
    text = "a" * n + "!"
    rows = []
    for pat in ADVERSARIAL:
        row = {"pattern": pat, "n": n}
        # python re in a killable child to measure without hanging the lab
        r, d = search_subprocess(pat, text, 5.0); row["re_child_5s"] = {"result": r, "s": round(d, 3)}
        t0 = time.perf_counter()
        try:
            row["re2"] = {"result": bool(re2.compile(pat).search(text)), "s": round(time.perf_counter() - t0, 6)}
        except Exception as e:  # noqa: BLE001
            row["re2"] = {"result": f"unsupported:{type(e).__name__}"}
        t0 = time.perf_counter()
        try:
            row["regex_timeout_0.25"] = {"result": bool(regex.compile(pat).search(text, timeout=0.25)), "s": round(time.perf_counter() - t0, 4)}
        except TimeoutError:
            row["regex_timeout_0.25"] = {"result": "TIMEOUT", "s": round(time.perf_counter() - t0, 4)}
        rows.append(row)
    return rows


def benign_latency(reps: int) -> dict:
    import re2, regex
    corpus = open(tb.__file__, encoding="utf-8").read().splitlines() * 4
    out = {}
    for name, comp in (("re", re.compile), ("re2", re2.compile), ("regex", regex.compile)):
        per = []
        for _ in range(reps):
            t0 = time.perf_counter(); hits = 0
            for pat in BENIGN:
                c = comp(pat)
                hits += sum(1 for line in corpus if c.search(line))
            per.append(time.perf_counter() - t0)
        out[name] = {"lines": len(corpus), "patterns": len(BENIGN), "median_s": round(statistics.median(per), 4),
                     "p_max_s": round(max(per), 4), "hits": hits}
    return out


def compatibility() -> dict:
    import re2, regex
    corpus = open(tb.__file__, encoding="utf-8").read().splitlines()
    corpus += ["Ação ÉRRO error", "straße STRASSE", "İstanbul", "ﬁle", "x y", "emoji 😀 ok"]
    res = {"benign_equal": {}, "unsupported_by_re2": [], "ignore_case_diffs": []}
    for pat in BENIGN:
        a = [bool(re.search(pat, l)) for l in corpus]
        b = [bool(re2.search(pat, l)) for l in corpus]
        c = [bool(regex.search(pat, l)) for l in corpus]
        res["benign_equal"][pat] = {"re2": a == b, "regex": a == c}
    for pat in RE2_UNSUPPORTED_PROBES:
        try:
            re2.compile(pat)
        except Exception as e:  # noqa: BLE001
            res["unsupported_by_re2"].append({"pattern": pat, "error": type(e).__name__})
    for pat in ["straße", "error", "istanbul", "ﬁ"]:
        a = [bool(re.search(pat, l, re.IGNORECASE)) for l in corpus]
        b = [bool(re2.search(pat, l, re2.IGNORECASE)) if hasattr(re2, "IGNORECASE") else None for l in corpus]
        c = [bool(regex.search(pat, l, regex.IGNORECASE)) for l in corpus]
        if a != b or a != c:
            res["ignore_case_diffs"].append({"pattern": pat, "re_hits": sum(a), "re2_hits": sum(x for x in b if x), "regex_hits": sum(c)})
    return res


def broker_blocking(n: int) -> dict:
    """Call the real built-in search in-process; a heartbeat thread measures how long the process starves."""
    with tempfile.TemporaryDirectory(prefix="cx_new02_") as root:
        with open(os.path.join(root, "victim.txt"), "w") as fh:
            fh.write("a" * n + "!\n")
        from types import SimpleNamespace
        ctx = SimpleNamespace(project_root=root, sandbox_root=None, coordinator_private_dir=None)
        fn = lambda: tb._builtin_workspace_search(ctx, {"pattern": r"(a+)+$", "regex": True})
        r = heartbeat_gap(fn, 60)
        r["declared_ToolDefinition_timeout_seconds"] = tb.ToolDefinition.__dataclass_fields__["timeout_seconds"].default
        return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--reps", type=int, default=5); a = ap.parse_args()
    out = {"ai_coordinator_file": ai_coordinator.__file__, "python": sys.version.split()[0]}
    import re2, regex
    out["engines_versions"] = {"re2": getattr(re2, "__version__", "google-re2"), "regex": regex.__version__}
    out["broker_scaling"] = []
    for n in (16, 18, 20, 22, a.n):
        out["broker_scaling"].append({"n": n, **broker_blocking(n)})
    out["engines"] = engines(a.n, a.reps)
    out["benign_latency"] = benign_latency(a.reps)
    out["compatibility"] = compatibility()
    t0 = time.perf_counter(); r, d = search_subprocess(r"foo", "xxfooxx", 5.0)
    out["subprocess_overhead_s"] = round(d, 4)
    out["peak_rss_kb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    txt = json.dumps(out, indent=1, ensure_ascii=False)
    if a.json: open(a.json, "w").write(txt)
    print(txt)
