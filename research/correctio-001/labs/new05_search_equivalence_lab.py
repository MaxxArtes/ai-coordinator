"""NEW-05 lab: equivalence of 'optimized' search paths against alpha.2 workspace_search.

alpha.3's optimized search is not available, so this harness compares typical fast paths
against the alpha.2 broker (reference) on a hostile corpus. A candidate counts as equivalent
only with zero differences on every (pattern, ignore_case) case."""
import json, os, re, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace
import ai_coordinator
from ai_coordinator import tool_broker as tb

def reference(root, p):
    ctx = SimpleNamespace(project_root=str(root), sandbox_root=None, coordinator_private_dir=None)
    r = tb._builtin_workspace_search(ctx, dict(p, max_matches=200))
    return [(m["path"], m["line"], m["text"]) for m in r["matches"]]

def _files(root):
    for d, dn, fn in os.walk(root):
        dn.sort()
        for f in sorted(fn):
            yield Path(d) / f

def _scan(root, p, line_iter, match):
    out = []
    for fp in _files(root):
        data = fp.read_bytes()
        if b"\0" in data[:8192]:
            continue
        rel = fp.relative_to(root).as_posix()
        for n, line in line_iter(data, p):
            if match(line, p):
                out.append((rel, n, line[:tb.SEARCH_LINE_CHARS] if isinstance(line, str) else line))
                if len(out) >= 200:
                    return out
    return out

def _ref_lines(data, p):
    return enumerate(data.decode("utf-8", errors="replace").splitlines(), 1)

def c1_bytes_prefilter_naive(root, p):
    """Skip files whose raw bytes don't contain the pattern (case ignored via .lower() on bytes)."""
    try:
        needle = p["pattern"].encode("utf-8")
    except UnicodeEncodeError as e:
        raise ValueError(f"crash: {e}") from e
    rx = re.compile(re.escape(p["pattern"]), re.I if p.get("ignore_case") else 0)
    out = []
    for fp in _files(root):
        data = fp.read_bytes()
        hay = data.lower() if p.get("ignore_case") else data
        if (needle.lower() if p.get("ignore_case") else needle) not in hay or b"\0" in data[:8192]:
            continue
        rel = fp.relative_to(root).as_posix()
        for n, line in _ref_lines(data, p):
            if rx.search(line):
                out.append((rel, n, line[:tb.SEARCH_LINE_CHARS]))
    return out

def c2_lower_contains(root, p):
    """Case-insensitive via str.lower() containment instead of re.IGNORECASE."""
    pat = p["pattern"].lower() if p.get("ignore_case") else p["pattern"]
    return _scan(root, p, _ref_lines, lambda l, _p: pat in (l.lower() if _p.get("ignore_case") else l))

def c3_casefold_contains(root, p):
    pat = p["pattern"].casefold() if p.get("ignore_case") else p["pattern"]
    return _scan(root, p, _ref_lines, lambda l, _p: pat in (l.casefold() if _p.get("ignore_case") else l))

def c4_newline_split(root, p):
    """Split on '\\n' only (as a byte-level scanner or `for line in f` would)."""
    rx = re.compile(re.escape(p["pattern"]), re.I if p.get("ignore_case") else 0)
    def lines(data, _p):
        return enumerate(data.decode("utf-8", errors="replace").split("\n"), 1)
    return [(a, b, c.rstrip("\r")) for a, b, c in _scan(root, p, lines, lambda l, _p: rx.search(l))]

def c5_safe_prefilter(root, p):
    """Byte prefilter only where provably safe: literal, case-sensitive, no U+FFFD and no
    surrogates in the pattern. Otherwise falls back to the reference algorithm. Prefilter can only
    skip files; a match in decoded text without U+FFFD comes from contiguous valid UTF-8 bytes."""
    pat = p["pattern"]
    safe = not p.get("ignore_case") and not p.get("regex") and "�" not in pat and not any(0xD800 <= ord(c) <= 0xDFFF for c in pat)
    if not safe:
        return reference(root, p)
    needle = pat.encode("utf-8"); rx = re.compile(re.escape(pat)); out = []
    for fp in _files(root):
        data = fp.read_bytes()
        if b"\0" in data[:8192] or needle not in data:
            continue
        rel = fp.relative_to(root).as_posix()
        for n, line in _ref_lines(data, p):
            if rx.search(line):
                out.append((rel, n, line[:tb.SEARCH_LINE_CHARS]))
                if len(out) >= 200:
                    return out
    return out

