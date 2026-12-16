"""SESSIONIS 001 · protótipo isolado de continuidade de autenticação MCP entre mensagens (pesquisa).

Não é código operacional e não toca src/. Cinco opções com o mesmo contrato `check(req) -> (ok, motivo)`:
  O1 TotpEveryCall      TOTP a cada chamada privilegiada (linha de base estrita)
  O2 BearerTranscript   identificador portador sem vínculo, que o cliente reenvia lendo da conversa
  O3 StatelessSigned    token assinado (HMAC) com TTL, sem estado no servidor
  O4 OpaqueBound        identificador opaco; servidor guarda só SHA-256; vínculo a operador + instância de
                        cliente; TTL absoluto e ocioso; revogação por sessão e por operador; rotação
  O5 OpaqueBoundPoP     O4 + prova de posse por requisição: HMAC(chave da sessão, contador‖ferramenta‖args)
                        com contador estritamente crescente (anti-replay)
Liberação/execução (escopo `execute`/`release`) exige aprovação de passo-a-mais: o operador confirma um
TOTP no servidor, que emite uma aprovação de uso único ligada ao digest da ação e com TTL curto. O código
TOTP é consumido (o mesmo passo de 30 s não vale duas vezes) e há limite de tentativas. O servidor não
guarda TOTP nem identificador em claro; o log passa por um redator.
"""
from __future__ import annotations

import base64, hashlib, hmac, json, os, secrets, struct, time
from dataclasses import dataclass, field

READ, EXEC, RELEASE = "read", "execute", "release"
PRIV = {EXEC, RELEASE}


