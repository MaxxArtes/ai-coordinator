"""NEW-01 lab: replay of an equivalent authorization in the anti-replay ledger.

Run: python -I new01_replay_lab.py [--variant original|reject|normalize|canonical] [--json OUT]
Uses only synthetic keys generated in a temp dir. No network.
"""
from __future__ import annotations

import argparse, dataclasses, datetime as dt, hashlib, json, os, sqlite3, sys, tempfile, threading, unicodedata
import ai_coordinator
from ai_coordinator.manifest_auth import (
    CanonicalAuthorizationManifest, SignedAuthorizationManifest, Ed25519Signer, TrustStore, TrustedKeyEntry,
    HumanOperationalAuthority, PERMISSION_DISPATCH_OPENROUTER_FREE, PERMISSION_AUDIT_VERIFY, KEY_STATUS_ACTIVE,
)
from ai_coordinator.openrouter import atomic_quota as aq

COMMIT = "1a0adb93ad5c4ebe755beb3d6b07dccfc43eeb92"
AUTH_ID_RE = __import__("re").compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")

# ---------------------------------------------------------------- candidate fixes

def _replay_key(manifest: CanonicalAuthorizationManifest) -> str:
    return manifest.to_canonical_dict()["authorization_id"]


def install(variant: str) -> None:
    orig = aq.AtomicDispatchQuotaStore.register_budget_from_signed_manifest
    if getattr(aq, "_correctio_variant", None):
        raise RuntimeError("already patched")
    aq._correctio_variant = variant
    if variant == "original":
        return

    def wrapped(self, signed_manifest, *a, **kw):
        m = signed_manifest.manifest
        raw = m.authorization_id
        if variant == "reject":
            # strategy A: refuse any id that is not already in its canonical, restricted form
            if not isinstance(raw, str) or not AUTH_ID_RE.fullmatch(raw):
                raise aq.QuotaSecurityError(f"authorization_id rejected: non-canonical form {raw!r}")
            return orig(self, signed_manifest, *a, **kw)
        if variant == "normalize":
            # strategy B: rebuild the manifest with the canonical (signed) id before storing
            canon = dataclasses.replace(m, authorization_id=_replay_key(m))
            signed_manifest = SignedAuthorizationManifest(manifest=canon, signature=signed_manifest.signature)
            return orig(self, signed_manifest, *a, **kw)
        if variant == "canonical":
            # strategy C: replay identity = sha256 of the signed canonical bytes, enforced by a UNIQUE index
            conn = self._get_connection()
            conn.execute("CREATE TABLE IF NOT EXISTS consumed_authorization_digests (canonical_sha256 TEXT PRIMARY KEY, authorization_id TEXT NOT NULL UNIQUE)")
            digest = m.canonical_sha256()
            key = _replay_key(m)
            budget_id = None
            # Same transaction: run original insert path inside a savepoint-like wrapper.
            # We emulate by inserting the digest first under BEGIN IMMEDIATE and rolling back on failure.
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute("INSERT INTO consumed_authorization_digests VALUES (?, ?)", (digest, key))
            except sqlite3.IntegrityError as err:
                conn.execute("ROLLBACK;")
                raise aq.PersistentReplayAttackError(f"canonical replay blocked: {err}") from err
            conn.execute("COMMIT;")
            try:
                budget_id = orig(self, signed_manifest, *a, **kw)
            except Exception:
                conn.execute("DELETE FROM consumed_authorization_digests WHERE canonical_sha256 = ?", (digest,))
                conn.commit()
                raise
            return budget_id
        raise ValueError(variant)

    aq.AtomicDispatchQuotaStore.register_budget_from_signed_manifest = wrapped

# ---------------------------------------------------------------- fixture

class Fixture:
    def __init__(self, tmp: str) -> None:
        self.tmp = tmp
        self.now = dt.datetime.now(dt.timezone.utc)
        self.db_path = os.path.join(tmp, "quota.db")
        self.signer = Ed25519Signer.generate(key_id="ed25519:synthetic_correctio")
        self.ts = TrustStore(store_path=os.path.join(tmp, "trust.json"))
        self.ts.register_key(TrustedKeyEntry(
            key_id="ed25519:synthetic_correctio", public_key_hex=self.signer.public_key_hex,
            identity="synthetic_operator", permissions=[PERMISSION_DISPATCH_OPENROUTER_FREE, PERMISSION_AUDIT_VERIFY],
            status=KEY_STATUS_ACTIVE, created_at_utc=self.now.isoformat(),
            expires_at_utc=(self.now + dt.timedelta(days=1)).isoformat()))
        self.ts.save_to_file()
        self.authority = HumanOperationalAuthority(supervisor_key="synthetic-supervisor")
        self.principal = self.authority.issue_session(owner_id="synthetic_operator", supervisor_key="synthetic-supervisor")

    def store(self) -> aq.AtomicDispatchQuotaStore:
        return aq.AtomicDispatchQuotaStore(db_path=self.db_path, default_trust_store=self.ts, expected_commit=COMMIT,
                                           human_authority=self.authority, default_human_principal=self.principal)

    def signed(self, auth_id: str = "auth-correctio-001") -> SignedAuthorizationManifest:
        m = CanonicalAuthorizationManifest(
            authorization_id=auth_id, execution_scope_id="scope-correctio", code_commit=COMMIT,
            allowed_models=("liquid/lfm-3-1.7b:free",), allowed_modalities=("text",), max_dispatches=1,
            max_budget_usd=0.0, authorizer_identity="synthetic_operator",
            authorizer_permissions=(PERMISSION_DISPATCH_OPENROUTER_FREE,),
            issued_at_utc=(self.now - dt.timedelta(minutes=5)).isoformat(),
            valid_until_utc=(self.now + dt.timedelta(hours=1)).isoformat())
        return self.signer.sign_manifest(m)


