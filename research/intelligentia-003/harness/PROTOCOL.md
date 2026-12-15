# Protocolo da bateria de tokens reais (INTELLIGENTIA 003)

**Nenhum token real foi medido nesta campanha.** A sessão na nuvem não tem a assinatura do Claude Code do Maxx (a
CLI daqui usa o acesso da própria plataforma, por `ANTHROPIC_BASE_URL`) e não consegue ver se a VERITAS 002 está
usando a cota. Pela regra combinada, preparei o harness e este protocolo para rodar localmente.

## O que mede
Quatro braços, mesmo modelo, mesmo esforço e mesmo isolamento (`--setting-sources project`, `--strict-mcp-config`,
`--no-session-persistence`, sem Bash/Edit/Write/Web/Task):

| Braço | O que recebe | Ferramentas |
|---|---|---|
| `native` | só as perguntas | Read, Grep, Glob |
| `coord` | prefixo do Coordinator + **mapa completo de símbolos** (65,5 KB na candidata) sempre carregado; ponte MCP opcional (`--bridge-mcp-config`) | Read, Grep, Glob |
| `selective` | fatia do mapa só com os nomes da tarefa + faixas pré-lidas e mescladas | Read (só para o que faltar) |
| `fast` | memória verificada por sha → 0 chamadas; senão ONE_SHOT sem ferramentas (≤2 fatos) com 1 retry incremental, ou o caminho do `selective` | nenhuma / Read |

A memória do `fast` só guarda o que o próprio braço respondeu, com o sha do arquivo naquele momento. Ela nunca lê o
oráculo. Uma resposta errada guardada volta errada, e isso aparece na exatidão.

Por execução: tokens de entrada, `cache_creation`, `cache_read`, saída (de `result.modelUsage`, ou soma por mensagem
quando faltar), requisições (mensagens distintas do assistente), chamadas de ferramenta, tempo de parede, tempo de
API e exatidão contra o AST do snapshot. Todo o contexto que a CLI envia entra no número: prompt de sistema,
esquemas de ferramentas, mapa, prefixos, memória e trechos pré-lidos.

`components` mede o custo fixo real de cada parte por diferença, com chamadas de 1 turno que só respondem "OK":
base sem ferramentas, + ferramentas de leitura, + prefixo, + mapa completo, + mapa seletivo, + bloco de 40 fatos de
memória e, se dada, + ponte MCP.

## Bateria
10 tarefas (semente 3): 4 pequenas (1 fato), 2 médias (3), 2 grandes (6), mais 2 de controle no fim:
`t08_S_repete` (fato já visto, fonte intacta: o `fast` pode responder sem modelo) e `t09_S_fonte_mudou` (o arquivo
do fato muda logo antes: a memória tem de ser descartada). A cada 3 tarefas um arquivo já visto recebe um comentário
no fim (muda o sha, não muda valores). Ordem dos braços sorteada por tarefa.

Teto padrão: 40 execuções (10 × 4); o `fast` pode somar até 10 retries curtos. `t08` no `fast` não chama o modelo.

## Travas de cota
O harness recusa rodar se:
- falta `--execute` (sem ele nada é enviado);
- alguma variável de rota paga está definida (`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`,
  Bedrock, Vertex, Foundry). Elas também são removidas do ambiente filho;
- falta `--confirm-veritas-idle` (você confirma que a VERITAS 002 terminou ou está pausada);
- existe trava da VERITAS (`~/.ai-coordinator/locks/veritas-002.lock`, `veritas.lock`, `--veritas-lock` ou
  `VERITAS_LOCK`);
- há processo concorrente: `veritas`, `benchmark_runner`, `quick_benchmark`, `pytest`, benchmarks locais ou outro
  `claude -p`.

Durante a bateria ele para na hora se a CLI informar `apiKeySource` diferente de `none` (não é a assinatura), se
aparecer texto de limite de uso/429, se vier evento de limite da CLI, se surgir a trava da VERITAS ou se o teto de
execuções for atingido. Ele cria a própria trava (`~/.ai-coordinator/locks/intelligentia-003-tokens.lock`) para a
VERITAS poder ver que a bateria está ativa.

## Como rodar (Windows, PowerShell)
```powershell
# 1. pré-requisitos: VERITAS 002 concluída ou pausada; nenhum benchmark local rodando; claude logado na assinatura
claude --version            # precisa aceitar --tools e --setting-sources
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
# 2. snapshot medido: a candidata pós-CORRECTIO (src/ com os patches aplicados)
cd research\intelligentia-003\harness
python token_harness.py plan --src C:\caminho\candidata\src
python token_harness.py components --src C:\caminho\candidata\src --out bateria003 --execute --confirm-veritas-idle
python token_harness.py run --src C:\caminho\candidata\src --out bateria003 --execute --confirm-veritas-idle
python token_harness.py report --out bateria003
```
Opcional, para o braço `coord` com a ponte real: gere o `bridge-mcp.json` como no QB002
(`docs/core-evolution-001/evidence/efficiency002/qb002/benchmark_runner.py`, `prepare_bridge`) e passe
`--bridge-mcp-config`.

## Leitura do resultado
`report.md` traz, por braço e tamanho: mediana de tokens, variação **pareada por tarefa** contra o nativo com IC95
por bootstrap, sem cache, cache lido, requisições, tempo e exatidão. O relatório só se declara "tokens reais" quando
todas as linhas vieram de `modelUsage`/uso por mensagem e `apiKeySource=none`.

Com 1 repetição e 10 tarefas, diferenças menores que a variação entre execuções vista no QB002 não sustentam
conclusão. Se a cota permitir, rode `--reps 2` em outro dia antes de decidir.

## Autoteste (sem cota)
`python token_harness.py selftest --src <src>` roda o pipeline inteiro com uma CLI falsa e confere que o relatório se
declara "NÃO SÃO TOKENS REAIS". `tests/test_token_harness.py` cobre travas, contagem de uso, nota de qualidade e
invalidação da memória do `fast` (11 testes).
