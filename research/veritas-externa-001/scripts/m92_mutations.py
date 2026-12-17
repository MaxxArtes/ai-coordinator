#!/usr/bin/env python3
"""Mutações do P-V92: cada uma desfaz uma parte do patch; o teste tem de pegar."""
import os, shutil, subprocess, sys, tempfile
SRC = sys.argv[1]; OUT = sys.argv[2]
V = "scripts/verify_baseline_integrity.py"
MUT = [
 ("pasta atual volta a ser consultada", V, '    # P-V92: a pasta atual não é mais consultada (quem controla a pasta escolheria a chave)\n',
  '    candidates.append(os.path.join(os.getcwd(), "keys", "baseline_authority_pubkey.json"))\n'),
 ("expoente livre", V, 'if public_key_data.get("public_exponent") != 65537:', 'if False:'),
 ("expoente livre também na verificação", V, ') if pub_exp == 65537 else False', ')'),
 ("qualquer chave vira oficial", V, 'audit_meta["key_is_official"] = bool(key_hash) and hmac.compare_digest(key_hash, OFFICIAL_MODULUS_SHA256)', 'audit_meta["key_is_official"] = True'),
 ("--require-signature sem efeito", V, 'if args.require_signature and not (', 'if False and not ('),
 ("sem alerta", V, '            print(f"  [ALERTA] Relatório', '            pass  # print(f"  [ALERTA] Relatório'),
 ("sem comparar fingerprint", V, 'if digital_sig and rep_fp and key_fp and not hmac', 'if False and not hmac'),
 ("sem limite de tamanho", V, 'if not 2041 <= int(', 'if not 0 <= int('),
 ("documentação sem exigir assinatura", "docs/benchmarks/baseline_v0.5.1_report.md", ' --require-signature\n', '\n'),
 ("pino errado", V, 'OFFICIAL_MODULUS_SHA256 = "6f67', 'OFFICIAL_MODULUS_SHA256 = "0f67'),
]
with open(OUT, "w") as out:
    pegas = 0
    for nome, rel, old, new in MUT:
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("scripts", "docs", "keys"):
                shutil.copytree(os.path.join(SRC, d), os.path.join(tmp, d), ignore=shutil.ignore_patterns("__pycache__"))
            os.makedirs(os.path.join(tmp, "tests")); shutil.copy(os.path.join(SRC, "tests", "test_v92_baseline_verifier.py"), os.path.join(tmp, "tests"))
            p = os.path.join(tmp, rel); s = open(p, encoding="utf-8").read()
            assert s.count(old) >= 1, nome
            open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", os.path.join(tmp, "tests")], cwd=tmp, capture_output=True, text=True,
                               env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"})
            pega = r.returncode != 0; pegas += pega
            ult = (r.stdout.strip().splitlines() or [""])[-1]
            out.write(f"{nome}: {'PEGA' if pega else 'ESCAPOU'} ({ult})\n")
    out.write(f"total: {pegas}/{len(MUT)}\n")
print(open(OUT).read())
