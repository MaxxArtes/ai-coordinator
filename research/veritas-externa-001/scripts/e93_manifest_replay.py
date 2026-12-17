"""DUET-093 experimento: reuso de manifesto assinado (espacos no authorization_id) e
tier 3 sem aprovacao no verificador direto. Chaves e segredos inventados; sem rede."""
import sys, json, datetime as dt, uuid
from ai_coordinator.manifest_auth import (CanonicalAuthorizationManifest, Ed25519Signer, TrustStore,
    TrustedKeyEntry, HumanOperationalAuthority, HumanOperationalApproval, SignedAuthorizationManifest,
    TripartiteAuthorizationVerifier, PERMISSION_DISPATCH_OPENROUTER_FREE)
from ai_coordinator.openrouter.atomic_quota import AtomicDispatchQuotaStore
tree = sys.argv[1]
now = dt.datetime.now(dt.timezone.utc)
COMMIT = "a" * 40
signer = Ed25519Signer.generate("k-teste-93")
ts = TrustStore()
ts.register_key(TrustedKeyEntry(key_id="k-teste-93", public_key_hex=signer.public_key_hex, identity="operador93",
    permissions=[PERMISSION_DISPATCH_OPENROUTER_FREE], status="active", created_at_utc=now.isoformat()))
auth = HumanOperationalAuthority(authority_secret=b"s" * 32, supervisor_key="sup-inventada")
principal = auth.issue_session("operador93", supervisor_key="sup-inventada")

def manifest(aid, years=0, maxd=3):
    return CanonicalAuthorizationManifest(authorization_id=aid, execution_scope_id="esc-93", code_commit=COMMIT,
        allowed_models=("modelo/teste:free",), allowed_modalities=("text",), max_dispatches=maxd, max_budget_usd=0.0,
        authorizer_identity="operador93", authorizer_permissions=(PERMISSION_DISPATCH_OPENROUTER_FREE,),
        issued_at_utc=now.isoformat(), valid_until_utc=(now + dt.timedelta(hours=1, days=365 * years)).isoformat())

def variant(signed, aid):
    d = signed.to_dict(); d["manifest"]["authorization_id"] = aid
    return SignedAuthorizationManifest.from_dict(d)

out = []
def rec(case, **kw):
    kw.update(case=case, tree=tree); out.append(kw)

signed = signer.sign_manifest(manifest("auth-93"))
VARS = ["auth-93 ", " auth-93", "auth-93\t", "auth-93\n", "\tauth-93", "auth-93\r", "auth-93\x0b", "auth-93\x0c",
        "auth-93\u00a0", "auth-93\u2003", "auth-93\u3000", "auth-93  ", "  auth-93  ", "auth-93\x1c", "auth-93\u2028",
        "auth-93\x85", "auth-93\u200a", "auth-93\u205f", "auth-93\u1680", "auth-93 \t\n"]

# R1/R2: loja com principal padrao (aprovacao emitida automaticamente)
st = AtomicDispatchQuotaStore(db_path=":memory:", human_authority=auth, default_human_session=principal)
b0 = st.register_budget_from_signed_manifest(signed, ts, COMMIT, human_operator_consent=True)
try:
    st.register_budget_from_signed_manifest(signed, ts, COMMIT, human_operator_consent=True); rep = "aceito"
except Exception as e:
    rep = type(e).__name__
rec("R1_mesmo_manifesto_duas_vezes", primeira=b0 is not None, segunda=rep)
ok = 0; budgets = [b0]
for v in VARS:
    try:
        budgets.append(st.register_budget_from_signed_manifest(variant(signed, v), ts, COMMIT, human_operator_consent=True)); ok += 1
    except Exception as e:
        pass
disp = 0
for b in budgets:
    for i in range(10):
        try:
            st.acquire_reservation(b, f"att-{uuid.uuid4().hex[:6]}", i, "modelo/teste:free"); disp += 1
        except Exception:
            break
