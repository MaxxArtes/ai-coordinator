"""DUET-076 · Compara os resultados nas árvores _full75 com os das árvores de referência de cada missão (normalizados)."""
import json, re, sys
from pathlib import Path
D = Path(sys.argv[1])
def norm(x):
    if isinstance(x, dict): return {k: norm(v) for k, v in x.items() if k not in ("arvore", "tree", "root", "elapsed_ms", "ms")}
    if isinstance(x, list): return [norm(v) for v in x]
    if isinstance(x, str):
        x = re.sub(r"/tmp/[^\s'\"]+", "<tmp>", x); x = re.sub(r"\b[0-9a-f]{8,}\b", "<id>", x)
        return re.sub(r"\d{4}-\d{2}-\d{2}T[\d:.]+Z?", "<ts>", x)
    return x
fams = ["mint", "a2int53", "miintf54"]
REF = {"e69": "69", "e70": "70", "e71": "71", "e72": "72", "e73": "73"}
out = {}
for e, n in REF.items():
    for f in fams:
        new = D / "data" / "d76" / f"{e}_{f}_full75.json"; ref = D / "data" / f"d{n}" / f"{e}_{f}_full{n}.json"
        if not ref.exists() or not new.exists(): out[f"{e}:{f}"] = f"falta: {ref.name if not ref.exists() else new.name}"; continue
        a, b = norm(json.load(open(ref))), norm(json.load(open(new)))
        out[f"{e}:{f}"] = "igual" if a == b else "DIFERENTE"
refs68 = {json.loads(l)["tree"]: json.loads(l) for l in open(D / "data" / "d68" / "e68b.jsonl")}
for f in fams:
    txt = (D / "data" / "d76" / f"e68b_{f}_full75.txt").read_text()
    casos = [json.loads(l) for l in txt.splitlines() if l.startswith("{")][0]["casos"]
    ref = refs68.get(f"{f}_full68", {}).get("casos")
    out[f"e68b:{f}"] = "igual" if norm(ref) == norm(casos) else ("DIFERENTE: " + txt[:300])
json.dump(out, open(D / "data" / "d76" / "comparacao.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