def totp(secret: bytes, t: float, step=30, digits=6, algo=hashlib.sha1) -> str:
    """RFC 6238 (HOTP sobre contador de tempo)."""
    c = struct.pack(">Q", int(t // step))
    d = hmac.new(secret, c, algo).digest()
    o = d[-1] & 0x0F
    code = (struct.unpack(">I", d[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def digest(tool: str, args: dict) -> str:
    return hashlib.sha256((tool + "\x00" + json.dumps(args, sort_keys=True)).encode()).hexdigest()


class Log:
    """Log com redação: nada que pareça segredo da sessão ou TOTP é escrito."""

    def __init__(self):
        self.lines: list[str] = []
        self.secrets: set[str] = set()

    def protect(self, s: str):
        self.secrets.add(s)

    def write(self, msg: str):
        for s in self.secrets:
            if s and s in msg:
                msg = msg.replace(s, "[redigido]")
        self.lines.append(msg)


@dataclass
class TotpGate:
    secret: bytes
    max_fail: int = 5
    used_steps: set = field(default_factory=set)
    fails: int = 0
    locked_until: float = 0.0

    def verify(self, code: str, now: float) -> tuple[bool, str]:
        if now < self.locked_until:
            return False, "totp_locked"
        for w in (0, -30):                     # tolera um passo de atraso
            step = int((now + w) // 30)
            if hmac.compare_digest(totp(self.secret, now + w), str(code)):
                if step in self.used_steps:
                    return False, "totp_reused"
                self.used_steps.add(step)
                self.fails = 0
                return True, ""
        self.fails += 1
        if self.fails >= self.max_fail:
            self.locked_until, self.fails = now + 300, 0
        return False, "totp_wrong"


@dataclass
class Approvals:
    ttl: float = 300.0
    rec: dict = field(default_factory=dict)    # approval_id_hash -> (session_hash, digest, scope, exp, used)

    def issue(self, sess_hash: str, dg: str, scope: str, now: float) -> str:
        aid = secrets.token_urlsafe(24)
        self.rec[hashlib.sha256(aid.encode()).hexdigest()] = [sess_hash, dg, scope, now + self.ttl, False]
        return aid

    def consume(self, aid: str | None, sess_hash: str, dg: str, scope: str, now: float) -> tuple[bool, str]:
        if not aid:
            return False, "approval_missing"
        r = self.rec.get(hashlib.sha256(aid.encode()).hexdigest())
        if r is None:
            return False, "approval_unknown"
        if r[4]:
            return False, "approval_reused"
        if now > r[3]:
            return False, "approval_expired"
        if r[0] != sess_hash or r[1] != dg or r[2] != scope:
            return False, "approval_mismatch"
        r[4] = True
        return True, ""


# ----------------------------------------------------------------- opções

class O1TotpEveryCall:
    name = "O1_totp_every_call"

    def __init__(self, gate: TotpGate, log: Log):
        self.gate, self.log = gate, log

    def check(self, req: dict, now: float):
        if req["scope"] == READ:
            return True, ""   # leitura mínima sem segredo (mesmo contrato das outras)
        ok, why = self.gate.verify(req.get("totp", ""), now)
        self.log.write(f"{self.name} {req['tool']} ok={ok} {why}")
        return ok, why


class O2BearerTranscript:
    name = "O2_bearer_transcript"

    def __init__(self, gate, log):
        self.gate, self.log, self.valid = gate, log, set()
        self.appr = Approvals()

    def login(self, operator, client, code, now):
        ok, why = self.gate.verify(code, now)
        if not ok:
            return None
        h = secrets.token_urlsafe(32); self.valid.add(h)
        self.log.write(f"login {operator} handle={h}")   # sem redator: é o modo ingênuo
        return h

    def check(self, req, now):
        if req.get("handle") not in self.valid:
            return False, "no_session"
        if req["scope"] in PRIV:
            return self.appr.consume(req.get("approval"), "x", digest(req["tool"], req["args"]), req["scope"], now)
        return True, ""

    def approve(self, handle, tool, args, scope, code, now):
        ok, _ = self.gate.verify(code, now)
        return self.appr.issue("x", digest(tool, args), scope, now) if ok and handle in self.valid else None


class O3StatelessSigned:
    name = "O3_stateless_signed"

    def __init__(self, gate, log, ttl=8 * 3600):
        self.gate, self.log, self.key, self.ttl = gate, log, secrets.token_bytes(32), ttl
        self.appr = Approvals()

    def _mk(self, claims):
        b = base64.urlsafe_b64encode(json.dumps(claims, sort_keys=True).encode()).decode()
        return b + "." + hmac.new(self.key, b.encode(), hashlib.sha256).hexdigest()

    def _rd(self, tok):
        try:
            b, s = tok.rsplit(".", 1)
            if not hmac.compare_digest(s, hmac.new(self.key, b.encode(), hashlib.sha256).hexdigest()):
                return None
            return json.loads(base64.urlsafe_b64decode(b))
        except Exception:
            return None

    def login(self, operator, client, code, now):
        ok, _ = self.gate.verify(code, now)
        if not ok:
            return None
        t = self._mk({"op": operator, "cl": client, "exp": now + self.ttl, "scope": [READ]})
        self.log.protect(t); self.log.write(f"login {operator} token={t}")
        return t

    def revoke(self, *_):
        return False  # sem estado: não há como revogar antes do exp (só trocando a chave de todos)

    def check(self, req, now):
        c = self._rd(req.get("handle") or "")
        if not c:
            return False, "bad_token"
        if now > c["exp"]:
            return False, "expired_abs"
        if c["cl"] != req["client"]:
            return False, "client_mismatch"
        if req["scope"] in PRIV:
            return self.appr.consume(req.get("approval"), c["op"] + c["cl"], digest(req["tool"], req["args"]),
                                     req["scope"], now)
        return True, ""

    def approve(self, handle, tool, args, scope, code, now):
        c = self._rd(handle or "")
        ok, _ = self.gate.verify(code, now)
        return self.appr.issue(c["op"] + c["cl"], digest(tool, args), scope, now) if ok and c else None


class O4OpaqueBound:
    name = "O4_opaque_bound"
    pop = False

    def __init__(self, gate, log, abs_ttl=8 * 3600, idle_ttl=20 * 60, rotate_every=30 * 60):
        self.gate, self.log = gate, log
        self.abs_ttl, self.idle_ttl, self.rotate_every = abs_ttl, idle_ttl, rotate_every
        self.s: dict[str, dict] = {}            # sha256(handle) -> registro (sem o handle em claro)
        self.appr = Approvals()
        self.op_revoked_at: dict[str, float] = {}

    @staticmethod
    def hh(handle):
        return hashlib.sha256((handle or "").encode()).hexdigest()

    def login(self, operator, client, code, now):
        ok, why = self.gate.verify(code, now)
        if not ok:
            self.log.write(f"login {operator} falhou {why}")
            return None
        handle = secrets.token_urlsafe(32)
        key = secrets.token_bytes(32)
        self.s[self.hh(handle)] = dict(op=operator, cl=client, created=now, last=now, rotated=now,
                                       revoked=False, key=key, ctr=-1, scope={READ}, sid=secrets.token_hex(8))
        self.log.protect(handle); self.log.write(f"login {operator} cliente={client} handle={handle}")
        return (handle, key) if self.pop else handle

    def revoke(self, handle=None, operator=None, now=0.0):
        if operator:
            self.op_revoked_at[operator] = now
            return True
        r = self.s.get(self.hh(handle))
        if r:
            r["revoked"] = True
        return bool(r)

    def rotate(self, handle, now):
        """Rotação explícita: o antigo morre na hora (sem janela de tolerância)."""
        r = self.s.pop(self.hh(handle), None)
        if not r or r["revoked"]:
            return None
        new = secrets.token_urlsafe(32); r["rotated"] = now
        self.s[self.hh(new)] = r; self.log.protect(new)
        return new

    def _session(self, req, now):
        r = self.s.get(self.hh(req.get("handle")))
        if r is None:
            return None, "no_session"
        if r["revoked"] or self.op_revoked_at.get(r["op"], -1) >= r["created"]:
            return None, "revoked"
        if now - r["created"] > self.abs_ttl:
            return None, "expired_abs"
        if now - r["last"] > self.idle_ttl:
            return None, "expired_idle"
        if r["cl"] != req["client"] or r["op"] != req["operator"]:
            return None, "binding_mismatch"
        if now - r["rotated"] > self.rotate_every:
            return None, "rotation_due"
        return r, ""

    def check(self, req, now):
        r, why = self._session(req, now)
        if r is None:
            self.log.write(f"{self.name} recusa {why}")
            return False, why
        if self.pop:
            ctr = req.get("ctr", -1)
            mac = hmac.new(r["key"], f"{ctr}|{req['tool']}|{digest(req['tool'], req['args'])}".encode(),
                           hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac, req.get("mac", "")):
                return False, "bad_pop"
            if ctr <= r["ctr"]:
                return False, "replay"
            r["ctr"] = ctr
        if req["scope"] in PRIV:
            ok, why = self.appr.consume(req.get("approval"), r["sid"], digest(req["tool"], req["args"]), req["scope"], now)
            if not ok:
                return False, why
        r["last"] = now
        return True, ""

    def approve(self, handle, tool, args, scope, code, now, client=None, operator=None):
        r, why = self._session(dict(handle=handle, client=client, operator=operator), now)
        if r is None:
            return None
        ok, _ = self.gate.verify(code, now)
        if not ok:
            return None
        aid = self.appr.issue(r["sid"], digest(tool, args), scope, now)
        self.log.protect(aid)
        return aid


class O5OpaqueBoundPoP(O4OpaqueBound):
    name = "O5_opaque_bound_pop"
    pop = True


def sign_req(key: bytes, ctr: int, tool: str, args: dict) -> str:
    return hmac.new(key, f"{ctr}|{tool}|{digest(tool, args)}".encode(), hashlib.sha256).hexdigest()
