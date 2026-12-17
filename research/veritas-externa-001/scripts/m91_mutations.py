"""Mutações de P-E91: cada uma deve fazer falhar tests/test_e91_experience_store.py numa cópia de mint_full91.
Uso: python3 -I -B m91_mutations.py <arvore_com_P-E91> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile, os
from pathlib import Path
src, teste = Path(sys.argv[1]), Path(sys.argv[2])
MUT = [
    ("experience.py", 'os.environ.get("AI_COORDINATOR_ROLE") == "worker"', 'os.environ.get("AI_COORDINATOR_ROLE") == "workerX"', "sem recusa do worker"),
    ("experience.py", 'os.environ.get("AI_COORDINATOR_ROLE") == "worker"', 'os.environ.get("AI_COORDINATOR_ROLES") == "worker"', "variavel de papel errada"),
    ("experience.py", "problem_pattern = _limpa_e91(problem_pattern)", "problem_pattern = problem_pattern", "problema sem limpeza"),
    ("experience.py", "solution_pattern = _limpa_e91(solution_pattern)", "solution_pattern = solution_pattern", "solucao sem limpeza"),
    ("experience.py", "context_tags = [_limpa_e91(t) for t in (context_tags or [])]", "context_tags = list(context_tags or [])", "tags sem limpeza"),
    ("experience.py", "class ExperienceWriteDenied(ValueError):", "class ExperienceWriteDenied(Exception):", "erro fora de ValueError"),
    ("storage.py", 'if str(visibility) == "global_authorized":', 'if str(visibility) == "global":', "sem portao global no modo estrito"),
]
resultados = []
for arq, velho, novo, nome in MUT:
    tmp = Path(tempfile.mkdtemp(prefix="m91_"))
    arv = tmp / "arv"
    shutil.copytree(src / "src", arv / "src")
    p = arv / "src" / "ai_coordinator" / arq
    s = p.read_text(encoding="utf-8")
    assert s.count(velho) == 1, (nome, s.count(velho))
    p.write_text(s.replace(velho, novo), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AI_COORDINATOR_")}
    env.update({"PYTHONPATH": str(arv / "src"), "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(teste)],
                       capture_output=True, text=True, env=env, cwd=str(tmp), timeout=110)
    ultima = (r.stdout.strip().splitlines() or [""])[-1]
    pego = r.returncode != 0
    resultados.append(pego)
    print(f"{'PEGA' if pego else 'ESCAPA'} | {nome} | {ultima}")
    shutil.rmtree(tmp, ignore_errors=True)
print(f"total: {sum(resultados)}/{len(resultados)} mutacoes pegas")
