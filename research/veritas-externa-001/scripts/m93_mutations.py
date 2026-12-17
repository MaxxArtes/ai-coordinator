"""Mutacoes de P-A93: cada uma desfaz uma parte do patch numa copia de m_p93; o teste deve falhar."""
import os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/m_p93"
MA = "src/ai_coordinator/manifest_auth.py"; AQ = "src/ai_coordinator/openrouter/atomic_quota.py"; PP = "scripts/prepare_pilot_text_call.py"
MUT = [
 ("M1 sem checagem de espacos", MA, 'for _fname in ("authorization_id", "execution_scope_id"):', "for _fname in ():"),
 ("M2 so pontas, sem invisiveis", MA, "if _fval != _fval.strip() or any(ch.isspace() or not ch.isprintable() for ch in _fval):", "if _fval != _fval.strip():"),
 ("M3 identidade com espaco aceita", MA, "if self.authorizer_identity != self.authorizer_identity.strip():", "if False:"),
 ("M4 sem prazo maximo", MA, "(exp_dt - iss_dt) > MAX_MANIFEST_LIFETIME", "(exp_dt - iss_dt) > dt.timedelta(days=100000)"),
 ("M5 janela negativa aceita", MA, "elif exp_dt <= iss_dt or", "elif exp_dt < iss_dt - dt.timedelta(days=1) or"),
 ("M6 aprovacao sem autoridade aceita", MA, "elif human_approval is not None and resolved_authority is None:", "elif False:"),
 ("M7 modo estrito ignorado", MA, "elif human_approval is None and require_human_approval:", "elif False:"),
 ("M8 loja sem modo estrito", AQ, "require_human_approval=True,", "require_human_approval=False,"),
 ("M9 piloto volta a autoconfiar", PP, "            if not os.path.exists(default_ts_path):\n", "            if False:\n"),
 ("M10 piloto legado sempre aceito", PP, "    if not allow_unsigned_legacy:\n", "    if False:\n"),
 ("M11 motivo booleano sem aviso", MA, '"(boolean consent only: no authenticated human approval was checked)"', '""'),
 ("M12 prazo de 40 dias", MA, "MAX_MANIFEST_LIFETIME = dt.timedelta(days=30)", "MAX_MANIFEST_LIFETIME = dt.timedelta(days=40)"),
]
caught = 0
for name, rel, old, new in MUT:
    tmp = tempfile.mkdtemp(prefix="m93_"); dst = os.path.join(tmp, "t")
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    p = os.path.join(dst, rel); s = open(p, encoding="utf-8").read()
    if s.count(old) != 1:
        print(f"{name}: TRECHO AUSENTE ({s.count(old)})"); shutil.rmtree(tmp); continue
    open(p, "w", encoding="utf-8").write(s.replace(old, new))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PATH="/usr/bin:/bin", PYTHONPATH=os.path.join(dst, "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_a93_manifest_auth.py"],
                       cwd=dst, env=env, capture_output=True, text=True, timeout=300)
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    ok = r.returncode != 0; caught += ok
    print(f"{name}: {'PEGA' if ok else 'ESCAPOU'} ({last})")
    shutil.rmtree(tmp)
print(f"total: {caught}/{len(MUT)} pegas")
