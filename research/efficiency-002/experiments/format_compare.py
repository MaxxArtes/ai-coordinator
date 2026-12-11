"""Compare result encodings of the same ToolBroker results (bytes; token estimate = bytes/4)."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parents[1] / "src"), str(ROOT / "prototypes"), str(ROOT / "experiments")]
import fixture  # noqa: E402
from eff002.core import Gateway  # noqa: E402


def main():
    ws = fixture.build(Path(tempfile.mkdtemp()))
    gw = Gateway(Path(tempfile.mkdtemp()), ws)
    rows = []
    s = gw.execute("workspace_search", {"pattern": "RETRY_LIMIT|def compute_tariff|def reconcile"})
    full = json.dumps(s, ensure_ascii=False)
    res = json.dumps(s["result"], ensure_ascii=False)
    comp = "\n".join(f"{p}:{n}: {t}" for p, n, t in s["result"]["hits"])
    rows.append(("search 3 patterns", len(full), len(res), len(comp)))
    sy = gw.execute("workspace_python_symbols", {"path": "pkg/sync/ledger.py"})
    comp = "\n".join(f"{x['start_line']}-{x['end_line']} {x['kind']} {x['name']}"
                     + (f"({', '.join(x['parameters'])})" if "parameters" in x else "") for x in sy["result"]["symbols"])
    rows.append(("outline ledger.py", len(json.dumps(sy)), len(json.dumps(sy["result"])), len(comp)))
    native = (ws / "pkg/sync/ledger.py").read_text()
    numbered = "\n".join(f"{i+1}\t{l}" for i, l in enumerate(native.splitlines()))
    rows.append(("full file ledger.py (native Read-like)", len(numbered), len(numbered), len(numbered)))
    steps = [{"tool": "workspace_read_lines", "parameters": {"path": "pkg/sync/ledger.py", "start_line": a, "end_line": b}}
             for a, b in ((1, 12), (270, 285))]
    rb = gw.execute("read_batch", {"steps": steps})
    comp = "\n".join(f"# {c['result']['path']}:{c['result']['start_line']}\n" +
                     "\n".join(f"{c['result']['start_line']+i}\t{l}" for i, l in enumerate(c['result']['lines']))
                     for c in rb["completed"])
    rows.append(("read_batch 2 ranges", len(json.dumps(rb)), len(json.dumps([c["result"] for c in rb["completed"]])), len(comp)))
    print("| Resultado | JSON com envelope do Broker | JSON só resultado | Compacto | Redução compacto vs envelope |")
    print("|---|---:|---:|---:|---:|")
    for name, a, b, c in rows:
        print(f"| {name} | {a} B (~{a//4} tok) | {b} B | {c} B (~{c//4} tok) | {100*(1-c/a):.0f}% |")
    gw.close()


if __name__ == "__main__":
    main()
