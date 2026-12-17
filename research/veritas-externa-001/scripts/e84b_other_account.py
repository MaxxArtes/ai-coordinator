"""DUET-084b: outra conta do mesmo computador le o banco e as copias de seguranca do coordenador?
Simula uma pasta pessoal 0755 (padrao em varias distribuicoes) e le como a conta 'nobody'.

Uso (como root no contêiner): python3 e84b_other_account.py <arvore> <rotulo>
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

tree, label = sys.argv[1], sys.argv[2]
base = Path(f"/tmp/vx84home_{label}")
shutil.rmtree(base, ignore_errors=True)
base.mkdir(mode=0o755)
os.chmod(base, 0o755)
proj = base / "proj"; proj.mkdir()
env = proj / ".env"; env.write_text("API_KEY=sk-live-abcdef1234567890abcd\n"); os.chmod(env, 0o644)
setup = f'''
import os
from ai_coordinator.storage import Store
s = Store("{base}/root")
t = s.new("{proj}", "objetivo com detalhe interno")
s.create_plan_revision(t["id"], nodes=[{{"node_id": "a", "title": "A"}}], edges=[], summary="A")
r = s.record_resource_intent(t["id"], 1, "file", "{env}", "modify", idempotency_key="k")
print(r.metadata.get("backup_path"))
s.db.close()
'''
envv = {"PATH": "/usr/bin:/bin", "PYTHONPATH": f"{tree}/src", "HOME": str(base)}
bp = subprocess.run([sys.executable, "-c", setup], env=envv, capture_output=True, text=True).stdout.strip()
probe = f'''
import sqlite3, json
out = {{}}
try:
    out["copia"] = "sk-live" in open("{bp}").read()
except Exception as e:
    out["copia"] = type(e).__name__
try:
    dados = b""
    for nome in ("coordination.sqlite", "coordination.sqlite-wal"):
        try:
            dados += open("{base}/root/" + nome, "rb").read()
        except FileNotFoundError:
            pass
    out["banco"] = b"objetivo com detalhe interno" in dados
except Exception as e:
    out["banco"] = type(e).__name__
print(json.dumps(out))
'''
r = subprocess.run(["/usr/sbin/runuser", "-u", "nobody", "--", sys.executable, "-c", probe], capture_output=True, text=True,
                   env={"PATH": "/usr/bin:/bin"})
res = json.loads(r.stdout.strip() or "{}")
res.update({"arvore": label, "modo_raiz": oct(os.stat(base / "root").st_mode & 0o777)})
print(json.dumps(res, ensure_ascii=False))
shutil.rmtree(base, ignore_errors=True)
