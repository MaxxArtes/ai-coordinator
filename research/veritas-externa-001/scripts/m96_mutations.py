"""Mutações para P-B96. Uso: python3 -I -B m96_mutations.py <arvore_com_patch> <arquivo_de_testes>"""
import sys, shutil, subprocess, tempfile, os
from pathlib import Path
src, testes = Path(sys.argv[1]), sys.argv[2]
SB = "src/ai_coordinator/synthetic_benchmark.py"
M = [
 ("M1 checa antes de registrar (comportamento antigo)", SB,
  "            self._committed_tokens += act_tok\n            self._committed_nano += act_nano\n\n            projected_tokens = self._committed_tokens + self._reserved_tokens\n            projected_nano = self._committed_nano + self._reserved_nano\n",
  "            projected_tokens = self._committed_tokens + act_tok + self._reserved_tokens\n            projected_nano = self._committed_nano + act_nano + self._reserved_nano\n            if not (projected_tokens > self.max_tokens or projected_nano > self._max_cost_nano):\n                self._committed_tokens += act_tok\n                self._committed_nano += act_nano\n"),
 ("M2 estouro sem contador", SB, "                self._overrun_commits += 1\n", ""),
 ("M3 trunca em vez de arredondar para cima", SB, "        return max(0, int(math.ceil(v)))", "        return max(0, int(v))"),
 ("M4 custo sem nanodólares (escala 1)", SB, "    _NANO = 1_000_000_000\n", "    _NANO = 1\n"),
 ("M5 teto exclusivo na reserva", SB, "            if projected_tokens > self.max_tokens or projected_nano > self._max_cost_nano:\n                self._rejected_requests += 1\n                raise SharedBudgetExceededError(\n                    f\"Reserva",
  "            if projected_tokens >= self.max_tokens or projected_nano >= self._max_cost_nano:\n                self._rejected_requests += 1\n                raise SharedBudgetExceededError(\n                    f\"Reserva"),
 ("M6 estouro registrado sem avisar", SB, "                self._overrun_commits += 1\n                raise SharedBudgetExceededError(", "                self._overrun_commits += 1\n                if False: raise SharedBudgetExceededError("),
]
mortas = 0
for nome, arq, old, new in M:
    d = Path(tempfile.mkdtemp(prefix="m96_")) / "t"
    shutil.copytree(src, d, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".git"), symlinks=True)
    p = d / arq; s = p.read_text()
    assert s.count(old) == 1, (nome, s.count(old))
    p.write_text(s.replace(old, new))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PATH="/usr/bin:/bin", PYTHONPATH=str(d / "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", testes], cwd=d, env=env, capture_output=True, text=True)
    morta = r.returncode != 0; mortas += morta
    print(f"{nome}: {'morta' if morta else 'SOBREVIVEU'} ({r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]})")
    shutil.rmtree(d.parent, ignore_errors=True)
print(f"total: {mortas}/{len(M)} mortas")
print("equivalente (não contada): tirar a checagem de número finito; round(nan) e round(inf) já levantam ValueError e OverflowError")
