"""Split failures of a junit xml into environment (cryptography under 3.11, mcp absent)
and other causes. Usage: classify_junit.py FILE.xml"""
import re, sys, collections, xml.etree.ElementTree as ET
env = re.compile(r"_cffi_backend|pyo3_runtime|PanicException|No module named 'mcp'|No module named 'pydantic")
t = ET.parse(sys.argv[1]).getroot()
c = collections.Counter(); other = []
for tc in t.iter("testcase"):
    bad = [e for e in tc if e.tag in ("failure", "error")]
    if not bad:
        c["skipped" if any(e.tag == "skipped" for e in tc) else "passed"] += 1; continue
    txt = " ".join((e.get("message") or "") + (e.text or "") for e in bad)
    if env.search(txt): c["env_fail"] += 1
    else:
        c["other_fail"] += 1
        other.append((tc.get("classname"), tc.get("name"), (bad[0].get("message") or "")[:160]))
print(dict(c))
for o in other: print(o)
