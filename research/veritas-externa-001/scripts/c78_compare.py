"""Compara, para a mesma versão do Python, o resultado de cada teste na base e na árvore integrada.
Uso: c78_compare.py DIR  -> imprime JSON."""
import re, sys, json, os, collections, xml.etree.ElementTree as ET
env = re.compile(r"_cffi_backend|pyo3_runtime|PanicException|No module named .mcp.|No module named .pydantic")
def load(p):
    r = {}
    for tc in ET.parse(p).getroot().iter("testcase"):
        k = (tc.get("classname") or "") + "::" + (tc.get("name") or "")
        bad = [e for e in tc if e.tag in ("failure", "error")]
        if not bad:
            r[k] = "skip" if any(e.tag == "skipped" for e in tc) else "pass"; continue
        txt = " ".join((e.get("message") or "") + (e.text or "") for e in bad)
        r[k] = "fail_env" if env.search(txt) else "fail"
    return r
d = sys.argv[1]; out = {}
for base, integ in (("m", "mint_full75"), ("a2", "a2int53_full75"), ("mi", "miintf54_full75")):
    for v in ("3.11", "3.12"):
        pb, pi = f"{d}/{base}_py{v}.xml", f"{d}/{integ}_py{v}.xml"
        if not (os.path.exists(pb) and os.path.exists(pi)): continue
        b, i = load(pb), load(pi)
        common = b.keys() & i.keys()
        piora = sorted(k for k in common if b[k] == "pass" and i[k] != "pass")
        melhora = sorted(k for k in common if b[k] != "pass" and i[k] == "pass")
        novos = collections.Counter(i[k] for k in i.keys() - b.keys())
        novos_ruins = sorted(k for k in i.keys() - b.keys() if i[k] not in ("pass", "skip"))
        out[f"{integ}_py{v}"] = {
            "base": dict(collections.Counter(b.values())), "integrada": dict(collections.Counter(i.values())),
            "comuns": len(common), "removidos": len(b.keys() - i.keys()),
            "pioraram": piora, "melhoraram": melhora, "novos": dict(novos), "novos_nao_passam": novos_ruins,
            "falhas_outras_base": sorted(k for k in b if b[k] == "fail"),
            "falhas_outras_integrada": sorted(k for k in i if i[k] == "fail")}
print(json.dumps(out, indent=1, ensure_ascii=False))
