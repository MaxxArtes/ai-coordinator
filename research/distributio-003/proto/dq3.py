"""DISTRIBUTIO 003 · extensões sobre o protótipo da 002 (importado sem cópia, sem alteração).

  RemoteSink  cliente HTTP do destino em outro processo/arquivo (sinkd.py). Falha = exceção
              SinkUnavailable; nunca "acha" que deu certo.
  Queue3      fila da 002 + reconciliação segura contra destino indisponível (a da 002 deixa a
              conexão no meio de uma transação se o destino falhar; ver teste de controle negativo),
              compensação marcada só depois de confirmada no destino, executor com reenvio idempotente,
              e entrada endurecida (verify3).
  AckInbox    consumidor durável da outbox em arquivo próprio: deduplica por seq (entrega efetiva
              exatamente uma vez para a aplicação, transporte pelo menos uma vez).
"""
from __future__ import annotations

import http.client, json, math, os, sqlite3, sys, time, unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "distributio-002", "proto"))
import dq  # noqa: E402  (protótipo da 002, inalterado)

MAX_ENV_BYTES = 16 * 1024
MAX_TTL_S = 7 * 24 * 3600
ID_OK = set("abcdefghijklmnopqrstuvwxyz0123456789-_:.")


class SinkUnavailable(Exception):
    pass


class StaleToken(Exception):
    pass


class RemoteSink:
    def __init__(self, port, timeout=1.0):
        self.port, self.timeout = port, timeout

    def _req(self, method, path, obj=None):
        try:
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
            body = json.dumps(obj).encode() if obj is not None else None
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
            r = conn.getresponse(); data = r.read(); conn.close()
        except Exception as e:
            raise SinkUnavailable(type(e).__name__)
        if r.status == 409:
            raise StaleToken()
        if r.status != 200:
            raise SinkUnavailable(f"http_{r.status}")
        return json.loads(data)

    def apply(self, idem, tid, token, now=None):
        return self._req("POST", "/apply", {"idem": idem, "tid": tid, "token": token})

    def has(self, idem):
        return self._req("GET", f"/has?idem={idem}")["has"]

    def compensate(self, idem, tid="", token=0):
        self._req("POST", "/compensate", {"idem": idem, "tid": tid, "token": token})


