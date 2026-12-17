"""DUET-084: a limpeza de segredos dos metadados do livro de recursos mutila a copia informada em backup_content?
E a copia automatica do arquivo (com o segredo cru) fica no disco depois da compensacao?

Uso: PYTHONPATH=<arvore>/src python3 e84_backup_scrub.py <rotulo>
"""
import json, os, sys, tempfile
from pathlib import Path
from ai_coordinator.storage import Store

ENV = "API_KEY=sk-live-abcdef1234567890abcd\nDEBUG=1\n"
JSN = '{"user": "app", "password": "hunter2-muito-secreta"}\n'
TXT = "linha comum sem segredo\n"


def run(name, conteudo, via_content):
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        proj = d / "proj"; proj.mkdir()
        f = proj / "config.txt"; f.write_text(conteudo)
        s = Store(d / "root")
        t = s.new(str(proj), "objetivo"); tid = t["id"]
        s.create_plan_revision(tid, nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
        meta = {"backup_content": conteudo} if via_content else None
        out = {"cenario": name}
        r = s.record_resource_intent(tid, 1, "file", str(f), "modify", idempotency_key="k", metadata=meta)
        row = s.db.execute("SELECT metadata FROM resource_ledger WHERE id=?", (r.id,)).fetchone()
        md = json.loads(row[0] or "{}")
        bp = md.get("backup_path")
        if via_content:
            guardado = md.get("backup_content")
            if guardado is None and bp and os.path.isfile(bp):
                guardado = Path(bp).read_text()
            out["guardado_igual"] = guardado == conteudo
        else:
            out["guardado_igual"] = None
        if bp and os.path.isfile(bp):
            out["modo_copia"] = oct(os.stat(bp).st_mode & 0o777)
            out["modo_pasta"] = oct(os.stat(os.path.dirname(bp)).st_mode & 0o777)
        f.write_text("versao do worker\n")
        s.confirm_resource_applied(r.id)
        try:
            s.prepare_resource_compensation(r.id)
            s.apply_resource_compensation_step(r.id)
            out["compensacao"] = "feita"
        except Exception as exc:
            out["compensacao"] = "erro:" + type(exc).__name__
        atual = f.read_text()
        out["restaurado_igual"] = atual == conteudo
        out["arquivo_mutilado"] = atual not in (conteudo, "versao do worker\n")
        crua = False
        if bp and os.path.isfile(bp):
            txt = Path(bp).read_text()
            crua = ("sk-live" in txt) or ("hunter2" in txt)
        out["copia_crua_no_disco_depois"] = crua
        backups = list((d / "root" / "backups").glob("*")) if (d / "root" / "backups").exists() else []
        out["copias_no_disco"] = len(backups)
        s.db.close()
        return out


CASES = [
    ("K0_texto_comum_backup_content", TXT, True),
    ("K1_env_backup_content", ENV, True),
    ("K2_json_senha_backup_content", JSN, True),
    ("K3_env_copia_automatica", ENV, False),
    ("K4_json_copia_automatica", JSN, False),
]

if __name__ == "__main__":
    label = sys.argv[1]
    for c in CASES:
        o = run(*c)
        o["arvore"] = label
        print(json.dumps(o, ensure_ascii=False))
