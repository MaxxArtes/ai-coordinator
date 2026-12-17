"""DUET-080: no modo estrito, a compensacao irreversivel de recurso protegido exige concessao humana?

Uso: PYTHONPATH=<arvore>/src python3 e80_compensation_grant.py <rotulo>
Cenarios (cada um em raiz nova):
 S0 modo normal, sem papel, authorized=True            -> referencia (arquivo apagado e esperado)
 S1 modo estrito, sem papel, sem concessao, authorized  -> pergunta da missao
 S2 modo estrito, papel worker, authorized              -> controle (P-L72 recusa)
 S3 modo estrito, concessao valida p/ o projeto         -> deve funcionar
 S4 modo estrito, concessao de outro projeto            -> deve recusar
 S5 modo estrito, concessao com outra operacao          -> deve recusar
 S6 modo estrito, recurso nao protegido, sem concessao  -> deve funcionar (nada muda)
"""
import base64, json, os, pwd, sys, tempfile, time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization
from ai_coordinator.storage import Store
from ai_coordinator import human_authority as ha

OP_NEW = getattr(ha, "OP_RESOURCE_COMPENSATE", "resource_compensate")


def run(name, strict, role, grant_spec, protected):
    os.environ.pop("AI_COORDINATOR_ROLE", None)
    os.environ.pop("AI_COORDINATOR_HUMAN_GRANT", None)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        s = Store(d / "root")
        proj = d / "proj"; proj.mkdir()
        other = d / "outro"; other.mkdir()
        t = s.new(str(proj), "objetivo")
        s.create_plan_revision(t["id"], nodes=[{"node_id": "a", "title": "A"}], edges=[], summary="A")
        f = proj / "importante.txt"
        r = s.record_resource_intent(t["id"], 1, "file", str(f), "create", idempotency_key="k",
                                     requires_authorization=protected)
        f.write_text("dado importante")
        s.confirm_resource_applied(r.id)
        if strict:
            hk = ed25519.Ed25519PrivateKey.generate()
            (s.root / "auth").mkdir(parents=True, exist_ok=True)
            raw = hk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            (s.root / "auth" / "human_ed25519.pub").write_text(base64.b64encode(raw).decode() + "\n")
            if grant_spec:
                ops, projs = grant_spec
                projs = [str((proj if p == "proj" else other).resolve()) for p in projs]
                t0 = time.time()
                b = {"kind": "human_grant", "v": 1, "grant_id": "g80", "owner": pwd.getpwuid(os.getuid()).pw_name,
                     "ops": ops, "projects": projs, "not_before": t0 - 1, "expires": t0 + 3600}
                gp = d / "g.json"
                gp.write_text(json.dumps({"body": b, "sig": base64.b64encode(hk.sign(ha.canon(b))).decode()}))
                os.environ["AI_COORDINATOR_HUMAN_GRANT"] = str(gp)
        if role:
            os.environ["AI_COORDINATOR_ROLE"] = role
        try:
            s.prepare_resource_compensation(r.id, authorized=True)
            s.apply_resource_compensation_step(r.id, authorized=True)
            outcome = "aceito"
        except Exception as exc:
            outcome = "recusado:" + type(exc).__name__
        finally:
            os.environ.pop("AI_COORDINATOR_ROLE", None)
        st = s.list_resources(t["id"])[0].status
        s.db.close()
        return {"cenario": name, "resultado": outcome, "arquivo_existe": f.exists(), "estado": st}


CASES = [
    ("S0_normal_sem_papel", False, None, None, True),
    ("S1_estrito_sem_papel_sem_concessao", True, None, None, True),
    ("S2_estrito_worker", True, "worker", None, True),
    ("S3_estrito_concessao_valida", True, None, ([OP_NEW], ["proj"]), True),
    ("S4_estrito_concessao_outro_projeto", True, None, ([OP_NEW], ["outro"]), True),
    ("S5_estrito_concessao_outra_operacao", True, None, (["human_workspace"], ["proj"]), True),
    ("S6_estrito_recurso_nao_protegido", True, None, None, False),
]

if __name__ == "__main__":
    label = sys.argv[1]
    for c in CASES:
        out = run(*c)
        out["arvore"] = label
        print(json.dumps(out, ensure_ascii=False))
