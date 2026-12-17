"""Mutacoes de P-W94: cada uma deve ser pega por tests/test_w94_worker_audit.py. Uso: python3 -I -B m94_mutations.py <arvore_com_patch> <teste>"""
import shutil, subprocess, sys, tempfile, os
from pathlib import Path
src = Path(sys.argv[1]); teste = sys.argv[2]
M = [
 ("M1 assinatura externa volta ao dominio da tabela", 'payload = f"EXTERNAL_ANCHOR_V1:{seq_num}', 'payload = f"ANCHOR:{seq_num}'),
 ("M2 sem aviso de ancora legada", "if hmac.compare_digest(ext_sig, self._legacy_anchor_signature(ext_seq, ext_hash, ext_time)):", "if False:"),
 ("M3 reconcile nao recusa ancora a frente", "if e_seq > seq_num or (e_seq == seq_num and e_hash != chain_hash):", "if False:"),
 ("M4 reconcile nao recusa divergencia na mesma seq", " or (e_seq == seq_num and e_hash != chain_hash)", ""),
 ("M5 sem marcador de reconciliacao", 'if estado != "sincronizada":', "if False:"),
 ("M6 reason sem limpeza", "        reason = scrub_audit_text(reason)\n", ""),
 ("M7 argv sem redacao do valor seguinte", "redact_next = True\n", "redact_next = False\n"),
 ("M8 sem chave senha", '"passwd", "pwd", "senha", ', '"passwd", "pwd", '),
 ("M9 metricas numericas apagadas", "all(h in _METRIC_SAFE_MARKERS for h in hits)", "False"),
 ("M10 booleano tratado como metrica", "                    and not isinstance(v, bool)\n", ""),
 ("M11 credencial em URI mantida", 'r"\\1[REDACTED]@"', 'r"\\g<0>"'),
 ("M12 padrao chave=valor desligado", "(?:senha|password|passwd|pwd|secret|api[_-]?key|token|cookie)", "(?:zzzz)"),
]
pegas = 0
for nome, old, new in M:
    tmp = Path(tempfile.mkdtemp(prefix="m94_"))
    shutil.copytree(src / "src", tmp / "src")
    f = tmp / "src/ai_coordinator/worker_audit.py"
    s = f.read_text(encoding="utf-8")
    if s.count(old) != 1:
        print(f"{nome}: TEXTO NAO ENCONTRADO ({s.count(old)})"); shutil.rmtree(tmp); continue
    f.write_text(s.replace(old, new), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(tmp / "src"), PYTHONDONTWRITEBYTECODE="1", PATH="/usr/bin:/bin")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", teste], cwd=tmp, env=env, capture_output=True, text=True, timeout=110)
    ok = r.returncode != 0
    pegas += ok
    print(f"{nome}: {'pega' if ok else 'SOBREVIVEU'} ({r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''})")
    shutil.rmtree(tmp, ignore_errors=True)
print(f"TOTAL {pegas}/{len(M)}")
