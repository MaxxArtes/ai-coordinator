"""P-A93: anti-replay do manifesto, aprovacao humana no verificador e manifesto do piloto.
Chaves e segredos inventados; nenhuma chamada de rede."""
import datetime as dt
import importlib.util
import os
import shutil
import sys
from pathlib import Path

import pytest

from ai_coordinator import manifest_auth as MA
from ai_coordinator.manifest_auth import (
    CanonicalAuthorizationManifest, CanonicalSerializationError, Ed25519Signer, HumanOperationalApproval,
    HumanOperationalAuthority, PERMISSION_DISPATCH_OPENROUTER_FREE, SignedAuthorizationManifest,
    TripartiteAuthorizationVerifier, TrustStore, TrustedKeyEntry,
)
from ai_coordinator.openrouter.atomic_quota import AtomicDispatchQuotaStore

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "c" * 40
MODEL = "modelo/teste:free"
NOW = dt.datetime.now(dt.timezone.utc)


def _manifest(aid="auth-a93", scope="esc-a93", ident="operador93", life=dt.timedelta(hours=1), issued=None):
    issued = issued or NOW
    return CanonicalAuthorizationManifest(
        authorization_id=aid, execution_scope_id=scope, code_commit=COMMIT, allowed_models=(MODEL,),
        allowed_modalities=("text",), max_dispatches=3, max_budget_usd=0.0, authorizer_identity=ident,
        authorizer_permissions=(PERMISSION_DISPATCH_OPENROUTER_FREE,), issued_at_utc=issued.isoformat(),
        valid_until_utc=(issued + life).isoformat())


@pytest.fixture()
def env():
    signer = Ed25519Signer.generate("k-a93")
    ts = TrustStore()
    ts.register_key(TrustedKeyEntry(key_id="k-a93", public_key_hex=signer.public_key_hex, identity="operador93",
                                    permissions=[PERMISSION_DISPATCH_OPENROUTER_FREE], status="active",
                                    created_at_utc=NOW.isoformat()))
    auth = HumanOperationalAuthority(authority_secret=b"z" * 32, supervisor_key="sup-inventada-a93")
    principal = auth.issue_session("operador93", supervisor_key="sup-inventada-a93")
    return signer, ts, auth, principal


VARIANTS = ["auth-a93 ", " auth-a93", "auth-a93\t", "auth-a93\n", "auth-a93\u00a0", "auth-a93\u3000",
            "auth-a93\x0b", "auth-a93\x1c", "auth-a93\u2028", "auth\u200ba93"]


@pytest.mark.parametrize("aid", VARIANTS)
def test_authorization_id_com_espaco_ou_invisivel_recusado(aid):
    with pytest.raises(CanonicalSerializationError, match="authorization_id nao pode conter"):
        _manifest(aid=aid)


def test_scope_e_identidade_com_espaco_recusados():
    with pytest.raises(CanonicalSerializationError, match="execution_scope_id nao pode conter"):
        _manifest(scope="esc a93")
    with pytest.raises(CanonicalSerializationError, match="authorizer_identity nao pode ter espacos"):
        _manifest(ident="operador93 ")


def test_variante_em_json_nao_gera_segundo_orcamento(env):
    signer, ts, auth, principal = env
    signed = signer.sign_manifest(_manifest())
    store = AtomicDispatchQuotaStore(db_path=":memory:", human_authority=auth, default_human_session=principal)
    store.register_budget_from_signed_manifest(signed, ts, COMMIT, human_operator_consent=True)
    accepted = 0
    for v in VARIANTS:
        d = signed.to_dict()
        d["manifest"]["authorization_id"] = v
        try:
            store.register_budget_from_signed_manifest(SignedAuthorizationManifest.from_dict(d), ts, COMMIT,
                                                       human_operator_consent=True)
            accepted += 1
        except Exception:
            pass
    assert accepted == 0
    conn = store._get_connection()
    assert conn.execute("SELECT COUNT(*) FROM global_dispatch_budgets").fetchone()[0] == 1


def test_aprovacao_sem_autoridade_nao_conta(env):
    signer, ts, auth, principal = env
    fake = HumanOperationalApproval(
        authorization_id="auth-a93", operator_identity="operador93", session_token="hsess_operador93_" + "0" * 64,
        valid_from_utc=NOW.isoformat(), valid_until_utc=(NOW + dt.timedelta(hours=1)).isoformat(),
        purpose=PERMISSION_DISPATCH_OPENROUTER_FREE, explicit_consent=True, approval_token="e" * 64)
    r = TripartiteAuthorizationVerifier(trust_store=ts).verify(
        signer.sign_manifest(_manifest()), COMMIT, MODEL, human_operator_consent=True, human_approval=fake)
    assert r.is_fully_authorized is False
    assert "no HumanOperationalAuthority" in r.tier3_reason


