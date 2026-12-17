"""DUET-093 piloto: validate_authorization_manifest com manifesto legado sem assinatura e com chave
propria quando o trust store falta. Offline: so a funcao de validacao e chamada, nada vai para a rede."""
import sys, os, json, shutil, tempfile, importlib.util, datetime as dt
tree = sys.argv[1]; root = f"/home/claude/{tree}"
sys.path.insert(0, f"{root}/src")
from ai_coordinator.manifest_auth import CanonicalAuthorizationManifest, Ed25519Signer, PERMISSION_DISPATCH_OPENROUTER_FREE
def load(script_path, name):
    spec = importlib.util.spec_from_file_location(name, script_path); mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod
    spec.loader.exec_module(mod); return mod
now = dt.datetime.now(dt.timezone.utc); COMMIT = "b" * 40; MODEL = "modelo/teste:free"
out = []
def rec(case, **kw):
    kw.update(case=case, tree=tree); out.append(kw)
real = load(f"{root}/scripts/prepare_pilot_text_call.py", "pp_real")
legacy = {"target_model": MODEL, "max_budget_usd": 0.0, "code_commit": COMMIT, "authorizer": "qualquer_um",
          "valid_until": (now + dt.timedelta(days=3650)).isoformat()}
ok, msg = real.validate_authorization_manifest(legacy, MODEL, COMMIT)
rec("P1_legado_sem_assinatura", aceito=ok, comprovado=("comprovado" in msg), nao_assinado=("NÃO assinado" in msg))
kw = {}
import inspect
if "allow_unsigned_legacy" in inspect.signature(real.validate_authorization_manifest).parameters:
    ok2, _ = real.validate_authorization_manifest(legacy, MODEL, COMMIT, allow_unsigned_legacy=False)
    rec("P1b_legado_modo_estrito", aceito=ok2)
signer = Ed25519Signer.generate("chave-propria-93")
m = CanonicalAuthorizationManifest(authorization_id="pilot-93", execution_scope_id="esc", code_commit=COMMIT,
    allowed_models=(MODEL,), allowed_modalities=("text",), max_dispatches=1, max_budget_usd=0.0,
    authorizer_identity="qualquer_um", authorizer_permissions=(PERMISSION_DISPATCH_OPENROUTER_FREE,),
    issued_at_utc=now.isoformat(), valid_until_utc=(now + dt.timedelta(hours=1)).isoformat())
signed = signer.sign_manifest(m).to_dict()
ok3, msg3 = real.validate_authorization_manifest(signed, MODEL, COMMIT)
rec("P2_chave_propria_com_trust_store", aceito=ok3)
tmp = tempfile.mkdtemp(prefix="e93p_"); os.makedirs(f"{tmp}/scripts")
shutil.copy(f"{root}/scripts/prepare_pilot_text_call.py", f"{tmp}/scripts/pp.py")
nots = load(f"{tmp}/scripts/pp.py", "pp_sem_ts")
ok4, msg4 = nots.validate_authorization_manifest(signed, MODEL, COMMIT)
rec("P3_chave_propria_sem_trust_store", aceito=ok4, comprovado=("comprovado" in msg4))
shutil.rmtree(tmp)
for o in out: print(json.dumps(o, ensure_ascii=False))
