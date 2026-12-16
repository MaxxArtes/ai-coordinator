"""DISTRIBUTIO 002 · protótipo de fila distribuída (pesquisa; não é código operacional).

Componentes, todos isolados em research/:
  TrustStore   identidade dos emissores (chaves Ed25519 com key_id, rotação, revogação) e escopo
               por (emissor, projeto). É a ÚNICA fonte de autoridade.
  Transport    qualquer coisa que carregue bytes (arquivo no GitHub, evento, cópia manual).
               Não decide nada: perde, duplica e reordena à vontade nos testes.
  Queue        SQLite WAL transacional: inbox (dedupe de mensagens), tasks (lease + token de
               fencing monotônico + lápide de cancelamento), outbox durável (ACKs e resultados),
               ledger simulado (record_intent → confirm_applied → compensate) e checagem de
               invariantes (oracle simulado).
  Sink         destino externo SIMULADO com chave idempotente. Nenhum efeito externo real.

Interfaces Ledger/Oracle aqui imitam os nomes do Resource Ledger e do Invariant Oracle do produto
(record_intent, confirm_applied, reconcile_resources, prepare_compensation, check); não há
integração real com o código do produto.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization

UNCERTAINTY_LIMIT = 0.20
MAX_HOPS = 3


def canon(d) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def h(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- identidade

@dataclass
class KeyRec:
    pub: Ed25519PublicKey
    valid_from: float
    retired_at: float | None = None   # rotação: não assina nada emitido depois disso
    revoked_at: float | None = None   # revogação: nada desta chave vale, nem o antigo


@dataclass
class TrustStore:
    keys: dict = field(default_factory=dict)        # key_id -> KeyRec
    owner: dict = field(default_factory=dict)       # key_id -> emissor
    approvers: dict = field(default_factory=dict)   # key_id -> KeyRec (humanos)
    scope: dict = field(default_factory=dict)       # (emissor, projeto) -> set(capacidades)

    def add_issuer_key(self, issuer, key_id, pub, valid_from=0.0):
        self.keys[key_id] = KeyRec(pub, valid_from)
        self.owner[key_id] = issuer

    def rotate(self, issuer, old_id, new_id, new_pub, at):
        self.keys[old_id].retired_at = at
        self.add_issuer_key(issuer, new_id, new_pub, valid_from=at)

    def revoke(self, key_id, at):
        rec = self.keys.get(key_id) or self.approvers.get(key_id)
        rec.revoked_at = at

    def check_key(self, key_id, issued_at, now, table=None):
        rec = (table if table is not None else self.keys).get(key_id)
        if rec is None:
            return None, "unknown_key"
        if rec.revoked_at is not None and now >= rec.revoked_at:
            return None, "revoked_key"
        if issued_at < rec.valid_from:
            return None, "key_not_yet_valid"
        if rec.retired_at is not None and issued_at >= rec.retired_at:
            return None, "retired_key"
        return rec, ""


def sign_envelope(priv: Ed25519PrivateKey, key_id: str, body: dict) -> dict:
    return {"key_id": key_id, "body": body, "sig": priv.sign(canon(body)).hex()}


def sign_approval(priv, key_id, task_id, revision, caps):
    a = {"task_id": task_id, "revision": revision, "caps": sorted(caps)}
    return {"key_id": key_id, "body": a, "sig": priv.sign(canon(a)).hex()}


REQUIRED = ("task_id", "project", "issuer", "recipient", "capabilities", "chain", "revision",
            "issued_at", "ttl_s", "idem_key", "payload", "uncertainty", "deadline")


def verify(env: dict, ts: TrustStore, recipient: str, now: float) -> tuple[str, str]:
    """ACCEPT | HUMAN_REVIEW | REJECT. Fail-closed. Não olha o transporte."""
    try:
        body = env["body"]
        if not isinstance(body, dict) or any(k not in body for k in REQUIRED):
            return "REJECT", "malformed"
        rec, why = ts.check_key(env["key_id"], body["issued_at"], now)
        if rec is None:
            return "REJECT", why
        if ts.owner[env["key_id"]] != body["issuer"]:
            return "REJECT", "key_issuer_mismatch"
        rec.pub.verify(bytes.fromhex(env["sig"]), canon(body))
        if body["recipient"] != recipient:
            return "REJECT", "wrong_recipient"
        if now > body["issued_at"] + body["ttl_s"] or body["issued_at"] > now + 60:
            return "REJECT", "expired_or_future"
        ch = body["chain"]
        if not isinstance(ch, list) or len(ch) > MAX_HOPS:
            return "REJECT", "hop_limit"
        if len(set(ch)) != len(ch) or recipient in ch:
            return "REJECT", "delegation_cycle"
        allowed = ts.scope.get((body["issuer"], body["project"]))
        if allowed is None:
            return "REJECT", "project_not_allowed"
        extra = set(body["capabilities"]) - allowed
        if extra:
            ap = env.get("approval")
            if not ap:
                return "HUMAN_REVIEW", "scope_escalation"
            arec, why = ts.check_key(ap["key_id"], 0, now, ts.approvers)
            if arec is None:
                return "HUMAN_REVIEW", "approval_" + why
            try:
                arec.pub.verify(bytes.fromhex(ap["sig"]), canon(ap["body"]))
            except InvalidSignature:
                return "HUMAN_REVIEW", "approval_forged"
            ab = ap["body"]
            if ab["task_id"] != body["task_id"] or ab["revision"] != body["revision"] or not extra <= set(ab["caps"]):
                return "HUMAN_REVIEW", "approval_mismatch"
        if not isinstance(body["uncertainty"], (int, float)) or body["uncertainty"] > UNCERTAINTY_LIMIT:
            return "HUMAN_REVIEW", "uncertainty"
        return "ACCEPT", ""
    except InvalidSignature:
        return "REJECT", "bad_signature"
    except Exception as e:  # fail-closed
        return "REJECT", "error:" + type(e).__name__


# ---------------------------------------------------------------- fila

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS inbox(msg_id TEXT PRIMARY KEY, task_id TEXT, decision TEXT, reason TEXT, at REAL);
CREATE TABLE IF NOT EXISTS tasks(
  task_id TEXT PRIMARY KEY, project TEXT, revision INT, idem_key TEXT, env TEXT,
  state TEXT NOT NULL,                 -- ready | leased | done | cancelled | review
  holder TEXT, token INT NOT NULL DEFAULT 0, lease_until REAL,
  attempts INT NOT NULL DEFAULT 0, deadline REAL, arrived REAL, size REAL);
CREATE TABLE IF NOT EXISTS outbox(seq INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, task_id TEXT,
  token INT, payload TEXT, delivered INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS ledger(idem_key TEXT PRIMARY KEY, task_id TEXT, token INT,
  state TEXT NOT NULL,                 -- intent | applied | compensating | compensated
  at REAL);
CREATE TABLE IF NOT EXISTS sink(idem_key TEXT PRIMARY KEY, task_id TEXT, token INT, at REAL,
  compensated INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sink_attempts(n INTEGER PRIMARY KEY AUTOINCREMENT, idem_key TEXT, token INT);
"""


