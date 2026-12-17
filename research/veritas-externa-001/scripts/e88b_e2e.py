"""DUET-088 E4: ponta a ponta pelo run_worker real, com um worker de mentira que fala JSON (cliente
openrouter, o mesmo caminho de resposta do claude). Mede o status e o result.md gravado.

Uso: python3 -I -B e88b_e2e.py <raiz_da_arvore> [rotulo]  -> uma linha JSON por caso.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator.cli import run_worker  # noqa: E402
from ai_coordinator.storage import Store  # noqa: E402

CODE = [
    ("C1", "token = self.auth.verify(request)\nreturn token\n"),
    ("C2", "def login(password: str) -> bool:\n    return check(password)\n"),
    ("C3", 'api_key = os.environ["API_KEY"]\n'),
    ("C7", 'pw = "password=hunter22\\"x"\nprint(pw)\n'),
    ("C8", "Para trocar a senha: abra Configurações > Conta.\n"),
    ("C9", "x = 1\nfor i in range(10):\n    x += i\n"),
]
linha = "linha de resposta util 0123456789\n"
CODE += [("G100k", (linha * 3000)[:100_000])]

base = Path(tempfile.mkdtemp(prefix="e88b_")).resolve()
project = base / "project"
project.mkdir()
store = Store(root=base / "coord")
for cid, body in CODE:
    task = store.new(goal="DUET-088 E4 " + cid, project=str(project))
    ans = base / f"ans_{cid}.json"
    ans.write_text(json.dumps({"result": body, "usage": {"total_tokens": 3}}), encoding="utf-8")
    worker = base / f"worker_{cid}.py"
    worker.write_text("import sys\nsys.stdin.read()\nsys.stdout.write(open(%r, encoding='utf-8').read())\n" % str(ans),
                      encoding="utf-8")
    inp = base / f"in_{cid}.md"
    inp.write_text("Pergunta curta.", encoding="utf-8")
    cfg = {
        "limits": {"input_chars": 5000, "output_chars": 5000, "worker_calls_per_task": 5, "attempts_per_run": 1,
                   "timeout_seconds": 30, "max_memory_bytes": 512 * 1024 * 1024, "max_processes": 8},
        "security": {},
        "availability": {"enabled": False},
        "routes": {"general": {"candidates": [{"client": "openrouter", "model": "m-e88", "plain_prompt": True}]}},
        "launchers": {"openrouter": [sys.executable, str(worker)]},
    }
    try:
        res = run_worker(store=store, config=cfg, ident=task["id"], category="general", input_file=str(inp))
        status = res.get("status")
        out = res.get("output_file")
        gravado = Path(out).read_text(encoding="utf-8") if out and os.path.isfile(out) else None
        erro = None if status == "complete" else str([a.get("error") for a in res.get("attempts", [])])[:200]
    except Exception as exc:  # noqa: BLE001
        status, gravado, erro = "excecao", None, repr(exc)[:200]
    print(json.dumps({"arvore": LABEL, "e": "E4", "item": cid, "status": status,
                      "result_md": None if gravado is None else ("igual" if gravado.strip() == body.strip() else "alterado"),
                      "gravado": None if gravado is None else gravado[:120], "erro": erro}, ensure_ascii=False))
