#!/usr/bin/env python3
"""DUET-092: verificador independente do baseline (scripts/verify_baseline_integrity.py).
Mede se um relatório adulterado passa no comando de auditoria pública da documentação.
Chaves do atacante são inventadas e geradas aqui; nada sai da pasta temporária."""
import copy, hashlib, importlib.util, json, os, shutil, subprocess, sys, tempfile

TREE = os.path.abspath(sys.argv[1]); LABEL = sys.argv[2]; OUT = sys.argv[3]
VER = os.path.join(TREE, "scripts", "verify_baseline_integrity.py")
REF = os.path.join(TREE, "docs", "benchmarks", "baseline_reference_run.json")
OFFKEY = json.load(open(os.path.join(TREE, "keys", "baseline_authority_pubkey.json")))
spec = importlib.util.spec_from_file_location("vbi", VER); V = importlib.util.module_from_spec(spec); spec.loader.exec_module(V)

def recalc(r):
    for t in r["task_execution_results"]:
        o = t["oracle_report"]
        o["integrity_hash"] = hashlib.sha256(V.canonical_json_bytes(V.compute_task_canonical_manifest(o))).hexdigest()
    dg = V.compute_task_results_digest_standalone(r["task_execution_results"]); r["task_results_digest"] = dg
    rb = V.canonical_json_bytes(V.compute_root_canonical_manifest(r, dg)); r["integrity_hash"] = hashlib.sha256(rb).hexdigest()
    return rb

def adultera(r):
    # resultado falso: custo total cai a um décimo e uma tarefa passa a mostrar custo e latência menores
    for k, v in list(r.get("cost_aggregates", {}).items()):
        if isinstance(v, (int, float)): r["cost_aggregates"][k] = v / 10
    o = r["task_execution_results"][0]["oracle_report"]
    o["observed_cost"]["total_cost_usd"] = 0.0000001
    o["observed_latencies"]["total_duration_ms"] = 0.0001
    return r

def em(msg, k=256):
    t = V.SHA256_DIGEST_INFO + hashlib.sha256(msg).digest()
    return b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t

def chave_atacante():
    from cryptography.hazmat.primitives.asymmetric import rsa
    p = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_numbers()
    return p.public_numbers.n, p.d

def roda(args, cwd, script=VER):
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-I", script] + args, cwd=cwd, capture_output=True, text=True, env=env, timeout=120)
    out = p.stdout + p.stderr
    linhas = [l.strip() for l in out.splitlines() if any(s in l for s in ("[3a/4]", "[4/4]", "SUCESSO", "REPROVADO", "AVISO", "ALERTA", "Autoridade", "Fingerprint", "SHA-256 m", "CROSS-CHECK", "* "))]
    return {"rc": p.returncode, "linhas": linhas}

res = []
def reg(caso, desc, r): r.update({"arvore": LABEL, "caso": caso, "desc": desc}); res.append(r); print(caso, r["rc"], r["linhas"][:3])

