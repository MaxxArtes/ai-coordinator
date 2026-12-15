# INTELLIGENTIA 002 — Instruções para a próxima implementação

Alvo: alpha.3 ou a candidata posterior à CORRECTIO. Tudo foi preparado e testado sobre a alpha.2
(`feature/core-evolution-001` @ `89f3b4f`). Nada aqui foi aplicado ao produto.

## 1. Arquivos afetados

### Etapa A — memória verificada (patch pronto: `patches/0001-knowledge-verified-retrieval.patch`)

| Arquivo | Mudança |
|---|---|
| `src/ai_coordinator/knowledge.py` | classe `KnowledgeTrust`; 3 tabelas novas (`knowledge_facts`, `knowledge_validity`, `knowledge_corroborations`) e 2 gatilhos; parâmetro `trust` em `find()`; métodos `declare_fact`, `bind_source`, `invalidate_source`, `corroborate`, `find_trusted`, `find_observations`, `quorum_candidates`; construtor com `default_trust`, `source_resolver`, `clock` |
| `src/ai_coordinator/human_workspace.py` (≈ linha 1129) | chamada a `find` passa `trust="investigation"` (painel humano mostra observações rotuladas) |
| `src/ai_coordinator/knowledge_learning.py` (≈ linha 239) | chamada a `find` passa `trust="investigation"` (aprendizado precisa ver candidatos não verificados) |
| `tests/test_phase4a_unified_knowledge_core.py` | 3 construtores com `default_trust="investigation"` (os testes codificam a semântica antiga de investigação) |
| `src/ai_coordinator/storage.py` (linha 366) | **sem mudança no patch**; é onde passar `source_resolver` quando houver resolvedor de fontes do repositório |
| `tests/test_verified_retrieval.py` (novo) | copiar de `research/intelligentia-002/tests/` |

### Etapa B — tokens (protótipo, sem patch de `src/`)

| Arquivo | Mudança prevista |
|---|---|
| `src/ai_coordinator/mcp_server.py` (linha 130, `anthropic/alwaysLoad`) | não marcar o mapa completo de símbolos como sempre carregado; servir mapa seletivo sob demanda |
| novo `src/ai_coordinator/token_router.py` | portar `prototypes/token_router.py` (`merge_ranges`, `selective_map_bytes`, `route()` → DETERMINISTIC / ONE_SHOT / BATCHED) |
| ponto de chamada das ferramentas do bridge | consultar `find_trusted()` antes de pedir contexto; resposta determinística quando `status == "known"` e sha confere |

### Etapa C — agendador (protótipo, sem patch de `src/`)

| Arquivo | Mudança prevista |
|---|---|
| `src/ai_coordinator/governor.py` (só em `feature/resource-governor-core`) | `ResourceGovernor` faz admissão e leases, não ordenação. A fila ordenada entra **antes** de `acquire_lease`, num módulo novo |
| novo `src/ai_coordinator/hybrid_scheduler.py` | portar `prototypes/hybrid_scheduler.py` (`GlobalHybridScheduler`, `Confidence`, `PageHinkley`, `AgentSelector`) |
| API de submissão de job | campo opcional de classe de tamanho (`small`/`big`); sem ele usar o fallback |

## 2. Dependências

Só biblioteca padrão do Python (`sqlite3`, `hashlib`, `re`, `statistics`, `random`). Nenhum pacote novo de PyPI ou
npm. A etapa B depende da A (usa `find_trusted`). A etapa C é independente das duas.

## 3. Ordem de integração

1. Rebasear `0001` na alpha.3 (`git apply --3way`); conferir as linhas de `human_workspace.py` e `knowledge_learning.py`.
2. Entrar com `default_trust="investigation"` no construtor de `storage.py` (comportamento igual ao de hoje, tabelas
   novas já criadas). Rodar a suíte inteira.
3. Vincular fontes das entradas já verificadas (migração abaixo) e só então trocar o padrão para `verified`.
4. Etapa B atrás de uma variável de ambiente, desligada por padrão; medir tokens reais antes de ligar.
5. Etapa C atrás de configuração do governor, com `fifo`/`edf_age` como padrão até a homologação.

## 4. Critérios de aceitação

- Suíte inteira sem regressão nova na alpha.3, em Linux, Windows e macOS.
- `tests/test_verified_retrieval.py` 17/17; mutação com ≥ 14/15 mortos (`experiments/e8_mutation.py`).
- Busca padrão nunca devolve: entrada não verificada, hipótese, entrada sem vínculo, fonte divergente ou irresolúvel,
  entrada expirada ou invalidada, nem os dois lados de uma contradição.
