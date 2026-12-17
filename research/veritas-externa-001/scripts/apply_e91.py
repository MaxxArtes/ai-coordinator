"""Aplica P-E91 (DUET-091) numa árvore: o worker não grava na memória coletiva, o texto da lição passa pela
limpeza de segredos (onde há P-U85) e, nas árvores com P-H59, lição global pede concessão humana para todos
os projetos no modo estrito. Idempotente.

Uso: python3 -I -B apply_e91.py <raiz_da_arvore>
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
pkg = root / "src" / "ai_coordinator"


def troca(s, velho, novo, nome):
    if novo in s:
        return s
    if s.count(velho) != 1:
        raise SystemExit(f"{nome}: trecho esperado {s.count(velho)} vezes")
    return s.replace(velho, novo)


p = pkg / "experience.py"
s = p.read_text(encoding="utf-8")
s = troca(s, '''import uuid
''', '''import uuid
import os

# P-E91: o coordenador e o unico escritor da memoria coletiva; worker nao grava licao.
try:
    from . import secret_scrub as _secret_scrub_e91
except ImportError:  # pragma: no cover - arvore sem P-U85
    _secret_scrub_e91 = None


class ExperienceWriteDenied(ValueError):
    """Gravacao de licao recusada (P-E91)."""


def _limpa_e91(valor: Any) -> Any:
    if _secret_scrub_e91 is None or not isinstance(valor, str):
        return valor
    return _secret_scrub_e91.scrub_text(valor, "[REDACTED]")
''', "experience.py imports")
s = troca(s, '''        """Create and persist an auditable experience record."""
        rec_id = record_id or f"exp-{uuid.uuid4().hex[:12]}"
''', '''        """Create and persist an auditable experience record."""
        if os.environ.get("AI_COORDINATOR_ROLE") == "worker":
            raise ExperienceWriteDenied(
                "Worker nao grava na memoria coletiva: devolva a licao no resultado; o coordenador revisa e registra"
            )
        problem_pattern = _limpa_e91(problem_pattern)
        solution_pattern = _limpa_e91(solution_pattern)
        context_tags = [_limpa_e91(t) for t in (context_tags or [])]
        rec_id = record_id or f"exp-{uuid.uuid4().hex[:12]}"
''', "experience.py record_experience")
p.write_text(s, encoding="utf-8")

p = pkg / "storage.py"
s = p.read_text(encoding="utf-8")
velho = '''        if str(author) == "human" or str(visibility) == "private_human":
            self._require_human_grant(_human_authority.OP_MEMORY_HUMAN, project=project_id)
        return self.experience_store.record_experience(
'''
if velho in s:
    s = troca(s, velho, '''        if str(author) == "human" or str(visibility) == "private_human":
            self._require_human_grant(_human_authority.OP_MEMORY_HUMAN, project=project_id)
        if str(visibility) == "global_authorized":
            # P-E91: licao global chega a todos os projetos; no modo estrito pede concessao para todos ("*").
            self._require_human_grant(_human_authority.OP_MEMORY_HUMAN, project="*")
        return self.experience_store.record_experience(
''', "storage.py record_experience")
    p.write_text(s, encoding="utf-8")
    print("storage: portao global aplicado")
else:
    print("storage: sem P-H59, so experience.py")
print("ok", root)
