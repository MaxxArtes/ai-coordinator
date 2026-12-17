"""DUET-049 (tokens, sem inferência): quanto da saída da CLI que o agente lê é só formatação.
Roda os comandos reais da CLI e recalcula a mesma saída em JSON compacto. Tokens são ESTIMATIVAS:
(a) bytes/4; (b) peças de pré-tokenização no estilo BPE (palavra com espaço à frente, número de até 3 dígitos,
pontuação, e cada sequência de espaços em branco conta 1), que tende a ficar perto dos tokenizadores reais em JSON.
Uso: t49_output_format.py TREE OUT"""
import json, os, random, re, subprocess, sys, tempfile
from pathlib import Path
TREE, OUT = sys.argv[1], sys.argv[2]
ENV = {**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}
PIECE = re.compile(r"""'(?:[sdmt]|ll|ve|re)| ?[^\W\d_]+| ?\d{1,3}| ?[^\s\w]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+""", re.UNICODE)
WORDS = ("corrigir teste login falha banco sessão revisar módulo cache usuário rota resposta erro pendente "
         "arquivo função parâmetro validação integração deploy configuração token memória fila processo agente "
         "relatório decisão próximo passo verificar medir comparar documentar ajustar limite tempo").split()
rng = random.Random(49)
def text(n): return " ".join(rng.choice(WORDS) for _ in range(n))
def cli(root, *args):
    p = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(root), *args], capture_output=True, text=True, env=ENV, timeout=60)
    return p.returncode, p.stdout
def est(s):
    return {"bytes": len(s.encode()), "tok_bytes4": len(s.encode()) // 4, "tok_pieces": len(PIECE.findall(s))}
res = {"tree": TREE, "commands": {}}
with tempfile.TemporaryDirectory() as td:
    root, proj = Path(td) / "root", Path(td) / "proj"; proj.mkdir()
    ids = []
    for i in range(10):
        rc, out = cli(root, "new", "--project", str(proj), "--goal", text(12)); t = json.loads(out); ids.append(t["id"])
        ck = Path(td) / "ck.json"
        ck.write_text(json.dumps({"summary": text(120), "decisions": [text(15) for _ in range(4)], "changed_files": [f"src/mod{j}.py" for j in range(5)],
                                  "checks": [text(8) for _ in range(3)], "pending": [text(10) for _ in range(3)], "next_step": text(25)}, ensure_ascii=False))
        rc, last_ck = cli(root, "checkpoint", "--task", t["id"], "--revision", str(t["revision"]), "--file", str(ck))
    routes = json.loads(cli(root, "routes")[1]); cat = sorted(routes)[0]
    cmds = {"bootstrap": ["bootstrap", "--project", str(proj)], "resume": ["resume", "--task", ids[-1]],
            "context": ["context", "--project", str(proj)], "routes": ["routes"], "plan": ["plan", "--category", cat],
            "new": ["new", "--project", str(proj), "--goal", text(12)]}
    outs = {k: cli(root, *v) for k, v in cmds.items()}
    outs["checkpoint"] = (0, last_ck)
    for name, (rc, out) in outs.items():
        if rc != 0 or not out.strip().startswith(("{", "[")):
            res["commands"][name] = {"rc": rc, "skipped": out[:120]}; continue
        val = json.loads(out)
        compact = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
        nonull = json.dumps(_ := (lambda f: f(f, val))(lambda f, v: {k: f(f, x) for k, x in v.items() if x not in (None, [], {}, "")} if isinstance(v, dict) else [f(f, x) for x in v] if isinstance(v, list) else v), ensure_ascii=False, separators=(",", ":"))
        cur, cmp_, nn = est(out), est(compact), est(nonull)
        res["commands"][name] = {"current_indent2": cur, "compact": cmp_, "compact_without_empty": nn,
                                 "saving_compact_pct": {k: round(100 * (1 - cmp_[k] / cur[k]), 1) for k in cur},
                                 "saving_compact_without_empty_pct": {k: round(100 * (1 - nn[k] / cur[k]), 1) for k in cur}}
        print(name, cur, "->", cmp_, "->", nn)
tot = lambda key, k: sum(v[key][k] for v in res["commands"].values() if key in v)
res["session_cycle"] = {k: {"current": tot("current_indent2", k), "compact": tot("compact", k), "compact_without_empty": tot("compact_without_empty", k)} for k in ("bytes", "tok_bytes4", "tok_pieces")}
print(json.dumps(res["session_cycle"]))
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
