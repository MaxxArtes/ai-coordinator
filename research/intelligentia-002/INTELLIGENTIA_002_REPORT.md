# INTELLIGENTIA 002 — Relatório

Branch: `research/cloud/intelligentia-002` (a partir de `1d5658a`, INTELLIGENTIA 001).
Base do produto: **alpha.2** (`feature/core-evolution-001` @ `89f3b4f`, 0.7.0a2). A alpha.3 não está no GitHub
(`git ls-remote` sem ref correspondente), então a alpha.2 foi mantida como referência experimental.

Nada foi alterado em `main`, em `src/` da branch, no runtime operacional, nas branches auditadas ou no percentual
oficial (73%). Nenhuma API paga foi consumida. Os patches são arquivos `.patch` aplicáveis, não commits no produto.

## Resumo

| Área | Comprovado | Parcial | Negativo |
|---|---|---|---|
| Memória coletiva verificada | busca padrão só serve fato verificado, vinculado à fonte atual e válido; "desconhecido" explícito; 17 testes, 14/15 mutantes mortos; 0 regressões na suíte (1.333 testes) | camada de observações custa 4–6x a busca (N+1 consultas) | — |
| Eficiência de tokens | caminho rápido −93% em tarefas pequenas (estimativa), 0,73 requisição/tarefa, exatidão 1,0 | números são estimativas calibradas, sem tokenizador nem modelo | mapa completo de símbolos sempre carregado **piora** tarefas pequenas (+17,8%); corrige a 001 |
| Agendador híbrido | resgate por viabilidade ganha de `hybrid_001` em 11 de 14 regimes (mediana), perde em 2 e empata em 1; 0 violações | parte do ganho vem da classe de tamanho declarada (controle `G3_nohint`) | Page-Hinkley e back-off sem efeito mensurável; resgate "sempre" (G2v1) piora até −32 |
| Validação integrada | regressão, mutação, ablação, controle negativo (`nosha`: 1–3,5% de respostas erradas) | sem rodada nova combinando os três (vale a E4 da 001) | — |

## 1. Memória coletiva verificada

Patch: `patches/0001-knowledge-verified-retrieval.patch` (aplica em alpha.2; 4 arquivos).

O que muda em `UnifiedKnowledgeCore`:

- **Modo padrão VERIFIED.** `find()` devolve só entradas `oracle_verified` ou `human_reviewed`, ativas, vinculadas a
  um sha256 de fonte que ainda confere com a fonte atual, dentro da janela de validade e sem contradição entre
  entradas confiáveis. Tudo o mais é retido, e o motivo é contado (`withheld`).
- **Resultado explícito.** `find_trusted()` devolve `status` = `known`, `unknown` (nada confiável) ou `conflict`
  (dois valores confiáveis para a mesma chave tipada; ambos retidos).
- **Vínculo à fonte e validade temporal.** Tabela `knowledge_validity` (sha256 de 64 hex, `valid_from`,
  `valid_until`). Fonte divergente ou irresolúvel falha fechado. Invalidação é final: gatilhos SQLite impedem
  apagar o vínculo e alterá-lo depois de invalidado.
- **Chaves tipadas.** `knowledge_facts(fact_kind, fact_key, value_digest)`; `fact_kind` validado; a chave é imutável.
- **Quórum por identidades distintas.** `knowledge_corroborations` com PK (entrada, principal); o autor não conta
  duas vezes; `quorum_candidates()` só indica candidatos, nunca promove; contradição bloqueia.
- **Isolamento e controle de acesso.** Reaproveita `_can_read_sql`; só supervisor vincula e invalida fontes; só autor
  ou supervisor declara a chave.
- **Camada de investigação.** `find_observations()` e `find(trust="investigation")` dão acesso explícito ao que não
  é comprovado, sempre rotulado (`epistemic_status`, `trusted=false`, aviso fixo). Nada é descartado.
- **Rollback.** `default_trust="legacy"` reproduz exatamente a alpha.2.

