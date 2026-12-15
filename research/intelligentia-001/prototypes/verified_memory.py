"""Prototipo de memoria coletiva verificada (SQLite, stdlib).

Regras:
- Toda afirmacao de agente entra como HIPOTESE com proveniencia (agente, projeto, tarefa, sha da fonte, hora).
- So e PROMOVIDA a conhecimento confiavel por (a) verificacao de oraculo deterministico ligada ao sha
  corrente da fonte, ou (b) quorum de PRINCIPAIS distintos quando nao existe oraculo (nunca por contagem de
  afirmacoes). Nada e promovido automaticamente por confianca declarada.
- Conhecimento verificado fica preso ao sha dos arquivos de evidencia; sha diferente = invalido (nao servido).
- Contradicao (valores diferentes para a mesma chave) bloqueia promocao por quorum e dispara verificacao.
- Afirmacao rejeitada vira memoria de erro (procedimento: nao repetir).
- Controle de acesso por projeto aplicado na consulta SQL, antes de qualquer ranqueamento.
"""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS claims(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
  agent TEXT NOT NULL, task TEXT, src_sha TEXT NOT NULL, created REAL NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('hypothesis','verified','rejected','invalidated')),
  basis TEXT);
CREATE INDEX IF NOT EXISTS claims_lookup ON claims(project, kind, key, status);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, claim INTEGER, ev TEXT, actor TEXT, at REAL);
"""


class VerifiedMemory:
    def __init__(self, path=":memory:", quorum=2, quorum_by_principal=True):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.quorum, self.by_principal = quorum, quorum_by_principal

    def close(self):
        self.db.close()

    # ---------------------------------------------------------------- escrita
    def claim(self, project, kind, key, value, agent, task, src_sha):
        cur = self.db.execute(
            "INSERT INTO claims(project,kind,key,value,agent,task,src_sha,created,status) VALUES(?,?,?,?,?,?,?,?, 'hypothesis')",
            (project, kind, key, value, agent, task, src_sha, time.time()))
        self.db.execute("INSERT INTO events(claim,ev,actor,at) VALUES(?,?,?,?)", (cur.lastrowid, "claim", agent, time.time()))
        return cur.lastrowid

    def verify(self, claim_id, oracle_value, current_sha, actor="oracle"):
        """Oraculo: compara com valor corrente da fonte no sha corrente. Promove ou rejeita."""
        row = self.db.execute("SELECT value, src_sha, project, kind, key FROM claims WHERE id=?", (claim_id,)).fetchone()
        ok = row[0] == oracle_value and row[1] == current_sha
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if ok:
                self.db.execute("UPDATE claims SET status='invalidated' WHERE project=? AND kind=? AND key=? AND status='verified' AND id<>?",
                                (row[2], row[3], row[4], claim_id))
            self.db.execute("UPDATE claims SET status=?, basis=? WHERE id=?",
                            ("verified" if ok else "rejected", json.dumps({"by": actor, "sha": current_sha}), claim_id))
            self.db.execute("INSERT INTO events(claim,ev,actor,at) VALUES(?,?,?,?)", (claim_id, "verify_ok" if ok else "verify_reject", actor, time.time()))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return ok

    def try_quorum(self, project, kind, key, current_sha):
        """Sem oraculo: promove se >= quorum principais distintos concordam e nao ha contradicao no sha corrente."""
        rows = self.db.execute(
            "SELECT id, value, agent FROM claims WHERE project=? AND kind=? AND key=? AND status='hypothesis' AND src_sha=?",
            (project, kind, key, current_sha)).fetchall()
        values = {r[1] for r in rows}
        if len(values) != 1:
            return None if len(values) == 0 else "contradiction"
        support = len({r[2] for r in rows}) if self.by_principal else len(rows)
        if support < self.quorum:
            return None
        self.db.execute("BEGIN IMMEDIATE")
        for r in rows:
            self.db.execute("UPDATE claims SET status='verified', basis=? WHERE id=?", (json.dumps({"by": "quorum", "n": support}), r[0]))
        self.db.execute("COMMIT")
        return rows[0][1]

    # ---------------------------------------------------------------- leitura
    def get(self, reader_projects, project, kind, key, current_sha):
        if project not in reader_projects:  # ACL antes de tudo
            return "DENIED"
        row = self.db.execute(
            "SELECT id, value, src_sha FROM claims WHERE project=? AND kind=? AND key=? AND status='verified' ORDER BY id DESC LIMIT 1",
            (project, kind, key)).fetchone()
        if row is None:
            return None
        if row[2] != current_sha:
            self.db.execute("UPDATE claims SET status='invalidated' WHERE id=?", (row[0],))
            return None
        return row[1]

    def rejected_before(self, project, kind, key, value):
        return self.db.execute("SELECT 1 FROM claims WHERE project=? AND kind=? AND key=? AND value=? AND status='rejected' LIMIT 1",
                               (project, kind, key, value)).fetchone() is not None

    def stats(self):
        out = dict(self.db.execute("SELECT status, count(*) FROM claims GROUP BY status").fetchall())
        out["bytes"] = self.db.execute("SELECT page_count*page_size FROM pragma_page_count(), pragma_page_size()").fetchone()[0]
        return out