def test_modo_que_exige_aprovacao(env):
    signer, ts, auth, principal = env
    v = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth)
    r = v.verify(signer.sign_manifest(_manifest(aid="a93-x")), COMMIT, MODEL, human_operator_consent=True,
                 require_human_approval=True)
    assert r.is_fully_authorized is False
    assert "boolean consent flag alone is not accepted" in r.tier3_reason
    ok = v.verify(signer.sign_manifest(_manifest(aid="a93-y")), COMMIT, MODEL, human_operator_consent=True,
                  require_human_approval=True, human_approval=auth.issue_approval(principal, "a93-y"))
    assert ok.is_fully_authorized is True
    with pytest.raises(MA.HumanOperationalAuthorizationError):
        v.verify_and_raise(signer.sign_manifest(_manifest(aid="a93-z")), COMMIT, MODEL,
                          human_operator_consent=True, require_human_approval=True)


def test_consentimento_booleano_marcado_no_motivo(env):
    signer, ts, auth, principal = env
    r = TripartiteAuthorizationVerifier(trust_store=ts).verify(
        signer.sign_manifest(_manifest()), COMMIT, MODEL, human_operator_consent=True)
    assert r.is_fully_authorized is True
    assert "boolean consent only" in r.tier3_reason


@pytest.mark.parametrize("life,ok", [(dt.timedelta(days=29), True), (dt.timedelta(days=31), False),
                                      (dt.timedelta(days=36500), False)])
def test_prazo_maximo_do_manifesto(env, life, ok):
    signer, ts, auth, principal = env
    aid = f"a93-life-{life.days}"
    r = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth).verify(
        signer.sign_manifest(_manifest(aid=aid, life=life)), COMMIT, MODEL, human_operator_consent=True,
        human_approval=auth.issue_approval(principal, aid))
    assert r.is_fully_authorized is ok
    if not ok:
        assert "at most 30 days" in r.tier3_reason


def test_validade_antes_da_emissao_recusada(env):
    signer, ts, auth, principal = env
    # emitido 30 s no futuro (dentro da folga de 60 s) e valido ate 20 s no futuro: janela negativa
    m = _manifest(aid="a93-neg", life=-dt.timedelta(seconds=10), issued=NOW + dt.timedelta(seconds=30))
    r = TripartiteAuthorizationVerifier(trust_store=ts, human_authority=auth).verify(
        signer.sign_manifest(m), COMMIT, MODEL, human_operator_consent=True,
        at_time_utc=NOW, human_approval=auth.issue_approval(principal, "a93-neg", at_time_utc=NOW))
    assert r.is_fully_authorized is False
    assert "validity window" in r.tier3_reason


def test_loja_exige_aprovacao_no_verificador(env, monkeypatch):
    signer, ts, auth, principal = env
    seen = {}
    real = TripartiteAuthorizationVerifier.verify

    def spy(self, *a, **kw):
        seen.update(kw)
        return real(self, *a, **kw)

    monkeypatch.setattr(TripartiteAuthorizationVerifier, "verify", spy)
    store = AtomicDispatchQuotaStore(db_path=":memory:", human_authority=auth, default_human_session=principal)
    store.register_budget_from_signed_manifest(signer.sign_manifest(_manifest(aid="a93-spy")), ts, COMMIT,
                                               human_operator_consent=True)
    assert seen.get("require_human_approval") is True


def _load_pilot(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_piloto_sem_trust_store_nao_confia_na_chave_do_manifesto(tmp_path):
    os.makedirs(tmp_path / "scripts")
    shutil.copy(ROOT / "scripts" / "prepare_pilot_text_call.py", tmp_path / "scripts" / "pp_a93.py")
    mod = _load_pilot(tmp_path / "scripts" / "pp_a93.py", "pp_a93_sem_ts")
    signer = Ed25519Signer.generate("chave-propria-a93")
    signed = signer.sign_manifest(_manifest(ident="qualquer_um")).to_dict()
    ok, msg = mod.validate_authorization_manifest(signed, MODEL, COMMIT)
    assert ok is False
    assert "Trust store ausente" in msg


def test_piloto_legado_marcado_e_recusavel():
    mod = _load_pilot(ROOT / "scripts" / "prepare_pilot_text_call.py", "pp_a93_real")
    legacy = {"target_model": MODEL, "max_budget_usd": 0.0, "code_commit": COMMIT, "authorizer": "qualquer_um",
              "valid_until": (NOW + dt.timedelta(days=1)).isoformat()}
    ok, msg = mod.validate_authorization_manifest(legacy, MODEL, COMMIT)
    assert ok is True and "NÃO assinado" in msg
    ok2, msg2 = mod.validate_authorization_manifest(legacy, MODEL, COMMIT, allow_unsigned_legacy=False)
    assert ok2 is False and "recusado" in msg2
    src = (ROOT / "scripts" / "prepare_pilot_text_call.py").read_text(encoding="utf-8")
    assert "allow_unsigned_legacy=not args.require_signed_manifest" in src
