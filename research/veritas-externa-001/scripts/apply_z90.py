"""P-Z90 (DUET-090): a reconstrução de rota não solta dependências nem esconde o que muda.

Uso: python3 -I -B apply_z90.py <raiz_da_arvore>
1. Com ponto de reconexão escolhido, os sucessores naturais do nó com falha continuam ligados às saídas da rota nova
   (a lista reconnection_points continua sendo a escolhida; os religados vão para o resumo e os metadados).
2. Nó de substituição precisa chegar 'pending'.
3. Aresta de substituição precisa tocar um nó novo; aresta entre nós que já existiam é recusada.
4. Lista de arestas vazia e explícita é respeitada (nós em paralelo); só None vira cadeia.
5. O resumo automático lista religados e arestas para nós existentes, e vai sempre junto do resumo de quem propõe.
6. A prévia ganha rewired_node_ids (nós antigos cujas dependências diretas mudaram) e avisa sobre nó concluído substituído.
"""
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "src/ai_coordinator/reconstruction.py"
s = p.read_text(encoding="utf-8")
JA = "P-Z90" in s
if JA:
    print("ja aplicado", p)


def rep(a, b):
    global s
    if JA:
        return
    assert s.count(a) == 1, (a[:70], s.count(a))
    s = s.replace(a, b)


rep("""    # Add replacement nodes
    rep_node_ids = set()
    for rep_node in replacement_nodes:
        rep_node.validate()
""", """    # Add replacement nodes
    rep_node_ids = set()
    for rep_node in replacement_nodes:
        rep_node.validate()
        # P-Z90 (D90-2): no novo chega pendente; concluido ou pulado liberaria o que vem depois sem trabalho feito.
        if rep_node.status != "pending":
            raise DagValidationError(
                f"No de substituicao '{rep_node.node_id}' deve chegar com status 'pending' (recebido '{rep_node.status}')"
            )
""")
rep("""    rep_edges: List[PlanEdge] = replacement_edges or []
    # If no replacement edges provided and multiple replacement nodes, connect them in a linear sequence
    if not rep_edges and len(replacement_nodes) > 1:
""", """    # P-Z90 (D90-3): lista vazia explicita quer dizer nos em paralelo; so a ausencia vira cadeia.
    rep_edges: List[PlanEdge] = list(replacement_edges) if replacement_edges is not None else []
    if replacement_edges is None and len(replacement_nodes) > 1:
""")
rep("""    # Add internal replacement edges
    for e in rep_edges:
        e.validate()
        new_edges.append(PlanEdge.from_dict(e.to_dict()))
""", """    # Add internal replacement edges
    extra_links: List[str] = []
    for e in rep_edges:
        e.validate()
        # P-Z90 (D90-2): aresta de substituicao precisa tocar um no novo.
        if e.from_node not in rep_node_ids and e.to_node not in rep_node_ids:
            raise DagValidationError(
                f"Aresta de substituicao '{e.from_node}' -> '{e.to_node}' liga dois nos que ja existiam; use uma revisao do plano"
            )
        if e.from_node not in rep_node_ids or e.to_node not in rep_node_ids:
            extra_links.append(f"{e.from_node}->{e.to_node}")
        new_edges.append(PlanEdge.from_dict(e.to_dict()))
""")
rep("""    # Wire exit nodes of replacement to reconnection points
    for exit_node in exit_nodes:
        for rec_node in reconnection_points:
            new_edges.append(PlanEdge(from_node=exit_node, to_node=rec_node))
""", """    # Wire exit nodes of replacement to reconnection points
    for exit_node in exit_nodes:
        for rec_node in reconnection_points:
            new_edges.append(PlanEdge(from_node=exit_node, to_node=rec_node))

    # P-Z90 (D90-1): os sucessores naturais do no com falha nao perdem a dependencia quando o ponto de reconexao
    # escolhido e outro; continuam esperando a rota nova.
    preserved_successors = [n for n in natural_reconnections if n not in reconnection_points]
    for exit_node in exit_nodes:
        for succ in preserved_successors:
            new_edges.append(PlanEdge(from_node=exit_node, to_node=succ))
""")
rep("""        f"Ponto de reconexao estabelecido em [{rec_names}]."
    )
""", """        f"Ponto de reconexao estabelecido em [{rec_names}]."
    )
    if preserved_successors:
        diff_summary += (
            f" Sucessores do no com falha mantidos atras da rota nova: [{', '.join(preserved_successors)}]."
        )
    if extra_links:
        diff_summary += f" Arestas da rota nova com nos existentes: [{', '.join(extra_links)}]."
""")
# propose: resumo automatico sempre presente
rep("""        final_diff = diff_summary or auto_diff
""", """        # P-Z90 (D90-1): o resumo de quem propoe nao substitui o automatico, que diz o que muda de fato.
        final_diff = f"{diff_summary} || Resumo automatico: {auto_diff}" if diff_summary else auto_diff
""")
# preview: nao afetados de verdade e aviso sobre no concluido
rep("""    warnings: List[str] = field(default_factory=list)

    def to_dict""", """    warnings: List[str] = field(default_factory=list)
    # P-Z90 (D90-1): nos antigos cujas dependencias diretas mudaram (inclui os religados atras da rota nova).
    rewired_node_ids: List[str] = field(default_factory=list)

    def to_dict""")
rep("""        unaffected = [nid for nid in new_nodes if nid not in rep_ids]

        warnings: List[str] = []
""", """        unaffected = [nid for nid in new_nodes if nid not in rep_ids]
        # P-Z90 (D90-1): mostrar quem teve as dependencias diretas mudadas.
        def _preds(edges):
            out: Dict[str, Set[str]] = {}
            for e in edges:
                out.setdefault(e.to_node, set()).add(e.from_node)
            return out
        _old_p, _new_p = _preds(base_rev.edges), _preds(new_edges)
        rewired = sorted(nid for nid in unaffected if _old_p.get(nid, set()) != _new_p.get(nid, set()))

        warnings: List[str] = []
        _failed = base_rev.nodes.get(failed_node_id)
        if _failed is not None and _failed.status == "completed":
            warnings.append(
                f"Atencao: o no substituido '{failed_node_id}' ja estava concluido; a rota nova refaz esse trabalho."
            )
""")
rep("""            diff_summary=diff_summary,
            warnings=warnings,
        )""", """            diff_summary=diff_summary,
            warnings=warnings,
            rewired_node_ids=rewired,
        )""")
if not JA:
    p.write_text(s, encoding="utf-8")
    print("aplicado", p)

# 7. P-Z90 (D90-4, lacuna do meu P-U34): nas arvores com P-U34, erro de plano tambem sai como JSON curto.
c = Path(sys.argv[1]) / "src/ai_coordinator/cli.py"
cs = c.read_text(encoding="utf-8")
a = "_CLI_HANDLED_ERRORS = (ValueError, OSError, sqlite3.Error, KeyError, HumanWorkspaceError)\n"
if a in cs and "P-Z90" not in cs:
    cs = cs.replace(a, "# P-Z90 (D90-4): erros de plano (ciclo, no inexistente, proposta nao aprovada) tambem saem como JSON.\n"
                       "from .dag import DagError as _DagErrorZ90  # noqa: E402\n"
                       "_CLI_HANDLED_ERRORS = (ValueError, OSError, sqlite3.Error, KeyError, HumanWorkspaceError, _DagErrorZ90)\n")
    c.write_text(cs, encoding="utf-8")
    print("cli aplicado", c)