def variant_of(signed: SignedAuthorizationManifest, new_id: str) -> SignedAuthorizationManifest:
    """Same signature bytes, different raw authorization_id: no signing key used."""
    d = signed.to_dict()
    d["manifest"]["authorization_id"] = new_id
    return SignedAuthorizationManifest.from_dict(d)


def register(store, s):
    return store.register_budget_from_signed_manifest(signed_manifest=s, trust_store=store_ts[0], expected_commit=COMMIT,
                                                      human_operator_consent=True)

store_ts = [None]

EQUIVALENTS = [" {i}", "{i} ", "\t{i}", "{i}\n", " {i}", "　{i}", "{i} ", "​{i}", "{i}\u0085"]


def run(variant: str) -> dict:
    install(variant)
    out = {"variant": variant, "ai_coordinator_file": ai_coordinator.__file__,
           "atomic_quota_sha256": hashlib.sha256(open(aq.__file__, "rb").read()).hexdigest(),
           "python": sys.version.split()[0], "cases": []}
    with tempfile.TemporaryDirectory(prefix="correctio_new01_") as tmp:
        fx = Fixture(tmp); store_ts[0] = fx.ts
        base = fx.signed()
        st = fx.store()
        register(st, base)
        for tpl in EQUIVALENTS:
            raw = tpl.format(i=base.manifest.authorization_id)
            case = {"raw_id": repr(raw), "same_canonical_sha": None, "result": None}
            try:
                v = variant_of(base, raw)
                case["same_canonical_sha"] = v.manifest.canonical_sha256() == base.manifest.canonical_sha256()
                register(st, v)
                case["result"] = "ACCEPTED_SECOND_BUDGET"
            except Exception as e:  # noqa: BLE001
                case["result"] = f"{type(e).__name__}"
            out["cases"].append(case)
        # persistence after restart: new process-like store on same db
        st2 = fx.store()
        try:
            register(st2, variant_of(base, " " + base.manifest.authorization_id + " "))
            out["after_restart"] = "ACCEPTED_SECOND_BUDGET"
        except Exception as e:  # noqa: BLE001
            out["after_restart"] = type(e).__name__
        # concurrency: 16 threads, distinct equivalents of a fresh id
        fresh = fx.signed("auth-correctio-conc")
        results = []
        def worker(k):
            s = fx.store()
            raw = (" " * (k % 4)) + fresh.manifest.authorization_id + ("\t" * (k // 4))
            try:
                register(s, variant_of(fresh, raw)); results.append("ok")
            except Exception as e:  # noqa: BLE001
                results.append(type(e).__name__)
        th = [threading.Thread(target=worker, args=(k,)) for k in range(16)]
        [t.start() for t in th]; [t.join() for t in th]
        out["concurrency_16"] = {r: results.count(r) for r in set(results)}
        # control: a genuinely different authorization must still be accepted
        try:
            register(fx.store(), fx.signed("auth-correctio-002")); out["control_distinct_accepted"] = True
        except Exception as e:  # noqa: BLE001
            out["control_distinct_accepted"] = type(e).__name__
        con = sqlite3.connect(fx.db_path)
        out["budgets_rows"] = con.execute("SELECT count(*) FROM global_dispatch_budgets").fetchone()[0]
        out["distinct_canonical_in_budgets"] = con.execute("SELECT count(DISTINCT canonical_sha256) FROM global_dispatch_budgets").fetchone()[0]
        con.close()
    out["double_spend"] = out["budgets_rows"] > out["distinct_canonical_in_budgets"]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--variant", default="original"); ap.add_argument("--json")
    a = ap.parse_args()
    r = run(a.variant)
    txt = json.dumps(r, indent=1, ensure_ascii=True)
    if a.json:
        open(a.json, "w").write(txt)
    print(txt)