Evidência:

- `tests/test_verified_retrieval.py`: 17 testes passam no núcleo com patch.
- Mutação (`data/e8_mutation.json`): 14 de 15 mutantes mortos. O sobrevivente M09 (autor contando como corroborador)
  é equivalente: a união de conjuntos já remove o autor duplicado.
- Regressão completa (`data/regression_full_suite_*.txt`): alpha.2 com 8 falhas, patch com 2; as 2 são as mesmas nas
  duas (poluição de host em `test_phase4d1_runtime` e bundle de frontend ausente em `test_phase4d2`). As outras 6 da
  alpha.2 são ambientais (cópia sem `.git`) e passam numa cópia com git. **Regressões novas: 0.**
- Sonda e2b da 001 reexecutada no núcleo com patch (`data/e2b_rerun_on_patched_core.json`): a busca padrão deixou de
  devolver observação não verificada de outro agente, hipótese e as duas versões de uma contradição.
  `recuperacao_apos_reabrir = 0` é esperado (as entradas da sonda não são verificadas); a persistência é provada pelo
  teste de reabertura via `find_trusted`.
- Custo (`data/e9_overhead.json`, p50): 1k entradas legacy 9,8 ms, verified 9,6 ms, observações 19 ms; 5k entradas
  legacy 15,5 ms, verified 21,4 ms (+38%), observações 87 ms.

## 2. Eficiência de tokens

Protótipos: `prototypes/token_router.py`, experimento `experiments/e6_fastpath.py` (harness E1 da 001; 2,17 B/token
+ 233 por resultado de ferramenta; prefixos da telemetria EFFICIENCY-002).

Mediana de 10 sementes, variação contra o braço A (Claude Code sem otimização):

| Braço | S | M | L | req/tarefa (S) |
|---|---|---|---|---|
| B | −1,5% | −36,4% | −54,8% | 5,00 |
| E_min (prefixo mínimo) | −83,0% | −91,0% | −95,4% | 2,00 |
| E_min_fullmap (mapa completo sempre carregado) | **+17,8%** | −39,7% | −71,1% | 2,00 |
| F_sel (mapa seletivo antecipado) | −81,9% | −90,1% | −94,5% | 2,00 |
| **G_fast** (rota rápida + memória verificada + prefetch) | **−93,3%** | **−94,3%** | **−95,6%** | **0,73** |
| G_fast_nomem | −91,0% | −90,1% | −94,5% | 1,00 |
| G_fast_noprefetch | −86,6% | −91,2% | −95,1% | 1,47 |
| G_fast_nosha (controle negativo) | −93,4% | −94,5% | −95,6% | 0,72 |

- Exatidão 1,0 em todos os braços com checagem de sha. O controle sem sha erra 3,5% / 2,75% / 1,16%: a economia
  sem verificação compra respostas erradas.
- Rotas de G_fast em S: 293 ONE_SHOT, 107 DETERMINISTIC (≈27% sem inferência).
- **Correção à 001:** o mapa completo de símbolos tem 63.893 bytes (≈29.677 tokens por requisição). Os braços C/E da
  001 não contavam esse mapa "sempre carregado". Com ele, a desvantagem do Coordenador em tarefa pequena volta. A saída
  é entregar o mapa seletivo (faixas mescladas) e só quando a rota pede.
- Ponto de integração: `src/ai_coordinator/mcp_server.py` linha 130 (`anthropic/alwaysLoad` sob variável de ambiente).

## 3. Agendador híbrido global

Protótipo: `prototypes/hybrid_scheduler.py`; experimento `experiments/e7_scheduler.py` (40 sementes, 7 regimes,
reaproveita jobs e IC por bootstrap da E3 da 001).

Mecanismos: fallback determinístico (deadline + idade), confiança calibrada (concordância de ranking + MAPE),
Page-Hinkley bilateral, back-off exponencial em período de prova, resgate viável (só jobs que ainda cabem no prazo),
envelhecimento contra inanição, `AgentSelector` (ε-greedy + Page-Hinkley + round-robin de fallback).

