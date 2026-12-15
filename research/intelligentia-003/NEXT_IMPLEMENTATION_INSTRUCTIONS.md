# INTELLIGENTIA 003 — instruções para a implementação local na candidata pós-CORRECTIO

Ordem e critérios para levar os resultados comprovados para a candidata. Não aplicar na `main` nem na candidata
auditada; não mudar percentuais oficiais.

## 1. Montar a base
1. alpha.2 `89f3b4f`.
2. Patches CORRECTIO, nesta ordem: `new01_atomic_quota`, `new02_tool_broker`, `new03_storage_mirror`,
   `def03_process_group_wait`, `def06_bridge_revision_fence`, `def16_17_guarded_connection`,
   `mcp_runtime_init_lock` (`research/correctio-001/patches`).
3. `research/intelligentia-002/patches/0001-knowledge-verified-retrieval.patch`.
4. `research/intelligentia-003/patches/0002-knowledge-migration-and-batched-observations.patch`.
5. Copiar `research/intelligentia-003/tests/test_knowledge_migration.py` e
   `research/intelligentia-002/tests/test_verified_retrieval.py` para `tests/`.

Aceite: suíte inteira sem regressão nova (referência Linux: 1307 ok; as 3 falhas antigas são `regex` opcional,
poluição de host em `test_phase4d1_runtime` e bundle de frontend em `test_phase4d2`). Repetir em Windows e macOS.

## 2. Migrar um banco real (por projeto, supervisor)
```python
from ai_coordinator.knowledge_migration import KnowledgeMigration
m = KnowledgeMigration(core)              # core = UnifiedKnowledgeCore da instância
inv = m.inventory(supervisor)             # o que sumiria no modo verificado (would_vanish, vanish_ratio)
plan = m.plan(supervisor)                 # vínculos propostos + itens "needs_source" + plan_digest
m.apply_plan(supervisor, plan)            # recusa se o digest não bater com um plano novo; uma transação; registrado
m.switch_to_verified(supervisor)          # recusa se vanish_ratio > max_vanish_ratio (padrão 0), sem force
```
Antes de trocar, revisar `needs_source`: são itens que hoje aparecem e passariam a exigir consulta explícita.

Rollback: `AI_COORDINATOR_KNOWLEDGE_TRUST=legacy` no ambiente (imediato, sem tocar no banco) ou
`m.rollback(supervisor, to="legacy")`. Vínculos ficam gravados.

Aceite de desempenho (já medido aqui em Linux, repetir na homologação): p50 de `find_observations` ≤ 2x `legacy`
e de `find_trusted` ≤ 1,5x com 5 mil e 20 mil registros (`experiments/e11_overhead.py`,
`experiments/e11b_overhead_shared_keys.py`).

## 3. Tamanho de tarefa no agendador
Ainda é protótipo (`prototypes/size_resolver.py`, sobre o G3 da 002). Para implementar:
- campo opcional `size_hint` na tarefa (`small`/`big`); nunca obrigatório;
- estimador por categoria (janela 12, mínimo 3 amostras) e confiabilidade por solicitante (limite 0,7, mínimo 4);
- ordem: declarado confiável → estimado → fallback 8 (meio). Não usar fallback "grande";
- o tamanho só entra no resgate de tarefa viável (`latest_start`); admissão, cota e segurança não dependem dele.
Aceite: reproduzir E10 contra o agendador real com 0 violações e pior célula ≥ `hybrid_001`.

## 4. Tokens
Não integrar nada de eficiência de tokens antes da bateria real (`harness/PROTOCOL.md`). Hipóteses a confirmar ou
derrubar: mapa completo sempre carregado piora tarefa pequena; mapa seletivo + pré-leitura reduz; caminho rápido
com memória verificada evita chamadas sem perder exatidão.
