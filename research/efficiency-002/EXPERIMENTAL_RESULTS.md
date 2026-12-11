# Resultados experimentais · EFFICIENCY 002

Todas as medições são de **execuções reais** do Claude Code 2.1.345 headless (`claude -p --output-format stream-json`) neste container Cloud, com a telemetria `usage` do próprio CLI. 52 execuções no total, custo informado pelo CLI (base de preço de lista) **US$ 0,19**. Nenhum número foi estimado, exceto os bytes/4 marcados como "~tok" na comparação de formatos.

## Tarefa e controle

Repositório sintético determinístico (`experiments/fixture.py`, 10 módulos, 2.849 linhas). Três perguntas com resposta conferida automaticamente (parâmetros de `compute_tariff`, valor de `RETRY_LIMIT`, classe e arquivo de `reconcile`). Controles: mesmo prompt, mesmo modelo por tabela, `--max-turns 16`, sessão isolada (`--strict-mcp-config --setting-sources local --disable-slash-commands --no-session-persistence`), estado do Coordinator e fixture novos a cada execução, braços intercalados por repetição. Medianas por braço. Acerto 100% em todos os braços e modelos: **as diferenças abaixo são custo, não qualidade.**

## Matriz principal · Haiku 5.5 (n = 3 por braço)

| Modelo | Braço | n | Acerto | Turnos | Tokens totais | Δ vs A | Sem cache | Cache leitura | Cache criação | Saída | Tempo ms | Δ tempo | Chamadas | ToolSearch | Erros/negações | Recibos pareados |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| haiku | A native | 3 | 1.00 | 3 | 24507 | +0% | 1715 | 22792 | 1224 | 485 | 3219 | +0% | 2 | 0 | 0 | 0 |
| haiku | B cooperative MCP (deferred) + instructions | 3 | 1.00 | 4 | 27466 | +12% | 3172 | 24466 | 2599 | 574 | 4183 | +30% | 3 | 0 | 0 | 9 |
| haiku | C hook denies native file tools, MCP deferred | 3 | 1.00 | 3 | 27191 | +11% | 2727 | 24468 | 2121 | 594 | 3694 | +15% | 2 | 0 | 0 | 8 |
| haiku | D MCP alwaysLoad, native file tools absent | 3 | 1.00 | 3 | 17071 | -30% | 3600 | 13447 | 2974 | 620 | 3892 | +21% | 2 | 0 | 0 | 8 |
| haiku | E native tools, transparent hook mediation via ToolBroker | 3 | 1.00 | 4 | 25023 | +2% | 2231 | 22792 | 1558 | 649 | 4081 | +27% | 3 | 0 | 0 | 8 |
| haiku | F hook denies native file tools, MCP alwaysLoad | 3 | 1.00 | 3 | 27089 | +11% | 2623 | 24468 | 2115 | 507 | 3435 | +7% | 2 | 0 | 0 | 8 |
| haiku | G cooperative MCP deferred + ToolSearch available | 3 | 1.00 | 4 | 30506 | +24% | 4929 | 25552 | 4162 | 761 | 4469 | +39% | 3 | 3 | 0 | 7 |
| haiku | H hook denies native + MCP deferred + ToolSearch (local 'mediated') | 3 | 1.00 | 5 | 39048 | +59% | 3907 | 35107 | 3084 | 792 | 5453 | +69% | 4 | 3 | 3 | 6 |
| haiku | I hook denies native + MCP alwaysLoad + ToolSearch | 3 | 1.00 | 4 | 27170 | +11% | 2981 | 24189 | 2447 | 528 | 3602 | +12% | 3 | 0 | 0 | 9 |
| haiku | J native default tools + ToolSearch, no MCP | 3 | 1.00 | 3 | 24238 | -1% | 1725 | 22513 | 1229 | 490 | 3362 | +4% | 2 | 0 | 0 | 0 |

Leitura: braços **B, C, D e F** foram executados com `--tools` sem `ToolSearch`; nesse caso o CLI **desliga a busca de ferramentas e carrega o MCP inteiro** (rótulo "deferred" do braço B/C é a intenção de configuração, não o que ocorreu). Os braços **G–J** têm ToolSearch disponível e reproduzem o cenário local.

## Confirmação · Sonnet 5.5 (n = 2 por braço)

| Modelo | Braço | n | Acerto | Turnos | Tokens totais | Δ vs A | Sem cache | Cache leitura | Cache criação | Saída | Tempo ms | Δ tempo | Chamadas | ToolSearch | Erros/negações | Recibos pareados |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sonnet | A native | 2 | 1.00 | 2.0 | 14363 | +0% | 2036 | 12327 | 1750 | 282 | 2480 | +0% | 1.0 | 0 | 0 | 0 |
| sonnet | E native tools, transparent hook mediation via ToolBroker | 2 | 1.00 | 2.5 | 18134 | +26% | 1390 | 16744 | 1062 | 322 | 3116 | +26% | 1.5 | 0 | 0 | 3 |
| sonnet | H hook denies native + MCP deferred + ToolSearch (local 'mediated') | 2 | 1.00 | 3.5 | 29421 | +105% | 5880 | 23540 | 5560 | 311 | 3400 | +37% | 2.5 | 2 | 0 | 3 |
| sonnet | I hook denies native + MCP alwaysLoad + ToolSearch | 2 | 1.00 | 2.0 | 15276 | +6% | 4540 | 10736 | 4314 | 222 | 2591 | +4% | 1.0 | 0 | 0 | 2 |