CORPUS = {
    "ascii.txt": "alpha beta\nGamma DELTA\nstrasse\n".encode(),
    "german.txt": "Straße\nSTRASSE\nstraße\n".encode(),
    "turkish.txt": "İstanbul\nistanbul\nISTANBUL\nıstanbul\n".encode(),
    "kelvin.txt": "temp 300K\ntemp 300K\ntemp 300k\n".encode(),
    "sigma.txt": "ΟΔΟΣ\nοδος\nοδοσ\n".encode(),
    "long_s.txt": "ſun\nsun\nSUN\n".encode(),
    "invalid_utf8.txt": b"good line\nbad \xff\xfe bytes here\nlatin1 caf\xe9\n",
    "separators.txt": "one\x0btwo\x0cthree\x1cfour\x85five six seven\r\neight\rnine\n".encode(),
    "crlf.txt": b"first\r\nsecond target\r\nthird\r\n",
    "nfc_nfd.txt": "café\ncafé\n".encode(),
    "emoji.txt": "smile \U0001F600 ok\n".encode(),
    "binary.bin": b"\x00\x01target\x02",
    "latin1.txt": "naïve résumé\n".encode("latin-1"),
    "utf16.txt": "utf16 target\n".encode("utf-16"),
}
PATTERNS = ["strasse", "straße", "STRASSE", "istanbul", "İstanbul", "ı", "300k", "οδος", "ΟΔΟΣ", "sun",
            "�", "bad", "café", "café", "two", "five", "six", "nine", "eight", "target",
            "\U0001F600", "\ud800", "naïve", "résumé", "utf16"]

def run():
    impls = {"c1_bytes_prefilter_naive": c1_bytes_prefilter_naive, "c2_lower_contains": c2_lower_contains,
             "c3_casefold_contains": c3_casefold_contains, "c4_newline_split": c4_newline_split,
             "c5_safe_prefilter": c5_safe_prefilter}
    result = {"ai_coordinator_file": ai_coordinator.__file__, "cases": 0, "candidates": {}}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, data in CORPUS.items():
            (root / name).write_bytes(data)
        diffs = {k: [] for k in impls}
        for pat in PATTERNS:
            for ic in (False, True):
                p = {"pattern": pat, "ignore_case": ic}
                result["cases"] += 1
                ref = reference(root, p)
                for k, f in impls.items():
                    try:
                        got = f(root, p)
                    except Exception as e:  # noqa: BLE001
                        got = f"error {type(e).__name__}"
                    if got != ref:
                        diffs[k].append({"pattern": pat.encode("unicode_escape").decode(), "ignore_case": ic,
                                         "reference": len(ref), "candidate": got if isinstance(got, str) else len(got)})
        for k in impls:
            result["candidates"][k] = {"differences": len(diffs[k]), "examples": diffs[k][:6]}
    # performance on a larger tree: 1500 files x ~8 KiB, pattern present in 1%
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        filler = ("def function_%d(x):\n    return x * 2  # comentário ação\n" * 120)
        for i in range(1500):
            sub = root / f"d{i % 30}"; sub.mkdir(exist_ok=True)
            body = filler % tuple(range(120))
            if i % 100 == 0:
                body += "RARE_TOKEN_here\n"
            (sub / f"f{i}.py").write_text(body, encoding="utf-8")
        perf = {}
        for k, f in (("reference", reference), ("c5_safe_prefilter", c5_safe_prefilter)):
            ts = []
            for _ in range(5):
                a = time.perf_counter(); r = f(root, {"pattern": "RARE_TOKEN", "ignore_case": False}); ts.append(time.perf_counter() - a)
            perf[k] = {"median_s": round(sorted(ts)[2], 4), "matches": len(r)}
        result["performance_1500_files"] = perf
    return result

if __name__ == "__main__":
    print(json.dumps(run(), indent=1, ensure_ascii=False))
