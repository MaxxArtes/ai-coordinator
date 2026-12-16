# DISTRIBUTIO 003 — destino externo real, ACK perdido, reconciliação com o Ledger do produto

Tarefa: DUET-011 · padrão PROBATIO · branch `research/cloud/distributio-003` (a partir de `research/cloud/distributio-002` 38b616b) · início 2026-12-16T18:08Z UTC.

## Resposta curta

A fila da 002 passou a falar com um destino **em outro processo e outro arquivo, por HTTP real**, com perda de requisição, perda de resposta (ACK perdido), duplicação, atraso e **kill -9 do próprio destino**. Em 5 sementes × 400 tarefas, com 26 kill -9 do destino, 102 kill -9 de trabalhadores e 318 mortes em pontos críticos, **0 violações** no oráculo cruzado (fila + destino + consumidor de ACKs). O controle sem cerca no destino teve 10 violações (efeito aceito com token velho depois de um novo).

Dois defeitos reais encontrados e corrigidos:

1. **A reconciliação da 002 quebra quando o destino falha.** Ela consulta o destino dentro de `BEGIN IMMEDIATE` e, se o destino der erro, a conexão fica presa no meio da transação; a operação seguinte da fila falha. Com destino remoto isso aconteceu em 64 rodadas de reconciliação no ensaio. Corrigido em `Queue3.reconcile` (destino consultado fora da transação; erro deixa o registro como está e tenta de novo).
2. **O ResourceLedger real do produto grava COMPENSATED para recurso EXTERNAL sem agir no destino**, e `reconcile_resources` marca UNCERTAIN sem perguntar ao destino. Com o ledger real (código da main, sem alteração), em 3 sementes × 300 tarefas: **165 registros "compensados" cujo efeito continuava ativo no destino** e 133 UNCERTAIN que o destino sabia resolver. Com um adaptador que pergunta ao destino pela chave idempotente: 0 e 0; 169 de 221 incertos resolvidos automaticamente, 52 ficaram incertos (efeito ausente ou destino mudo), 1 compensação ficou pendente por destino indisponível, sem mentir. Isso é uma lacuna de contrato da API (o chamador deveria agir no destino antes), não um erro de lógica do ledger. O patch propõe o adaptador atrás de bandeira desligada.

Nada disso é validação em alpha.3 ou Windows: **a alpha.3 não está no remoto** (main = 66b1190, v0.6.1-alpha.53). Compatibilidade com alpha.3 não comprovada.

## Tipo de evidência

| Item | Tipo |
|---|---|
| P1 destino HTTP + kill -9 destino/trabalhadores + crash em 4 pontos + partição + cancelamento + drenagem até esvaziar | **Medição física** (Linux, processos reais, sockets reais, SQLite em disco). Sem agentes reais. |
| P1 controle (destino sem cerca e sem lápide) | Medição física, controle negativo |
| P3 ResourceLedger real do produto + destino HTTP com falhas | **Validação integrada parcial**: código real do ledger, banco temporário, DDL copiado do `storage.py`; sem Store completo, sem runtime, sem MCP |
| Corpus adversarial de envelopes (17 casos) | Teste unitário (simulação) |
| Controle negativo da reconciliação da 002 | Teste unitário que reproduz o defeito |
| Lápide de compensação no destino (efeito tardio após cancelamento) | Teste unitário com destino HTTP real. **A corrida não ocorreu nos ensaios físicos** (0 nos dois modos); o mecanismo está provado só em teste dirigido |
| Patch `external_reconcile` | Regressão da suíte da main + 7 testes novos |
| Auditoria independente, agentes reais, homologação | **Não feito** |

## O que foi construído (`research/distributio-003/`)