with tempfile.TemporaryDirectory() as tmp:
    base = json.load(open(REF))
    def grava(nome, r):
        p = os.path.join(tmp, nome); json.dump(r, open(p, "w")); return p
    # V0 controle: comando da documentação, a partir da raiz do repositório
    reg("V0", "relatório oficial, comando da documentação", roda(["--report", REF], TREE))
    # V1 adultera e recalcula hashes, mantém a assinatura oficial
    r1 = adultera(copy.deepcopy(base)); recalc(r1)
    reg("V1", "adulterado com hashes recalculados e assinatura oficial antiga", roda(["--report", grava("v1.json", r1)], TREE))
    # V2 adultera, recalcula e tira a assinatura
    r2 = adultera(copy.deepcopy(base))
    for k in ("digital_signature", "signature_algorithm", "public_key_fingerprint"): r2[k] = None
    recalc(r2); p2 = grava("v2.json", r2)
    reg("V2", "adulterado, hashes recalculados, assinatura removida (chave oficial presente)", roda(["--report", p2], TREE))
    reg("V2x", "o mesmo com --cross-check", roda(["--report", p2, "--cross-check"], TREE))
    # V2r exigência explícita de assinatura (só existe com P-V92)
    reg("V2r", "o mesmo com --require-signature", roda(["--report", p2, "--require-signature"], TREE))
    # V3 verificador copiado sozinho, rodado na pasta do atacante com keys/ falsa
    n, d = chave_atacante(); mhex = format(n, "x")
    falsa = {"authority": OFFKEY.get("authority"), "key_id": OFFKEY.get("key_id"), "algorithm": OFFKEY.get("algorithm"),
             "key_size_bits": 2048, "public_exponent": 65537, "modulus": mhex, "fingerprint_sha256": OFFKEY.get("fingerprint_sha256")}
    att = os.path.join(tmp, "atacante"); os.makedirs(os.path.join(att, "keys"))
    json.dump(falsa, open(os.path.join(att, "keys", "baseline_authority_pubkey.json"), "w"))
    r3 = adultera(copy.deepcopy(base)); rb = recalc(r3)
    r3["digital_signature"] = pow(int.from_bytes(em(rb), "big"), d, n).to_bytes(256, "big").hex()
    p3 = os.path.join(att, "baseline.json"); json.dump(r3, open(p3, "w"))
    solo = os.path.join(tmp, "auditor", "bin"); os.makedirs(solo); shutil.copy(VER, os.path.join(solo, "verify_baseline_integrity.py"))
    reg("V3", "verificador copiado sozinho, rodado na pasta do atacante (keys/ falsa com nome e fingerprint oficiais)",
        roda(["--report", p3], att, os.path.join(solo, "verify_baseline_integrity.py")))
    reg("V3b", "o mesmo relatório, verificador dentro do repositório, rodado na pasta do atacante", roda(["--report", p3], att))
    # V4 chave passada com expoente 1: a 'assinatura' é o próprio bloco codificado, sem chave privada
    r4 = adultera(copy.deepcopy(base)); rb4 = recalc(r4)
    k4 = dict(falsa, public_exponent=1, modulus="f" * 512); r4["digital_signature"] = em(rb4).hex()
    pk4 = grava("k4.json", k4); p4 = grava("v4.json", r4)
    reg("V4", "--public-key com expoente 1 e assinatura sem chave privada", roda(["--report", p4, "--public-key", pk4], TREE))
    # V5 fingerprint do relatório diferente da chave
    r5 = adultera(copy.deepcopy(base)); rb5 = recalc(r5); r5["public_key_fingerprint"] = "0" * 64
    r5["digital_signature"] = pow(int.from_bytes(em(rb5), "big"), d, n).to_bytes(256, "big").hex()
    pk5 = grava("k5.json", falsa); p5 = grava("v5.json", r5)
    reg("V5", "chave do atacante via --public-key; fingerprint do relatório não confere com a do arquivo da chave", roda(["--report", p5, "--public-key", pk5], TREE))
    # V5b chave do atacante via --public-key, fingerprint coerente: o rótulo diz se a chave é a oficial?
    r5b = adultera(copy.deepcopy(base)); rb5b = recalc(r5b); r5b["public_key_fingerprint"] = falsa["fingerprint_sha256"]
    r5b["digital_signature"] = pow(int.from_bytes(em(rb5b), "big"), d, n).to_bytes(256, "big").hex(); p5b = grava("v5b.json", r5b)
    reg("V5b", "chave do atacante via --public-key, fingerprint igual à oficial declarada", roda(["--report", p5b, "--public-key", pk5], TREE))
    reg("V5r", "o mesmo com --require-signature", roda(["--report", p5b, "--public-key", pk5, "--require-signature"], TREE))
    reg("V0r", "relatório oficial com --require-signature", roda(["--report", REF, "--require-signature"], TREE))
    # V6 fingerprint oficial é recalculável a partir do módulo?
    m = OFFKEY["modulus"]; nn = int(m, 16)
    cands = [m.encode(), nn.to_bytes(256, "big"), json.dumps({"modulus": m, "public_exponent": OFFKEY["public_exponent"]}, sort_keys=True, separators=(",", ":")).encode()]
    ok = any(hashlib.sha256(c).hexdigest() == OFFKEY.get("fingerprint_sha256") for c in cands)
    res.append({"arvore": LABEL, "caso": "V6", "desc": "fingerprint oficial recalculável do módulo por formas comuns", "rc": None, "recalculavel": ok})
    print("V6", ok)
with open(OUT, "a") as f:
    for r in res: f.write(json.dumps(r, ensure_ascii=False) + "\n")
