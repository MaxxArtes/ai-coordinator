"""P-Y89: o insight herda a visibilidade mais restrita das lições que copia; conectar projetos sem lista de
autorização só leva lições globais; os textos do insight passam pela lista única de segredos (P-U85, se houver);
no modo estrito (P-H59, se houver) explorar, conectar, reavaliar, promover e arquivar com papel humano pela CLI
exigem concessão 'memory_human'.

Uso: python3 apply_y89.py <raiz_da_arvore>   (idempotente; falha se o texto esperado não estiver lá)
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
ins = root / "src/ai_coordinator/insights.py"
cli = root / "src/ai_coordinator/cli.py"
s = ins.read_text(encoding="utf-8")
if "P-Y89" in s:
    print("ja aplicado")
    sys.exit(0)


def troca(txt, a, b):
    assert txt.count(a) == 1, a[:80]
    return txt.replace(a, b)


s = troca(s, '''now = lambda: dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
''', '''now = lambda: dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

# P-Y89: um insight nunca fica mais visivel que a licao mais restrita que ele copia.
try:
    from . import secret_scrub as _secret_scrub_y89
except ImportError:  # pragma: no cover - arvore sem P-U85
    _secret_scrub_y89 = None

_VIS_ORDEM_Y89 = {"private_human": 0, "project_shared": 1, "global_authorized": 2}


def _mais_restrita_y89(*visibilidades: Optional[str]) -> str:
    vis = [v for v in visibilidades if v]
    return min(vis, key=lambda v: _VIS_ORDEM_Y89.get(v, 0)) if vis else "private_human"


def _limpa_y89(valor: Any) -> Any:
    if _secret_scrub_y89 is None:
        return valor
    if isinstance(valor, str):
        return _secret_scrub_y89.scrub_text(valor, "[REDACTED]")
    if isinstance(valor, list):
        return [_limpa_y89(v) for v in valor]
    if isinstance(valor, dict):
        return {k: _limpa_y89(v) for k, v in valor.items()}
    return valor
''')

# record_insight: limpa os textos antes de gravar
s = troca(s, '''        insight.project_id = normalize_project_id(insight.project_id) or insight.project_id.strip()
        insight.validate()
''', '''        insight.project_id = normalize_project_id(insight.project_id) or insight.project_id.strip()
        for campo in ("content", "alternatives", "suggested_first_step", "provenance", "metadata"):
            setattr(insight, campo, _limpa_y89(getattr(insight, campo)))
        insight.validate()
''')

# helper de visibilidade das experiencias usadas
s = troca(s, '''    def set_autonomy_level(self, level: str) -> None:''', '''    def _visibilidade_experiencias_y89(self, ids: List[str]) -> List[str]:
        ids = [i for i in ids if i]
        if not ids:
            return []
        marcas = ",".join("?" for _ in ids)
        rows = self.db.execute(
            f"SELECT id, visibility FROM experience_records WHERE id IN ({marcas})", ids
        ).fetchall()
        achadas = {r[0]: r[1] for r in rows}
        # id que sumiu conta como privado (fail-closed)
        return [achadas.get(i, "private_human") for i in ids]

    def set_autonomy_level(self, level: str) -> None:''')

# explore: herda a visibilidade das licoes
s = troca(s, '''        slug = re.sub(r"[^a-zA-Z0-9_-]", "_", topic_or_goal[:30]).strip("_") or "topic"''',
          '''        visibility = _mais_restrita_y89(
            visibility, *self._visibilidade_experiencias_y89([l["experience_id"] for l in past_lessons])
        )

        slug = re.sub(r"[^a-zA-Z0-9_-]", "_", topic_or_goal[:30]).strip("_") or "topic"''')

# connect: sem lista de autorizacao, agente/worker so leva licao global para outro projeto
s = troca(s, '''        if not source_lessons:
            return None

        primary = source_lessons[0]''', '''        if (
            caller_role in ("worker", "agent")
            and caller_authorized_projects is None
            and not (set(project_id_candidates(src_proj)) & set(project_id_candidates(tgt_proj)))
        ):
            source_lessons = [l for l in source_lessons if l.visibility == ExperienceVisibility.GLOBAL_AUTHORIZED]

        if not source_lessons:
            return None

        primary = source_lessons[0]''')
s = troca(s, '''            type=InsightType.CROSS_PROJECT_CONNECTION,
            author=author,
            origin="insight_engine_connect",
            visibility=ExperienceVisibility.PROJECT_SHARED,''', '''            type=InsightType.CROSS_PROJECT_CONNECTION,
            author=author,
            origin="insight_engine_connect",
            visibility=_mais_restrita_y89(ExperienceVisibility.PROJECT_SHARED, primary.visibility),''')

# reevaluate: herda a visibilidade da correcao usada
s = troca(s, '''            type=InsightType.RE_EVALUATION,
            author="agent",
            origin="trajectory_reevaluation",
            visibility=ExperienceVisibility.PROJECT_SHARED,''', '''            type=InsightType.RE_EVALUATION,
            author="agent",
            origin="trajectory_reevaluation",
            visibility=_mais_restrita_y89(
                ExperienceVisibility.PROJECT_SHARED, *(r.visibility for r in remedies[:1])
            ),''')
ins.write_text(s, encoding="utf-8")

# CLI: no modo estrito, papel humano no motor de insights exige concessao (so arvores com P-H59)
if (root / "src/ai_coordinator/human_authority.py").exists():
    c = cli.read_text(encoding="utf-8")
    c = troca(c, '''            proj = _resolve_proj(args.project)
            if getattr(args, "autonomy_level", None):
                store.set_insight_autonomy_level(args.autonomy_level)
''', '''            proj = _resolve_proj(args.project)
            # P-Y89: no modo estrito, papel humano no motor de insights exige concessao memory_human
            if args.caller_role == "human" and hasattr(store, "_require_human_grant"):
                alvos = {proj}
                if getattr(args, "connect", None):
                    alvos = {_resolve_proj(args.from_project) if getattr(args, "from_project", None) else proj,
                             _resolve_proj(args.to_project) if getattr(args, "to_project", None) else proj}
                for alvo in sorted(alvos):
                    store._require_human_grant("memory_human", project=alvo)
            if getattr(args, "autonomy_level", None):
                store.set_insight_autonomy_level(args.autonomy_level)
''')
    cli.write_text(c, encoding="utf-8")
print("aplicado")