- `proto/sinkd.py`: destino em processo próprio, servidor HTTP do stdlib, SQLite próprio (`synchronous=FULL`). Efeito único por chave idempotente, consulta `/has`, compensação idempotente, **cerca por token** (rejeita token menor que o maior já aceito para a tarefa, HTTP 409) e **lápide**: compensar antes do efeito grava o efeito já compensado e sobe o token mínimo. Limite de 4 KB por requisição.
- `proto/faultproxy.py`: proxy HTTP determinístico por semente entre fila e destino: perde requisição, perde resposta depois de o destino aplicar (ACK perdido), duplica requisição, atrasa.
- `proto/dq3.py`: importa o `dq.py` da 002 sem alterá-lo e acrescenta:
  - `RemoteSink`: falha vira exceção `SinkUnavailable`; 409 vira `StaleToken`. Nunca supõe sucesso.
  - `Queue3.reconcile`: corrige o defeito 1; `compensated` só depois de o destino confirmar.
  - `Queue3.execute_one`: aborta se a intenção não puder ser gravada (tarefa cancelada ou lease perdido); reenvia o efeito com a mesma chave quando o ACK se perde; abandona com token velho.
  - `verify3` + `Queue3.ingest`: recusa NaN/inf/bool em campos numéricos, TTL acima de 7 dias, incerteza fora de [0,1], identificadores fora de ASCII minúsculo ou não canônicos (NFKC), envelope acima de 16 KB, JSON com constantes não finitas.
  - `drain_until_empty`: drenagem da outbox até esvaziar (corrige os 2 ACKs pendentes da 002); devolve -1 se não convergir.
  - `AckInbox`: consumidor durável em arquivo próprio; aplica cada `seq` uma vez.
- `scripts/p1_remote_crash.py`, `scripts/p3_product_ledger.py`.
- `tests/test_distributio003.py`: 15 testes.
- `patches/0001-external-reconcile-flag-off.patch`.

## P1 — medição física com destino remoto

Configuração por semente: 400 tarefas assinadas (15% duplicadas na entrada), 5 trabalhadores em processos separados, lease 0,6 s, 20 s de ensaio. Trabalhadores morrem com `os._exit` antes da intenção (2%), entre intenção e efeito (3%), entre efeito e conclusão (4%) e depois da conclusão (2%); o pai dá kill -9 em trabalhadores (25% a cada 0,2 s) e **kill -9 no destino a cada 2–4 s**, reiniciando-o depois de 0,1–0,6 s. Um trabalhador "particionado" some 2,5× o lease e volta. 16 cancelamentos por semente. Depois: fila fechada e reaberta, finalização ainda pelo proxy com falhas, drenagem da outbox com 30% de perda na ida e 10% de ACK perdido na volta.

| Soma de 5 sementes (2.000 tarefas) | fixed (cerca + lápide) | control (sem cerca, sem lápide) |
|---|---|---|
| kill -9 do destino | 26 | 26 |
| kill -9 de trabalhadores / mortes em pontos críticos | 102 / 318 | 107 / 327 |
| Requisições ao destino / perdidas / ACK perdido / duplicadas / destino fora | 2881 / 127 / 215 / 132 / 92 | 2935 / 128 / 218 / 133 / 102 |
| Erros do destino durante a reconciliação (cada um travaria a 002) | 64 | 59 |
| Efeitos que seriam duplicados sem chave idempotente | 351 | 387 |
| Efeito com token velho rejeitado pela cerca | 12 | 0 |
| **Efeito aceito com token velho depois de um novo** | **0** | **10** |
| Entregas duplicadas ao consumidor de ACKs (absorvidas) | 228 | 235 |
| Rodadas para esvaziar a outbox | 6–9 | 6–10 |
| **Violações no oráculo** | **0** | **10** |

Oráculo (cruza os três arquivos): tarefa concluída sem efeito, efeito aplicado duas vezes, token velho aceito depois de novo, cancelada com efeito não compensado, ledger "compensado" com destino não compensado, concluída com efeito compensado, dois resultados, intenção ou compensação pendente no fim, outbox não entregue, mensagem da outbox ausente no consumidor, integridade dos dois bancos. Estados finais: 384 concluídas e 16 canceladas em todas as sementes.

Nos 10 casos do controle, o efeito duplicado veio do trabalhador particionado; como o efeito do destino é idempotente, não houve dano neste ensaio. Num destino não idempotente seria efeito duplo. Por isso a cerca no destino entra como requisito.

Ruído: 2 `BrokenPipeError` no log do proxy, quando um trabalhador morto fechou o socket antes da resposta. Esperado.

## P3 — validação integrada parcial com o ResourceLedger real

`src/ai_coordinator/resource_ledger.py` da main, sem alteração. 300 recursos EXTERNAL/CALL por semente, 3 sementes, proxy com 8% de requisição perdida, 10% de ACK perdido, 5% duplicada. 10% dos executores morrem depois do efeito e antes de `confirm_applied`. Depois, `reconcile_resources` e cancelamento de 20%.

