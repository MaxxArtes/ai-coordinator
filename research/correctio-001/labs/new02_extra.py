import json, sys, threading, time
sys.path.insert(0, "/home/claude/correctio/research/correctio-001/labs")
import re, re2, regex
from new02_redos_lab import heartbeat_gap
out = {}
for pat, n in ((r"(x+x+)+y", 28), (r"(\w|\w\w)+!$", 40)):
    text = "x" * n
    for name, fn in (("regex_timeout_1s", lambda: regex.search(pat, text, timeout=1.0)),
                     ("regex_concurrent_timeout_1s", lambda: regex.search(pat, text, timeout=1.0, concurrent=True)),
                     ("re2", lambda: re2.search(pat, text))):
        out[f"{pat}|{name}"] = heartbeat_gap(fn, 10)
corpus = ["straße STRASSE", "İstanbul", "ﬁle", "ERROR error Error", "ÁÉÍ áéí"]
for pat in ["straße", "error", "istanbul", "ﬁ", "áéí"]:
    out[f"icase|{pat}"] = {"re": sum(bool(re.search(pat, l, re.I)) for l in corpus),
                           "re2(?i)": sum(bool(re2.search("(?i)" + pat, l)) for l in corpus),
                           "regex": sum(bool(regex.search(pat, l, regex.I)) for l in corpus),
                           "regex_V1_fullcase": sum(bool(regex.search(pat, l, regex.I | regex.V1 | regex.F)) for l in corpus)}
print(json.dumps(out, indent=1, ensure_ascii=False))