Δ mediano de jobs no prazo, G3 contra `hybrid_001` [IC 95%]:

| Regime | interleaved | short_urgent |
|---|---|---|
| accurate | +2 [2, 3] | +5 |
| partial | −3 [−3,5, 0] | +2 [0, 3] |
| wrong | +24 [20, 28,5] | +30 |
| missing | +26 | +26 |
| stale | −3 [−6, −0,5] | −1 [−4,5, 0,5] |
| drift_mid | +15 | +28 |
| recover | +25,5 | +24,5 |

- Jobs grandes no prazo sobem (interleaved/wrong 0,072 → 0,161; accurate 0,200 → 0,254). Espera máxima de job grande
  abaixo da `hybrid_001` (328,5 → 286,5), um pouco acima da FIFO (284,5). 0 violações em todos os braços.
- Perdas pequenas em `partial` e `stale` do interleaved: a confiança demora a desligar previsões meio certas.
- Controle `G3_nohint` (sem classe de tamanho declarada): ganhos caem (wrong +16,5, missing +17,5, drift +11,
  recover +17,5; short_urgent +2 a +10,5), mas seguem positivos na maioria. Parte do ganho depende de o tamanho ser
  declarado na submissão.
- Ablações negativas: sem Page-Hinkley e sem back-off o resultado não muda de forma mensurável; `G3_nofair` volta a
  ser igual à `hybrid_001`. Resgate absoluto (G2v1) colapsa em EDF e perde até −32.
- `AgentSelector` não foi reavaliado; vale a E3-B da 001.
- Objetivos, permissões e invariantes de segurança não são tocados: o agendador só reordena a fila.

## 4. Validação integrada

- Regressão: suíte inteira (1.333 testes) com e sem patch; suíte 4A 22/22; testes da 001: 7 passam.
- Mutação: 15 mutantes do núcleo verificado, 14 mortos (M09 equivalente).
- Ablação: tokens (`nomem`, `noprefetch`, `fullmap`) e agendador (`nofair`, `noph`, `nobackoff`, `nohint`).
- Controles negativos: `G_fast_nosha` (erra), `G2v1` (piora), mapa completo (piora em S).
- Conflitos entre estratégias: o caminho rápido depende da memória verificada (sem ela, 1,00 req/tarefa em vez de
  0,73); a camada de observações não interfere no modo padrão; o agendador não lê a memória.
- Combinação dos três mecanismos: não foi rodada de novo; vale a E4 da 001. G_fast já combina memória verificada com
  roteamento de tokens.
- Os testes de `pilot_preflight` tentaram 2 conexões a openrouter.ai, recusadas (403) pelo proxy. Nada pago foi usado.

## Limitações

- Tudo em alpha.2; a alpha.3 não está no GitHub.
- Tokens são estimativas (sem tokenizador e sem chamadas de modelo).
- Agendador é simulação; nada foi medido no runtime.
- Tokens e agendador são módulos independentes, ainda não patches de `src/`.
- Só Linux; Windows e macOS não foram testados.

## Precisa de homologação

- Aplicar `0001` na alpha.3 (ou na candidata pós-CORRECTIO) e rodar a suíte inteira lá.
- Windows e macOS: gatilhos SQLite, caminhos e locale do digest.
- Medição real de tokens com Claude Code (sem API paga: telemetria local).
- Agendador no `governor.py` (`feature/resource-governor-core`) com jobs reais.

## Decisões que são do Maxx

1. Adotar o modo verificado como padrão do produto e migrar os chamadores (ou manter `investigation` por padrão).
2. Exigir classe de tamanho declarada na submissão de jobs (ela sustenta parte do ganho do agendador).
3. Autorizar uma medição real de tokens com Claude Code.

Instruções de implementação: `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`.