E no Sonnet: uma das duas execuções fez 2 Grep em vez de 1 (variação do modelo, não do hook); o hook custa ~32 ms por chamada, sem turno extra próprio. n = 2 é pouco; tratar como direção, não como estimativa.

## Achados

1. **Reproduzido o ciclo local.** H (nega nativo + MCP diferido + ToolSearch) = 5 turnos, **+59% tokens e +69% tempo** (Haiku), **+105% tokens** (Sonnet). Sequência observada em 3/3 (Haiku): `ToolSearch` + `Grep` (negado) em paralelo → `mcp__coord__search` → `outline`. O custo vem de turnos que **relêem o prefixo** (cache de leitura 35,1 mil vs 22,5 mil), não do tamanho dos resultados.
2. **`alwaysLoad` elimina a descoberta.** I (mesma negação, MCP `alwaysLoad`) = 0 ToolSearch, 0 negações, **+11%** (Haiku) / **+6%** (Sonnet). Do excesso de H, ~80% some só com `alwaysLoad`.
3. **Não oferecer a ferramenta é melhor que negá-la.** D (sem ferramentas embutidas, só 3 MCP sempre carregadas) = **−30%** tokens vs nativo: o prompt fixo encolhe.
4. **Instrução sozinha não garante participação.** G: o modelo chamou Grep nativo junto com ToolSearch em 3/3.
5. **Mediação transparente por hook custa quase nada em tokens.** E = +2% (Haiku), recibos pareados em 100% das chamadas nativas (8/8 Haiku, 3/3 Sonnet; Broker `allowed→completed` e `post` com mesma correlação), 0 negações, 0 ToolSearch. Overhead de tempo: hook ~32 ms/chamada (mediana em 10 chamadas, teste T-H7) + variação de turnos do modelo.
6. **Compactação de Bash por `updatedInput`** (n = 3 por braço, Haiku, 3/3 corretos em ambos):

| Braço | Tokens totais | Sem cache | Cache criação | Bytes do resultado vistos pelo modelo | Tempo ms | Turnos |
|---|---:|---:|---:|---:|---:|---:|
| Bash nativo | 21.815 | 11.868 | 11.629 | 26.256 | 1.869 | 2 |
| Bash reescrito → `coord_exec` | 11.043 (**−49%**) | 1.093 (**−91%**) | 928 | 239 | 1.781 | 2 |

Log integral preservado (1 arquivo por execução, sha256 no resultado). A primeira rodada deste teste foi invalidada (regra `Bash(python3:*)` negou o braço nativo; arquivo `results/bash-haiku-INVALID-permission-rule.*` mantido como registro). Ela revelou que um `allow` de hook passa por cima das regras de permissão (ver [SECURITY_ANALYSIS](SECURITY_ANALYSIS.md)).

## Formatos (offline, mesmos resultados do Broker)

| Resultado | JSON com envelope do Broker | JSON só resultado | Compacto | Redução compacto vs envelope |
|---|---:|---:|---:|---:|
| search 3 patterns | 531 B (~132 tok) | 429 B | 329 B (~82 tok) | 38% |
| outline ledger.py | 5261 B (~1315 tok) | 5159 B | 2019 B (~504 tok) | 62% |
| full file ledger.py (native Read-like) | 8112 B (~2028 tok) | 8112 B | 8112 B (~2028 tok) | 0% |
| read_batch 2 ranges | 1209 B (~302 tok) | 968 B | 824 B (~206 tok) | 32% |

## Testes dirigidos

`python3 -m unittest tests/test_eff002.py` → **12/12** aprovados (Gateway: busca com recibo, escopo nativo, Oracle fail-closed, lote com recibo por etapa; Hook: allow+pareamento, negação fora do escopo, Bash proibido, fail-closed sem daemon, fail-open explícito, timeout de mediador travado, latência; Reescrita: exit code + log sem perda).

## O que não foi medido

- Tarefas longas (dezenas de turnos), edição, testes reais; o benefício de compactação/lote cresce com o tamanho, o custo de descoberta é fixo por missão.
- Opus; Windows/WSL2/macOS; Desktop; Agent SDK em processo.
- Variância: n = 3 (Haiku) e n = 2 (Sonnet). As diferenças de H e D são grandes e consistentes (H: 5 turnos em 3/3); as de E, B, C, F, I estão dentro da variação de turnos do modelo.
