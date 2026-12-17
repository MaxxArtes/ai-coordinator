"""DUET-048 parte B: estados das credenciais que uma queda (ou disco cheio) entre criar e gravar o arquivo deixa.
Uso: s48_credentials.py TREE OUT"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
TREE, OUT = sys.argv[1], sys.argv[2]
CHILD = r'''
import json, sys, hmac, hashlib
from pathlib import Path
from ai_coordinator.storage import Store
root = Path(sys.argv[1])
r = {}
try:
    st = Store(root)
except Exception as e:
    print(json.dumps({"open": "error", "error": type(e).__name__ + ": " + str(e)[:160]})); sys.exit(0)
r["open"] = "ok"
r["secret_len"] = len(st.supervisor_secret)
r["key_len"] = len(st.supervisor_key or "")
r["oracle_secret_len"] = len(st.oracle.secret)
# um terceiro sem acesso ao arquivo forja o token do oráculo se a chave for vazia
from ai_coordinator import invariants as inv
r["oracle_secret_is_empty"] = (st.oracle.secret == b"" or st.oracle.secret == "")
hw = getattr(st, "human_workspace", None) or getattr(st, "workspace", None)
if hw is not None:
    r["workspace_secret_len"] = len(hw.supervisor_secret)
    r["workspace_key"] = None if hw.supervisor_key is None else len(hw.supervisor_key)
    try:
        hw.issue_session_token("maxx", "")
        r["human_session_with_empty_key"] = "issued"
    except Exception as e:
        r["human_session_with_empty_key"] = "refused: " + type(e).__name__
st2 = Store(root)
r["secret_stable_across_restart"] = st2.supervisor_secret == st.supervisor_secret
r["oracle_secret_stable_across_restart"] = st2.oracle.secret == st.oracle.secret
if hw is not None:
    hw2 = getattr(st2, "human_workspace", None) or getattr(st2, "workspace", None)
    r["workspace_secret_stable_across_restart"] = hw2.supervisor_secret == hw.supervisor_secret
print(json.dumps(r))
'''
CASES = {
  "normal (nada existe)": {},
  "queda antes de gravar o segredo (segredo vazio, sem chave)": {"supervisor.secret": b""},
  "queda antes de criar a chave (segredo ok, sem chave)": {"supervisor.secret": os.urandom(32)},
  "queda antes de gravar a chave (segredo ok, chave vazia)": {"supervisor.secret": os.urandom(32), "supervisor.key": b""},
  "as duas vazias": {"supervisor.secret": b"", "supervisor.key": b""},
  "segredo vazio, chave ok": {"supervisor.secret": b"", "supervisor.key": b"ab" * 32},
}
res = {}
for name, files in CASES.items():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "root"; (root / "auth").mkdir(parents=True)
        for fn, data in files.items():
            p = root / "auth" / fn; p.write_bytes(data); os.chmod(p, 0o600)
        p = subprocess.run([sys.executable, "-c", CHILD, str(root)], capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": str(Path(TREE) / "src")}, timeout=60)
        try:
            res[name] = json.loads(p.stdout.strip().splitlines()[-1])
        except Exception:
            res[name] = {"crash": (p.stderr or p.stdout)[-400:]}
        print(name, "->", res[name])
Path(OUT).parent.mkdir(parents=True, exist_ok=True)
json.dump({"tree": TREE, "cases": res}, open(OUT, "w"), ensure_ascii=False, indent=1)
