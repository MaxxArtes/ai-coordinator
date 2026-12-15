import json, sys
sys.path.insert(0, "/home/claude/correctio/research/correctio-001/labs")
import regex
from new02_redos_lab import heartbeat_gap
out = {}
cases = [(r"(a|aa)+$", "a"*40+"!"), (r"(a|a|a)*$", "a"*30+"!"), (r"(.*a){20}$", "a"*60+"!"), (r"((a+)+)+b", "a"*40),
         (r"(\w+)\s+\1\s+(\w+)\s+\2x", "word "*400), (r"^(a|ab|b)*c$", "ab"*40)]
for pat, text in cases:
    def f(): 
        try:
            regex.search(pat, text, timeout=1.0)
        except TimeoutError:
            raise
    out[pat] = heartbeat_gap(f, 5)
print(json.dumps(out, indent=1))