rec("R2_variantes_espaco_loja_principal", variantes=len(VARS), aceitas=ok, orcamentos=len(budgets), envios_reservados=disp, limite_assinado=3)

# R3: uma unica aprovacao humana explicita reutilizada nas variantes
st2 = AtomicDispatchQuotaStore(db_path=":memory:", human_authority=auth)
appr = auth.issue_approval(principal, "auth-93")
st2.register_budget_from_signed_manifest(signed, ts, COMMIT, human_operator_consent=True, human_approval=appr)
ok3 = 0
for v in VARS:
    try:
        st2.register_budget_from_signed_manifest(variant(signed, v), ts, COMMIT, human_operator_consent=True, human_approval=appr); ok3 += 1
    except Exception:
        pass
rec("R3_uma_aprovacao_reusada", variantes=len(VARS), aceitas=ok3)

# R4: verificador direto, consentimento booleano sem aprovacao
ver = TripartiteAuthorizationVerifier(trust_store=ts)
s4 = signer.sign_manifest(manifest("auth-93-r4"))
r = ver.verify(s4, COMMIT, "modelo/teste:free", human_operator_consent=True)
rec("R4_verificador_so_booleano", autorizado=r.is_fully_authorized, motivo=r.tier3_reason)
import inspect
if "require_human_approval" in inspect.signature(ver.verify).parameters:
    r = TripartiteAuthorizationVerifier(trust_store=ts).verify(signer.sign_manifest(manifest("auth-93-r4b")), COMMIT, "modelo/teste:free",
        human_operator_consent=True, require_human_approval=True)
    rec("R4b_modo_que_exige_aprovacao", autorizado=r.is_fully_authorized)

# R5: verificador direto com aprovacao falsificada e sem autoridade
fake = HumanOperationalApproval(authorization_id="auth-93-r5", operator_identity="operador93", session_token="hsess_operador93_" + "0" * 64,
    valid_from_utc=now.isoformat(), valid_until_utc=(now + dt.timedelta(hours=1)).isoformat(), purpose=PERMISSION_DISPATCH_OPENROUTER_FREE,
    explicit_consent=True, approval_token="f" * 64)
s5 = signer.sign_manifest(manifest("auth-93-r5"))
r = TripartiteAuthorizationVerifier(trust_store=ts).verify(s5, COMMIT, "modelo/teste:free", human_operator_consent=True, human_approval=fake)
rec("R5_aprovacao_falsa_sem_autoridade", autorizado=r.is_fully_authorized, motivo=r.tier3_reason)
r = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth).verify(signer.sign_manifest(manifest("auth-93-r5")), COMMIT, "modelo/teste:free", human_operator_consent=True, human_approval=fake)
rec("R5b_aprovacao_falsa_com_autoridade", autorizado=r.is_fully_authorized)

# R6: cache de replay do verificador direto com variantes
ver6 = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth)
s6 = signer.sign_manifest(manifest("auth-93-r6"))
a6 = auth.issue_approval(principal, "auth-93-r6")
okv = 0; tot = 0; recusadas_leitura = 0
for v in ["auth-93-r6"] + [x.replace("auth-93", "auth-93-r6") for x in VARS]:
    tot += 1
    try:
        rr = ver6.verify(variant(s6, v), COMMIT, "modelo/teste:free", human_operator_consent=True, human_approval=a6)
        okv += rr.is_fully_authorized
    except Exception:
        recusadas_leitura += 1
rec("R6_cache_replay_verificador", tentativas=tot, autorizadas=okv, recusadas_na_leitura=recusadas_leitura)

# R7: manifesto valido por 100 anos
s7 = signer.sign_manifest(manifest("auth-93-r7", years=100))
a7 = auth.issue_approval(principal, "auth-93-r7")
r = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth).verify(s7, COMMIT, "modelo/teste:free", human_operator_consent=True, human_approval=a7)
rec("R7_validade_100_anos", autorizado=r.is_fully_authorized)
for o in out:
    print(json.dumps(o, ensure_ascii=False))
