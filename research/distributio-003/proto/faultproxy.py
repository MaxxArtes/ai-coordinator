"""Proxy HTTP com falhas injetadas entre trabalhadores e destino (perda de requisição, perda de
resposta = ACK perdido, duplicação, atraso). Determinístico por semente. Roda numa thread do pai."""
import http.client, random, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler


class FaultProxy:
    def __init__(self, upstream_port, seed, p_drop_req=0.05, p_drop_resp=0.08, p_dup=0.05, max_delay=0.01):
        self.up = upstream_port
        self.r = random.Random(seed); self.lock = threading.Lock()
        self.p = dict(drop_req=p_drop_req, drop_resp=p_drop_resp, dup=p_dup)
        self.max_delay = max_delay
        self.stats = dict(requests=0, drop_req=0, drop_resp=0, dup=0, upstream_err=0)
        proxy = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _fwd(self, method, body):
                conn = http.client.HTTPConnection("127.0.0.1", proxy.up, timeout=3)
                conn.request(method, self.path, body=body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse(); data = resp.read(); conn.close()
                return resp.status, data

            def _handle(self, method):
                body = self.rfile.read(int(self.headers.get("Content-Length", "0"))) if method == "POST" else None
                with proxy.lock:
                    proxy.stats["requests"] += 1
                    roll = proxy.r.random(); roll2 = proxy.r.random(); delay = proxy.r.uniform(0, proxy.max_delay)
                if roll < proxy.p["drop_req"]:
                    with proxy.lock: proxy.stats["drop_req"] += 1
                    self.close_connection = True; return     # nunca chega ao destino
                time.sleep(delay)
                try:
                    st, data = self._fwd(method, body)
                    if roll2 < proxy.p["dup"]:
                        with proxy.lock: proxy.stats["dup"] += 1
                        self._fwd(method, body)            # rede duplicou a requisição
                except Exception:
                    with proxy.lock: proxy.stats["upstream_err"] += 1
                    self.send_response(502); self.send_header("Content-Length", "0"); self.end_headers(); return
                if roll < proxy.p["drop_req"] + proxy.p["drop_resp"]:
                    with proxy.lock: proxy.stats["drop_resp"] += 1
                    self.close_connection = True; return     # destino aplicou, resposta se perdeu
                self.send_response(st); self.send_header("Content-Length", str(len(data))); self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H); self.srv.daemon_threads = True
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown(); self.srv.server_close()