| Soma de 3 sementes (900 recursos) | uso direto do produto | adaptador |
|---|---|---|
| UNCERTAIN depois de `reconcile_resources` | 221 | 221 |
| Resolvidos perguntando ao destino | 0 | 169 |
| Continuam UNCERTAIN no fim | 170 | 37 |
| UNCERTAIN cujo efeito existe no destino | 133 | 0 |
| **COMPENSATED com efeito ativo no destino** | **165** | **0** |
| Compensação deixada pendente (destino indisponível) | 0 | 1 |

## Corpus adversarial (17 envelopes)

A 002 aceitou 9: `task_id` com caracteres de largura total, `task_id` em NFD, incerteza NaN, incerteza negativa, prazo infinito, prazo NaN, TTL de 10¹² s, revisão booleana, payload de 100 KB. A 003 aceita 0. Continuam recusados nas duas: replay em outro projeto (assinatura), outro destinatário, chave de aprovador usada como chave de emissor, emitido 61 s no futuro, expirado, assinatura adulterada, bytes inválidos. Um envelope válido e um emitido 59 s no futuro continuam aceitos.

Incerteza NaN aceita é o pior caso: `NaN > 0.20` é falso, então o envelope passa pelo limite de incerteza.

## Critérios de aceitação e taxa de aprovação

| Critério | Resultado |
|---|---|
| Zero violações no oráculo com destino remoto, ACK perdido e kill -9 do destino | 5/5 sementes |
| Controle negativo detecta violação sem a cerca | 5/5 sementes (2 por semente) |
| Outbox esvazia com perda < 100% | 10/10 execuções; teste com 90% de perda |
| Corpus adversarial: 0 aceitos | 17/17 recusados |
| Reconciliação não trava com destino indisponível | teste dirigido + 64 ocorrências físicas sem travar |
| Ledger real não grava COMPENSATED sem confirmação do destino (adaptador) | 3/3 sementes, 0 casos |
| Regressão da 002 | 15/15 |
| Testes da 003 | 15/15 |
| Patch: testes novos | 7/7 |
| Suíte da main com patch | 1164 aprovados, 2 falhas preexistentes (as mesmas sem patch; ver ADAPTATIO 002), 55 ignorados; 3 arquivos de teste do OpenRouter excluídos porque acessam a rede |

## Patch e rollback

`patches/0001-external-reconcile-flag-off.patch` adiciona `src/ai_coordinator/external_reconcile.py` e `tests/test_external_reconcile.py`. Não altera nenhum arquivo existente. Bandeira `AI_COORDINATOR_EXTERNAL_RECONCILE`, desligada por padrão; só `"1"` liga. O módulo nem é importado pelo runtime: precisa ser chamado por quem integrar.

- Aplicar: `git apply patches/0001-external-reconcile-flag-off.patch` (verificado com `--check` na main 66b1190).
- Rollback: `git apply -R patches/0001-external-reconcile-flag-off.patch` (verificado com `-R --check`), ou apagar os dois arquivos novos.

## Limitações

- Tudo em Linux, localhost. Sem Windows, sem alpha.3, sem agentes reais, sem rede entre máquinas.
- O destino é uma tabela SQLite atrás de HTTP; não é um serviço externo real.
- A corrida "efeito tardio depois de cancelamento" não apareceu nos ensaios físicos; a lápide está validada só em teste dirigido.
- O P3 usa o ledger real com DDL copiado, não o `Store` completo nem o runtime.
- A fila continua com um único arquivo SQLite para fila e ledger; não há replicação.
- Os testes de unidade rodaram ao mesmo tempo que o P1; o P1 não mede tempo, então isso não afeta o resultado, mas o tempo de parede do P1 não deve ser usado como medida de desempenho.

## Nível de prontidão

- Cerca por token e lápide no destino: **requisito de contrato para destinos externos**, validado fisicamente (cerca) e em teste dirigido (lápide).
- Reconciliação segura contra destino indisponível: **pronta para integração experimental** no protótipo; a 002 não deve ser integrada sem essa correção.
- `external_reconcile`: **integração experimental atrás de bandeira desligada**. Ligar exige validação com o Store completo, no Windows e na alpha.3 quando existir.
- Endurecimento de entrada (`verify3`): **pronto para integração experimental**.
- Nada homologado.

## Errata (PROBATIO 002, 2026-12-16)

O teste do patch `0001-external-reconcile-flag-off` não pegava o mutante que grava COMPENSATED sem confirmação do
destino (o único teste do caso usava destino fora do ar). Use `research/probatio-002/patches/D-reconcile-v2.patch`
(branch `research/cloud/probatio-002`), que acrescenta o teste "destino silencioso"; com ele o mutante morre.
