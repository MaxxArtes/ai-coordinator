"""DISTRIBUTIO 003 · destino externo em PROCESSO e ARQUIVO próprios, atrás de HTTP (localhost).

Semântica exigida de um destino real: efeito único por chave idempotente, consulta "já aplicou?",
compensação idempotente e, opcionalmente, cerca por token (rejeita token menor que o maior já visto
para a tarefa). Nenhum efeito externo real: é uma tabela SQLite noutro arquivo.
Uso: python3 sinkd.py DB PORT [fence=1|0] [tombstone=1|0]
"""
import json, sqlite3, sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS effect(idem_key TEXT PRIMARY KEY, task_id TEXT, token INT, compensated INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS attempts(n INTEGER PRIMARY KEY AUTOINCREMENT, idem_key TEXT, task_id TEXT, token INT, outcome TEXT);
CREATE TABLE IF NOT EXISTS maxtok(task_id TEXT PRIMARY KEY, token INT);
"""


def open_db(path):
    c = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    c.executescript(SCHEMA); c.execute("PRAGMA synchronous=FULL")
    return c


def make_handler(path, fence, tomb):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            b = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/health":
                return self._send(200, {"ok": True})
            if u.path == "/has":
                idem = parse_qs(u.query).get("idem", [""])[0]
                c = open_db(path)
                r = c.execute("SELECT compensated FROM effect WHERE idem_key=?", (idem,)).fetchone(); c.close()
                return self._send(200, {"has": r is not None, "compensated": bool(r and r[0])})
            self._send(404, {})

        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            if n > 4096:
                return self._send(413, {"err": "too_large"})
            try:
                d = json.loads(self.rfile.read(n))
            except Exception:
                return self._send(400, {"err": "bad_json"})
            c = open_db(path)
            try:
                c.execute("BEGIN IMMEDIATE")
                if self.path == "/apply":
                    idem, tid, tok = str(d["idem"]), str(d["tid"]), int(d["token"])
                    mt = c.execute("SELECT token FROM maxtok WHERE task_id=?", (tid,)).fetchone()
                    if fence and mt and tok < mt[0]:
                        c.execute("INSERT INTO attempts(idem_key,task_id,token,outcome) VALUES(?,?,?,'stale')", (idem, tid, tok))
                        c.execute("COMMIT"); return self._send(409, {"err": "stale_token", "max": mt[0]})
                    c.execute("INSERT INTO maxtok VALUES(?,?) ON CONFLICT(task_id) DO UPDATE SET token=MAX(token, excluded.token)", (tid, tok))
                    new = c.execute("INSERT OR IGNORE INTO effect(idem_key,task_id,token) VALUES(?,?,?)", (idem, tid, tok)).rowcount
                    c.execute("INSERT INTO attempts(idem_key,task_id,token,outcome) VALUES(?,?,?,?)",
                              (idem, tid, tok, "applied" if new else "dup"))
                    c.execute("COMMIT"); return self._send(200, {"applied": bool(new), "dup": not new})
                if self.path == "/compensate":
                    idem = str(d["idem"])
                    if tomb:   # lápide no destino: efeito que chegar depois já nasce compensado
                        tid, tok = str(d.get("tid", "")), int(d.get("token", 0))
                        c.execute("INSERT OR IGNORE INTO effect(idem_key,task_id,token,compensated) VALUES(?,?,?,1)", (idem, tid, tok))
                        if tid:
                            c.execute("INSERT INTO maxtok VALUES(?,?) ON CONFLICT(task_id) DO UPDATE SET token=MAX(token, excluded.token)", (tid, tok))
                    c.execute("UPDATE effect SET compensated=1 WHERE idem_key=?", (idem,))
                    c.execute("COMMIT"); return self._send(200, {"ok": True})
                c.execute("COMMIT"); return self._send(404, {})
            except Exception as e:
                try: c.execute("ROLLBACK")
                except Exception: pass
                return self._send(400, {"err": type(e).__name__})
            finally:
                c.close()
    return H


def main():
    path, port = sys.argv[1], int(sys.argv[2])
    fence = (sys.argv[3] if len(sys.argv) > 3 else "1") == "1"
    tomb = (sys.argv[4] if len(sys.argv) > 4 else "1") == "1"
    open_db(path).close()
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(path, fence, tomb))
    srv.daemon_threads = True
    print("READY", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