- `find_trusted` devolve `unknown` quando nada é confiável e `conflict` quando há contradição confiável.
- Latência p50 da busca verificada ≤ 1,5× a legacy com 5k entradas (hoje 1,38×).
- Camada de observações com p50 ≤ 2× a legacy (hoje 5,6× em 5k; exige consultas em lote).
- Tokens: medição real com Claude Code em tarefas S/M/L, exatidão igual à do braço A.
- Agendador: 0 violações; jobs no prazo ≥ `hybrid_001` nos regimes `accurate`, `wrong`, `missing`, `drift_mid`,
  `recover`; espera máxima de job grande ≤ `hybrid_001`.

## 5. Riscos

- **Esvaziamento da busca:** com o padrão verificado, entradas antigas sem vínculo somem da busca padrão até serem
  vinculadas. Mitigação: passo 2 e 3 da ordem de integração.
- **Chamadores esquecidos:** qualquer chamador novo de `find()` na alpha.3 passa a receber só fatos. Procurar todos
  com `grep -rn "\.find(" src` antes de trocar o padrão.
- **Custo da camada de observações:** N+1 consultas por linha (87 ms p50 em 5k).
- **Digest sensível a espaço em branco:** `_digest` normaliza espaços; fontes com quebras de linha diferentes
  (Windows CRLF) precisam ser testadas.
- **Ganho do agendador depende da classe de tamanho declarada;** sem ela o ganho cai (controle `G3_nohint`).
- **Estimativas de tokens** podem não se confirmar com o tokenizador real.

## 6. Migrações necessárias

- Tabelas e gatilhos novos são aditivos (`CREATE TABLE IF NOT EXISTS`); nenhuma coluna existente muda.
- Entradas `oracle_verified`/`human_reviewed` existentes precisam de `bind_source` (por supervisor) com o sha256 da
  fonte atual; decisões aceitas podem usar a referência `entry:` (sha do próprio conteúdo).
- Declarar `fact_kind`/`fact_key` nas entradas que representam fatos com chave, para a detecção de contradição.
- Migrar os dois chamadores do produto para `trust="investigation"` (já no patch).

## 7. Testes obrigatórios

- `tests/test_verified_retrieval.py` (17).
- `tests/test_phase4a_unified_knowledge_core.py` (22).
- Suíte inteira (`PYTHONPATH=src:. python -m pytest -q`), numa cópia com `.git` (6 testes de `pilot_preflight`
  dependem disso) e sem rede (eles tentam openrouter.ai).
- `experiments/e8_mutation.py` (mutação), `experiments/e9_overhead.py` (latência).
- Para B e C: `experiments/e6_fastpath.py` e `experiments/e7_scheduler.py` como testes de regressão de desempenho.

## 8. Limitações

- Sem alpha.3 no GitHub; tudo validado em alpha.2.
- Tokens estimados (2,17 B/token + 233 por resultado de ferramenta), sem chamadas de modelo.
- Agendador validado só em simulação; `AgentSelector` sem avaliação nova.
- Só Linux.
- Sem rodada nova combinando memória, tokens e agendador (vale a E4 da 001).

## 9. Rollback

- Imediato: `UnifiedKnowledgeCore(..., default_trust="legacy")` restaura a busca da alpha.2 sem apagar nada.
- Por chamada: `find(..., trust="legacy")`.
- Completo: reverter o commit do patch. As tabelas novas podem ficar (são ignoradas pelo código antigo); não apagar
  `knowledge_validity`, porque os gatilhos impedem delete e o histórico de invalidação é evidência.
- B e C: desligar a variável de ambiente ou a configuração; voltar a `fifo`/`edf_age`.

## Reprodução

```bash
mkdir -p /tmp/p2 && git archive feature/core-evolution-001 | tar -x -C /tmp/p2 && cd /tmp/p2 && rm -rf research
git apply research-dir/patches/0001-knowledge-verified-retrieval.patch
PYTHONPATH=src python -m pytest -q research-dir/tests/test_verified_retrieval.py
PYTHONPATH=src:. python -m pytest -q
python3 research/intelligentia-002/experiments/e6_fastpath.py
python3 research/intelligentia-002/experiments/e7_scheduler.py
```
