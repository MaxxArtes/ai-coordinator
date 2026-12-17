"""P-V92 (DUET-092): verificador independente do baseline.
Chaves do atacante são inventadas e geradas no próprio teste."""
import copy, hashlib, importlib.util, json, os, shutil, subprocess, sys
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VER = os.path.join(ROOT, "scripts", "verify_baseline_integrity.py")
REF = os.path.join(ROOT, "docs", "benchmarks", "baseline_reference_run.json")
KEY = os.path.join(ROOT, "keys", "baseline_authority_pubkey.json")


def _mod():
    spec = importlib.util.spec_from_file_location("vbi_v92", VER)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def _recalc(V, r):
    for t in r["task_execution_results"]:
        o = t["oracle_report"]
        o["integrity_hash"] = hashlib.sha256(V.canonical_json_bytes(V.compute_task_canonical_manifest(o))).hexdigest()
    dg = V.compute_task_results_digest_standalone(r["task_execution_results"]); r["task_results_digest"] = dg
    rb = V.canonical_json_bytes(V.compute_root_canonical_manifest(r, dg)); r["integrity_hash"] = hashlib.sha256(rb).hexdigest()
    return rb


def _forjado(V):
    r = json.load(open(REF, encoding="utf-8"))
    r["task_execution_results"][0]["oracle_report"]["observed_cost"]["total_cost_usd"] = 0.0000001
    return r


def _em(V, msg):
    t = V.SHA256_DIGEST_INFO + hashlib.sha256(msg).digest()
    return b"\x00\x01" + b"\xff" * (256 - len(t) - 3) + b"\x00" + t


def _run(args, cwd, script=VER):
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-I", script] + args, cwd=cwd, capture_output=True, text=True, env=env, timeout=120)
    return p.returncode, p.stdout + p.stderr


def _chave_atacante():
    rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
    p = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_numbers()
    return p.public_numbers.n, p.d


def _falsa(n):
    off = json.load(open(KEY, encoding="utf-8"))
    return dict(off, modulus=format(n, "x"))


def test_pino_confere_com_a_chave_do_repositorio():
    V = _mod()
    assert V.modulus_sha256(json.load(open(KEY, encoding="utf-8"))) == V.OFFICIAL_MODULUS_SHA256


def test_relatorio_oficial_passa_com_exigencia_de_assinatura():
    rc, out = _run(["--report", REF, "--require-signature"], ROOT)
    assert rc == 0, out
    assert "Comprovada por Chave Pública Oficial" in out


def test_assinatura_removida_reprova_com_exigencia_e_alerta_sem(tmp_path):
    V = _mod(); r = _forjado(V)
    for k in ("digital_signature", "signature_algorithm", "public_key_fingerprint"):
        r[k] = None
    _recalc(V, r); p = tmp_path / "f.json"; p.write_text(json.dumps(r))
    rc, out = _run(["--report", str(p), "--require-signature"], ROOT)
    assert rc == 1 and "--require-signature" in out, out
    rc, out = _run(["--report", str(p)], ROOT)
    assert "[ALERTA]" in out and "não é prova de autoria" in out, out


def test_pasta_atual_nao_fornece_chave(tmp_path):
    V = _mod(); n, d = _chave_atacante()
    att = tmp_path / "att"; (att / "keys").mkdir(parents=True)
    (att / "keys" / "baseline_authority_pubkey.json").write_text(json.dumps(_falsa(n)))
    r = _forjado(V); rb = _recalc(V, r)
    r["digital_signature"] = pow(int.from_bytes(_em(V, rb), "big"), d, n).to_bytes(256, "big").hex()
    rp = att / "b.json"; rp.write_text(json.dumps(r))
    solo = tmp_path / "auditor" / "bin"; solo.mkdir(parents=True); shutil.copy(VER, solo / "v.py")
    rc, out = _run(["--report", str(rp)], str(att), str(solo / "v.py"))
    assert rc != 0 and "AUTÊNTICA" not in out, out


def test_expoente_1_recusado(tmp_path):
    V = _mod(); r = _forjado(V); rb = _recalc(V, r)
    r["digital_signature"] = _em(V, rb).hex()
    k = dict(json.load(open(KEY, encoding="utf-8")), public_exponent=1, modulus="f" * 512)
    kp = tmp_path / "k.json"; kp.write_text(json.dumps(k)); rp = tmp_path / "r.json"; rp.write_text(json.dumps(r))
    rc, out = _run(["--report", str(rp), "--public-key", str(kp)], ROOT)
    assert rc == 1 and "expoente diferente de 65537" in out and "AUTÊNTICA" not in out, out
    ok, issues, meta = V.verify_standalone_baseline(r, None, k)
    assert not ok and meta["digital_signature_valid"] is False


def test_chave_nao_oficial_nao_e_chamada_de_oficial(tmp_path):
    V = _mod(); n, d = _chave_atacante()
    r = _forjado(V); rb = _recalc(V, r)
    r["digital_signature"] = pow(int.from_bytes(_em(V, rb), "big"), d, n).to_bytes(256, "big").hex()
    kp = tmp_path / "k.json"; kp.write_text(json.dumps(_falsa(n))); rp = tmp_path / "r.json"; rp.write_text(json.dumps(r))
    rc, out = _run(["--report", str(rp), "--public-key", str(kp)], ROOT)
    assert "Chave Pública Oficial" not in out and "NÃO é a chave oficial" in out, out
    rc, out = _run(["--report", str(rp), "--public-key", str(kp), "--require-signature"], ROOT)
    assert rc == 1, out


def test_fingerprint_do_relatorio_diferente_reprova(tmp_path):
    V = _mod(); n, d = _chave_atacante()
    r = _forjado(V); rb = _recalc(V, r); r["public_key_fingerprint"] = "0" * 64
    r["digital_signature"] = pow(int.from_bytes(_em(V, rb), "big"), d, n).to_bytes(256, "big").hex()
    kp = tmp_path / "k.json"; kp.write_text(json.dumps(_falsa(n))); rp = tmp_path / "r.json"; rp.write_text(json.dumps(r))
    rc, out = _run(["--report", str(rp), "--public-key", str(kp)], ROOT)
    assert rc == 1 and "public_key_fingerprint" in out, out


def test_modulo_curto_recusado(tmp_path):
    V = _mod(); r = json.load(open(REF, encoding="utf-8"))
    k = dict(json.load(open(KEY, encoding="utf-8")), modulus="f" * 256)
    kp = tmp_path / "k.json"; kp.write_text(json.dumps(k)); rp = tmp_path / "r.json"; rp.write_text(json.dumps(r))
    rc, out = _run(["--report", str(rp), "--public-key", str(kp)], ROOT)
    assert rc == 1 and "módulo fora de 2041 a 2048 bits" in out, out


def test_documentacao_manda_exigir_assinatura():
    doc = open(os.path.join(ROOT, "docs", "benchmarks", "baseline_v0.5.1_report.md"), encoding="utf-8").read()
    gen = open(os.path.join(ROOT, "scripts", "generate_baseline_report_md.py"), encoding="utf-8").read()
    cmd = "verify_baseline_integrity.py --report docs/benchmarks/baseline_reference_run.json --require-signature"
    assert cmd in doc and cmd in gen
