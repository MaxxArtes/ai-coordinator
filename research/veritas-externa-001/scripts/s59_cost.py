"""DUET-059 · custo do modo estrito: verify_grant e resolve_cli_principal com e sem chave humana (medicao fisica, CPU local)."""
import base64, json, os, statistics, sys, tempfile, time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
os.environ["AI_COORDINATOR_ROLE"] = "coordinator"
from ai_coordinator import human_authority as ha
from ai_coordinator.storage import Store, get_trusted_kernel_identity
out = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 500
base = Path(tempfile.mkdtemp(prefix="s59-")); root = base / "root"; proj = base / "p"; proj.mkdir()
s = Store(root); me = get_trusted_kernel_identity()
def med(fn, n):
    xs = []
    for _ in range(n):
        t = time.perf_counter(); fn(); xs.append((time.perf_counter() - t) * 1e6)
    xs.sort(); return dict(median_us=round(statistics.median(xs), 1), p95_us=round(xs[int(0.95 * len(xs)) - 1], 1))
res = {"n": N}
res["resolve_sem_chave"] = med(lambda: s.resolve_cli_principal(), N)
k = Ed25519PrivateKey.generate()
pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
(root / "auth").mkdir(exist_ok=True); (root / "auth" / "human_ed25519.pub").write_text(pub)
body = {"kind": "human_grant", "v": 1, "grant_id": "g", "owner": me, "ops": ["human_workspace"], "projects": [str(proj)], "not_before": time.time() - 1, "expires": time.time() + 3600}
env = {"body": body, "sig": base64.b64encode(k.sign(ha.canon(body))).decode()}
gp = base / "g.json"; gp.write_text(json.dumps(env))
res["verify_grant"] = med(lambda: ha.verify_grant(root, env, owner=me, op="human_workspace", project=str(proj)), N)
res["resolve_com_chave_e_concessao"] = med(lambda: s.resolve_cli_principal(human_grant=str(gp), project=str(proj)), N)
revp = root / "auth" / "human_revocations.jsonl"
with revp.open("w") as fh:
    for i in range(1000):
        b = {"kind": "human_revoke", "grant_id": f"r{i}"}
        fh.write(json.dumps({"body": b, "sig": base64.b64encode(k.sign(ha.canon(b))).decode()}) + "\n")
res["verify_grant_com_1000_revogacoes"] = med(lambda: ha.verify_grant(root, env, owner=me, op="human_workspace", project=str(proj)), max(20, N // 10))
json.dump(res, open(out, "w"), indent=1); print(json.dumps(res))