def connect(path: str) -> sqlite3.Connection:
    c = sqlite3.connect(path, timeout=30, isolation_level=None)
    c.executescript(SCHEMA)
    c.execute("PRAGMA synchronous=FULL")
    return c


class Sink:
    """Destino externo simulado: guarda um efeito por chave idempotente (a SEMÂNTICA que se exige
    de um destino real). Fica num arquivo separado para poder sobreviver/morrer à parte."""

    def __init__(self, conn):
        self.c = conn

    def apply(self, idem_key, task_id, token, now):
        self.c.execute("INSERT INTO sink_attempts(idem_key, token) VALUES(?,?)", (idem_key, token))
        self.c.execute("INSERT OR IGNORE INTO sink(idem_key, task_id, token, at) VALUES(?,?,?,?)",
                       (idem_key, task_id, token, now))

    def has(self, idem_key):
        return self.c.execute("SELECT 1 FROM sink WHERE idem_key=?", (idem_key,)).fetchone() is not None

    def compensate(self, idem_key):
        self.c.execute("UPDATE sink SET compensated=1 WHERE idem_key=?", (idem_key,))


class Queue:
    def __init__(self, conn: sqlite3.Connection, ts: TrustStore, recipient: str, aging=0.5):
        self.c, self.ts, self.recipient, self.aging = conn, ts, recipient, aging

    # -- entrada (transporte entrega bytes; a fila decide) --
    def ingest(self, raw: bytes, now: float) -> str:
        msg_id = h(raw)
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        try:
            if c.execute("SELECT 1 FROM inbox WHERE msg_id=?", (msg_id,)).fetchone():
                c.execute("COMMIT")
                return "DUPLICATE"
            try:
                env = json.loads(raw)
                dec, why = verify(env, self.ts, self.recipient, now)
            except Exception:
                dec, why, env = "REJECT", "unparseable", None
            tid = env["body"]["task_id"] if dec != "REJECT" else None
            if dec != "REJECT":
                b = env["body"]
                row = c.execute("SELECT revision, idem_key, state FROM tasks WHERE task_id=?", (tid,)).fetchone()
                if row and row[0] > b["revision"]:
                    dec, why = "REJECT", "stale_revision"
                elif row and row[0] == b["revision"]:
                    dec, why = ("DUPLICATE", "same_revision") if row[1] == b["idem_key"] else ("REJECT", "idem_conflict")
                elif row and row[2] in ("leased", "done"):
                    dec, why = "REJECT", "revision_after_start"  # nova revisão de tarefa já iniciada: humano decide
                else:
                    st = "ready" if dec == "ACCEPT" else "review"
                    c.execute("INSERT OR REPLACE INTO tasks(task_id, project, revision, idem_key, env, state, "
                              "token, deadline, arrived, size) VALUES(?,?,?,?,?,?,COALESCE((SELECT token FROM tasks WHERE task_id=?),0),?,?,?)",
                              (tid, b["project"], b["revision"], b["idem_key"], raw.decode(), st, tid,
                               b["deadline"], now, b["payload"].get("size", 1) if isinstance(b["payload"], dict) else 1))
            c.execute("INSERT INTO inbox VALUES(?,?,?,?,?)", (msg_id, tid, dec, why, now))
            c.execute("COMMIT")
            return dec
        except BaseException:
            c.execute("ROLLBACK")
            raise

    # -- reivindicação atômica: EDF com envelhecimento --
    def claim(self, worker: str, now: float, lease_s: float):
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("UPDATE tasks SET state='leased', holder=?, token=token+1, lease_until=?, attempts=attempts+1 "
                      "WHERE task_id=(SELECT task_id FROM tasks WHERE state='ready' "
                      "ORDER BY deadline - ?*(?-arrived) LIMIT 1) RETURNING task_id, token, idem_key",
                      (worker, now + lease_s, self.aging, now)).fetchone()
        c.execute("COMMIT")
        return r

    def renew(self, tid, token, now, lease_s):
        n = self.c.execute("UPDATE tasks SET lease_until=? WHERE task_id=? AND token=? AND state='leased'",
                           (now + lease_s, tid, token)).rowcount
        return n == 1

    # -- efeito externo: intenção → efeito idempotente → confirmação + conclusão + outbox --
    def record_intent(self, tid, token, idem, now):
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        ok = c.execute("SELECT 1 FROM tasks WHERE task_id=? AND token=? AND state='leased'", (tid, token)).fetchone()
        if ok:
            c.execute("INSERT OR IGNORE INTO ledger VALUES(?,?,?,?,?)", (idem, tid, token, "intent", now))
        c.execute("COMMIT")
        return bool(ok)

    def complete(self, tid, token, idem, now, result="ok"):
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        n = c.execute("UPDATE tasks SET state='done', lease_until=NULL WHERE task_id=? AND token=? AND state='leased'",
                      (tid, token)).rowcount
        if n == 1:
            c.execute("UPDATE ledger SET state='applied', token=? WHERE idem_key=? AND state='intent'", (token, idem))
            c.execute("INSERT INTO outbox(kind, task_id, token, payload) VALUES('result',?,?,?)", (tid, token, result))
        c.execute("COMMIT")
        return n == 1

    def cancel(self, tid, now):
        """Lápide: nenhum token futuro conclui. Efeito já aplicado vira compensação idempotente."""
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        st = c.execute("SELECT state, idem_key FROM tasks WHERE task_id=?", (tid,)).fetchone()
        if st is None:
            c.execute("COMMIT")
            return "unknown"
        c.execute("UPDATE tasks SET state='cancelled', token=token+1, lease_until=NULL WHERE task_id=?", (tid,))
        c.execute("UPDATE ledger SET state='compensating' WHERE idem_key=? AND state IN ('intent','applied')", (st[1],))
        c.execute("INSERT INTO outbox(kind, task_id, token, payload) VALUES('cancelled',?,NULL,?)", (tid, st[0]))
        c.execute("COMMIT")
        return st[0]

    # -- reconciliação (roda depois de reinício e periodicamente) --
    def reconcile(self, sink: Sink, now: float):
        c = self.c
        stats = dict(expired=0, confirmed=0, intents_dropped=0, compensated=0)
        c.execute("BEGIN IMMEDIATE")
        stats["expired"] = c.execute("UPDATE tasks SET state='ready', holder=NULL WHERE state='leased' AND lease_until<?",
                                     (now,)).rowcount
        # intenções sem confirmação: pergunta ao destino pela chave idempotente
        for idem, tid in c.execute("SELECT idem_key, task_id FROM ledger WHERE state='intent'").fetchall():
            st = c.execute("SELECT state FROM tasks WHERE task_id=?", (tid,)).fetchone()[0]
            if st == "leased":
                continue  # ainda em andamento
            if st == "done":
                c.execute("UPDATE ledger SET state='applied' WHERE idem_key=?", (idem,)); stats["confirmed"] += 1
            elif not sink.has(idem):
                c.execute("DELETE FROM ledger WHERE idem_key=?", (idem,)); stats["intents_dropped"] += 1
            # se o destino tem o efeito e a tarefa voltou a 'ready', o próximo executor reaplica com a
            # mesma chave (o destino ignora) e conclui: pelo menos uma vez + idempotência.
        for idem, in c.execute("SELECT idem_key FROM ledger WHERE state='compensating'").fetchall():
            if sink.has(idem):
                sink.compensate(idem)
            c.execute("UPDATE ledger SET state='compensated' WHERE idem_key=?", (idem,)); stats["compensated"] += 1
        c.execute("COMMIT")
        return stats

    def drain_outbox(self, deliver):
        """Entrega pelo menos uma vez; `deliver` pode falhar (ACK perdido) e a mensagem fica pendente."""
        sent = 0
        for seq, kind, tid, tok, pl in self.c.execute(
                "SELECT seq, kind, task_id, token, payload FROM outbox WHERE delivered=0 ORDER BY seq").fetchall():
            if deliver(dict(seq=seq, kind=kind, task_id=tid, token=tok, payload=pl)):
                self.c.execute("UPDATE outbox SET delivered=1 WHERE seq=?", (seq,)); sent += 1
        return sent