def _num_ok(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def verify3(env, ts, recipient, now):
    """verify da 002 + endurecimento: NaN/inf/bool, TTL máximo, identificadores ASCII canônicos."""
    try:
        b = env["body"]
        for k in ("issued_at", "ttl_s", "deadline", "uncertainty", "revision"):
            if not _num_ok(b.get(k)):
                return "REJECT", "bad_number:" + k
        if not (0 < b["ttl_s"] <= MAX_TTL_S):
            return "REJECT", "ttl_out_of_range"
        if not (0 <= b["uncertainty"] <= 1):
            return "REJECT", "uncertainty_out_of_range"
        for k in ("task_id", "project", "idem_key", "issuer", "recipient"):
            v = b.get(k)
            if not isinstance(v, str) or not v or set(v) - ID_OK or unicodedata.normalize("NFKC", v) != v:
                return "REJECT", "bad_id:" + k
        if not isinstance(b.get("capabilities"), list) or not all(isinstance(x, str) for x in b["capabilities"]):
            return "REJECT", "bad_capabilities"
    except Exception as e:
        return "REJECT", "error:" + type(e).__name__
    return dq.verify(env, ts, recipient, now)


class Queue3(dq.Queue):
    def ingest(self, raw: bytes, now: float) -> str:
        if len(raw) > MAX_ENV_BYTES:
            return self._reject_raw(raw, now, "too_large")
        try:
            env = json.loads(raw, parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))
        except Exception:
            return self._reject_raw(raw, now, "unparseable_or_nonfinite")
        dec, why = verify3(env, self.ts, self.recipient, now)
        if dec == "REJECT":
            return self._reject_raw(raw, now, why)
        return super().ingest(raw, now)

    def _reject_raw(self, raw, now, why):
        c = self.c
        c.execute("BEGIN IMMEDIATE")
        try:
            c.execute("INSERT OR IGNORE INTO inbox VALUES(?,?,?,?,?)", (dq.h(raw), None, "REJECT", why, now))
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK"); raise
        return "REJECT"

    def execute_one(self, sink: RemoteSink, worker, now_fn, lease_s, retries=3, work=None):
        """Executor: claim → intenção → efeito com reenvio idempotente → conclusão.
        ACK perdido = exceção; reenviar com a mesma chave é seguro. Token velho = abandona."""
        got = self.claim(worker, now_fn(), lease_s)
        if not got:
            return "idle"
        tid, tok, idem = got
        if not self.record_intent(tid, tok, idem, now_fn()):
            return "stale_intent"     # cancelada ou perdeu o lease antes da intenção
        if work: work()
        for i in range(retries):
            try:
                sink.apply(idem, tid, tok)
                break
            except StaleToken:
                return "stale"
            except SinkUnavailable:
                time.sleep(0.02 * (i + 1))
        else:
            return "sink_down"        # lease expira; reconciliação/novo executor resolvem
        return "done" if self.complete(tid, tok, idem, now_fn()) else "stale_complete"

    def reconcile(self, sink, now: float):
        """Como a da 002, mas: destino consultado FORA da transação; erro do destino deixa o
        registro como está (próxima rodada tenta de novo); 'compensated' só após confirmação."""
        c = self.c
        stats = dict(expired=0, confirmed=0, intents_dropped=0, compensated=0, sink_errors=0)
        c.execute("BEGIN IMMEDIATE")
        try:
            stats["expired"] = c.execute("UPDATE tasks SET state='ready', holder=NULL WHERE state='leased' AND lease_until<?",
                                         (now,)).rowcount
            intents = c.execute("SELECT l.idem_key, l.task_id, t.state FROM ledger l JOIN tasks t ON t.task_id=l.task_id "
                                "WHERE l.state='intent'").fetchall()
            comp = c.execute("SELECT l.idem_key, t.task_id, t.token FROM ledger l JOIN tasks t ON t.task_id=l.task_id "
                             "WHERE l.state='compensating'").fetchall()
            for idem, tid, st in intents:
                if st == "done":
                    c.execute("UPDATE ledger SET state='applied' WHERE idem_key=? AND state='intent'", (idem,)); stats["confirmed"] += 1
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK"); raise
        for idem, tid, st in intents:
            if st in ("ready", "cancelled"):
                try:
                    present = sink.has(idem)
                except SinkUnavailable:
                    stats["sink_errors"] += 1; continue
                if not present:
                    # só apaga se ninguém pegou a tarefa enquanto consultávamos
                    n = c.execute("DELETE FROM ledger WHERE idem_key=? AND state='intent' AND task_id IN "
                                  "(SELECT task_id FROM tasks WHERE state IN ('ready','cancelled'))", (idem,)).rowcount
                    stats["intents_dropped"] += n
        for idem, tid, tok in comp:
            try:
                sink.compensate(idem, tid, tok)          # idempotente; com lápide cobre efeito tardio
                if sink.has(idem) and not sink_has_compensated(sink, idem):
                    raise SinkUnavailable("not_confirmed")
            except SinkUnavailable:
                stats["sink_errors"] += 1; continue
            c.execute("UPDATE ledger SET state='compensated' WHERE idem_key=? AND state='compensating'", (idem,))
            stats["compensated"] += 1
        return stats

    def drain_until_empty(self, deliver, max_rounds=200, backoff=0.0):
        """Vivacidade: repete a drenagem até a outbox esvaziar (perda < 100% ⇒ termina q.c.)."""
        rounds = 0
        while rounds < max_rounds:
            left = self.c.execute("SELECT COUNT(*) FROM outbox WHERE delivered=0").fetchone()[0]
            if left == 0:
                return rounds
            self.drain_outbox(deliver); rounds += 1
            if backoff: time.sleep(backoff)
        return -1


def sink_has_compensated(sink, idem):
    return sink._req("GET", f"/has?idem={idem}")["compensated"]


class AckInbox:
    """Consumidor da outbox noutro arquivo SQLite: aplica cada seq uma única vez."""

    def __init__(self, path):
        self.c = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.c.executescript("PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS acks(seq INTEGER PRIMARY KEY, kind TEXT, task_id TEXT);"
                             "CREATE TABLE IF NOT EXISTS seen(n INTEGER PRIMARY KEY AUTOINCREMENT, seq INT);")
        self.c.execute("PRAGMA synchronous=FULL")

    def receive(self, m):
        self.c.execute("INSERT INTO seen(seq) VALUES(?)", (m["seq"],))
        self.c.execute("INSERT OR IGNORE INTO acks VALUES(?,?,?)", (m["seq"], m["kind"], m["task_id"]))
