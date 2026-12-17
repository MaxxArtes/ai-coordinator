"""DUET-025: onde o gateway de memória (m15b) gasta tempo. Perfil em processo, sem socket.
Uso: PYTHONPATH=<main+I1+I2>/src python3 -P m25_gateway_profile.py N OUT.json"""
import base64, cProfile, io, json, os, pstats, secrets, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m15b_memory_gateway as g
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

def pub(k): return base64.b64encode(k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()

def setup():
    dbdir, statedir = tempfile.mkdtemp(), tempfile.mkdtemp()
    g.write_state(statedir, {str(i): 1 for i in range(g.K)})
    ka, ks = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    reg = {"a1": {"role": "agent", "pub": pub(ka)}, "s1": {"role": "supervisor", "pub": pub(ks)}}
    return g.Gateway(dbdir, statedir, reg, "gateway"), ka, ks, statedir

def msg(body, key): return {"body": body, "sig": base64.b64encode(key.sign(g.canon(body))).decode()}

def run(n, gw, ka, ks, statedir, timings):
    st = g.read_state(statedir)
    for j in range(n):
        i = j % 4  # fatos com oráculo
        t0 = time.perf_counter()
        r = gw.handle(msg({"agent_id": "a1", "op": "propose", "i": i, "value": g.val(i, st[str(i)]), "nonce": secrets.token_hex(8), "ts": time.time()}, ka))
        t1 = time.perf_counter()
        gw.handle(msg({"agent_id": "s1", "op": "verify", "entry_id": r["id"], "source_sha256": g.sha(i, st[str(i)]), "nonce": secrets.token_hex(8), "ts": time.time()}, ks))
        t2 = time.perf_counter()
        gw.handle(msg({"agent_id": "a1", "op": "read", "i": i, "nonce": secrets.token_hex(8), "ts": time.time()}, ka))
        t3 = time.perf_counter()
        timings["propose"].append(t1 - t0); timings["verify"].append(t2 - t1); timings["read"].append(t3 - t2)

def q(xs, p): xs = sorted(xs); return round(1000 * xs[int(p * (len(xs) - 1))], 3)

def main():
    n, out = int(sys.argv[1]), sys.argv[2]
    gw, ka, ks, sd = setup(); timings = {"propose": [], "verify": [], "read": []}
    pr = cProfile.Profile(); pr.enable(); run(n, gw, ka, ks, sd, timings); pr.disable()
    s = io.StringIO(); pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(30)
    # custo isolado de cada salvaguarda
    k = Ed25519PrivateKey.generate(); pk = k.public_key(); body = g.canon({"x": 1, "nonce": "a" * 16}); sig = k.sign(body)
    t = time.perf_counter(); [pk.verify(sig, body) for _ in range(2000)]; ver = (time.perf_counter() - t) / 2000
    res = {"n": n, "ms": {op: {"p50": q(v, .5), "p95": q(v, .95)} for op, v in timings.items()},
           "ed25519_verify_ms": round(ver * 1000, 4), "entries": gw.kc.db.execute("select count(*) from knowledge_entries").fetchone()[0]}
    print(json.dumps(res)); open(out, "w").write(json.dumps(res) + "\n" + s.getvalue())

if __name__ == "__main__":
    main()