def oracle(c: sqlite3.Connection) -> dict:
    """Invariantes (simulação do Invariant Oracle). Tudo zero = nada violado nesta execução."""
    q = lambda s: c.execute(s).fetchone()[0]
    return dict(
        done_without_effect=q("SELECT COUNT(*) FROM tasks t WHERE state='done' AND NOT EXISTS "
                              "(SELECT 1 FROM sink s WHERE s.idem_key=t.idem_key)"),
        effect_rows_per_key_gt1=q("SELECT COUNT(*) FROM (SELECT idem_key FROM sink GROUP BY idem_key HAVING COUNT(*)>1)"),
        # controle: quantos efeitos um destino SEM chave idempotente teria duplicado
        would_duplicate_without_idem=q("SELECT COALESCE(SUM(n-1),0) FROM (SELECT COUNT(*) n FROM sink_attempts GROUP BY idem_key)"),
        cancelled_effect_not_compensated=q("SELECT COUNT(*) FROM tasks t JOIN sink s ON s.idem_key=t.idem_key "
                                           "WHERE t.state='cancelled' AND s.compensated=0"),
        done_with_two_results=q("SELECT COUNT(*) FROM (SELECT task_id FROM outbox WHERE kind='result' "
                                "GROUP BY task_id HAVING COUNT(*)>1)"),
        ledger_intent_left=q("SELECT COUNT(*) FROM ledger WHERE state='intent'"),
        integrity=c.execute("PRAGMA integrity_check").fetchone()[0],
    )


def new_key():
    k = Ed25519PrivateKey.generate()
    return k, k.public_key()
