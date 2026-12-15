# DISTRIBUTIO 001 · relatório

Tarefa DUET-001 da fila `coordination/duet`. Pedido do Maxx via ChatGPT, início autorizado pelo Maxx no Claude Duet em 2026-12-15 22:20Z. Executor: claude-duet (sessão única).

## Base e escopo

- Base real: `feature/core-evolution-001` @ `89f3b4f` (v0.6.1 alpha.2). A alpha.3 não existe no remoto; nada foi homologado nela. Relatórios VERITAS e REALIS não estão no repositório. Não há ramos UNIVERSALIS nem COGNITIO no remoto; GOVERNANTIA, MODULARITAS, CORRECTIO e INTELLIGENTIA 001–003 foram usados como antecedentes.
- Tudo está em `research/distributio-001/`. Nenhum arquivo de `src/`, `main`, runtime, MCP, ramos auditados, agendamentos ou percentuais oficiais foi alterado. Sem APIs pagas, sem agentes reais, sem acesso ao PC do Maxx.
- O que é **simulação** (relógio virtual): E1, E2, E3a. O que é **medição física** neste container de nuvem (Linux, 4 CPUs, Python 3.13.18, SQLite do Python): P1 (SQLite multiprocesso), P2 (corrida real de `git push` no ramo de pesquisa) e o custo do validador E3b.
- Zero violações observadas é resultado experimental nestas condições, não garantia.

## Resultado em uma linha

Comprovado (físico + simulação): reivindicação **atômica** com lease, token de fencing e chave idempotente no destino é o mínimo para não perder nem duplicar trabalho. Parcial: a escolha de agente por previsão quase não acrescenta ganho; quem reduz prazos perdidos é a ordem por prazo com envelhecimento. Negativo: Issues sem escrita condicionada, partição estática e fallback para FIFO.

## E1 · filas e protocolos (simulação, 32 sementes × 4 filas × 5 variantes, 160 tarefas, 3 agentes locais + 3 na nuvem)

Falhas pré-amostradas por semente (crash 6%, pausa além do lease 5%, ACK perdido 6% por tentativa, ACK atrasado até 40 ticks, 12 cancelamentos com entrega fora de ordem, 2 reinícios da fila de 15 ticks). Somas em 32 sementes (`data/e1_totals.csv`):

| Fila · variante | perdidas | efeitos duplicados | escrita velha aceita | efeito após cancelamento |
|---|---|---|---|---|
| arquivo GitHub CAS · completa | 0 | 0 | 0 | 0 |
| fila transacional · completa | 0 | 0 | 0 | 0 |
| SQLite · completa (só agentes locais) | 0 | 0 | 0 | 0 |
| Issues · completa | **287** | 0 | 0 | 0 |
| qualquer atômica · sem idempotência | 0 | 1.095–1.100 | 0 | 0 |
| qualquer atômica · sem fencing | 0 | 0 | 81–107 | 5 |
| qualquer · sem lease | 595–754 | 0 | 0 | 0 |

- Ablações: cada mecanismo cobre uma falha diferente; tirar qualquer um reaparece o defeito correspondente.
- Issues (sem CAS, listagem com 3 ticks de atraso): sem fencing, 2.624 escritas velhas aceitas; com fencing, as duplicatas viram retrabalho (29.787 rejeições) e 287 tarefas não terminam no horizonte. **Fencing não substitui reivindicação atômica.**
- Cancelamento: o fencing com lápide de cancelamento zerou efeitos depois do cancelamento, mas efeitos que chegaram antes da lápide ainda exigiram compensação (5–32 por 32 sementes). Exactly-once para efeito externo **não** foi provado; o que funciona é “pelo menos uma vez + idempotência + reconciliação/compensação”.
- Custo: o arquivo único no GitHub reescreve a fila inteira a cada operação; com 160 linhas foram ~33,5 MB por execução (mediana), contra ~0,19 MB nas filas por linha, e 23 conflitos de escrita por execução (mediana). Latência p50 do arquivo GitHub (361 ticks) ficou perto da fila transacional (338); SQLite ficou em 862 porque os 3 agentes de nuvem não alcançam o arquivo local.

## P1 · SQLite real, 8 processos, 4.000 tarefas, 3 repetições por modo (`data/p1_sqlite.json`)

| Modo | efeitos duplicados | tarefas/s | reivindicação p50 / p95 / p99 (ms) | CPU total (s) | RSS máx (KB) |
|---|---|---|---|---|---|
| atômico (`BEGIN IMMEDIATE` + `UPDATE … RETURNING` + token) | **0, 0, 0** | 2.437–2.777 | 0,19–0,21 / 0,34–0,39 / 0,45–0,60 | 0,83–0,87 | ~13.700 |
| ingênuo (SELECT e depois UPDATE) · controle negativo | **1.533, 1.397, 1.479** | 2.271–2.475 | 0,25–0,27 / 5,8–8,6 / 33,9–53,8 | 1,18–1,24 | ~13.800 |

Crash com `kill -9`: com lease válido, ninguém reivindica (correto); após expirar, outro reivindica com token 2; a conclusão do trabalhador antigo com token 1 afetou **0 linhas**; a nova afetou 1; `integrity_check` = ok.

## P2 · corrida real de `git push` (5 rodadas, 2 clones, só no ramo de pesquisa; `data/p2_git_race.csv`)

Em **5 de 5** rodadas exatamente um push venceu e o outro foi recusado como não fast-forward; o perdedor releu, viu a linha já reivindicada e desistiu (0 reivindicações duplas). Push levou 1,59–2,02 s; reler e ceder, 0,32–0,39 s. A API de conteúdo com `sha` não pôde ser testada: o proxy deste ambiente recusa escrita por ela (HTTP 403), então o CAS usado foi o do próprio git. Os commits da corrida ficaram em `race/queue.md` no ramo de pesquisa.

## E2 · distribuição de execução e recursos (simulação, 32 sementes × 5 cenários × 6 políticas × 2 qualidades de previsão, 240 tarefas)

Prazos perdidos (mediana, previsão ruim) e ablação “só ordem por prazo, sem previsão” (`edf_only`):

| Cenário | FIFO | EDF+envelhecimento | Δ | híbrido c/ previsão boa | makespan FIFO→EDF | espera máx FIFO→EDF |
|---|---|---|---|---|---|---|
| base | 86 | 11,5 | −86,6% | 12 | +6,2% | +22,7% |
| local fora do ar | 148 | 58,5 | −60,5% | 55,5 | +4,1% | +14,3% |
| nuvem com atraso | 190 | 135 | −28,9% | 131 | +3,2% | +11,9% |
| rede instável | 131,5 | 42,5 | −67,7% | 38 | +7,6% | +12,7% |
| capacidade muda | 142 | 73 | −48,6% | 73,5 | +3,0% | +9,6% |

- O ganho vem quase todo da **ordem** (prazo + envelhecimento). A escolha de agente por previsão melhorou no máximo 4,5 tarefas e custou +33% de mensagens de coordenação (960 contra 720). Com previsões trocadas, o híbrido não piorou de forma relevante.
- Custo: EDF aumenta a espera máxima em 9,6–22,7% e o makespan em 3–7,6%. Há risco de starvation de tarefas grandes com prazo folgado; o envelhecimento reduz, não elimina. Justiça de Jain ficou 0,97–0,996 em FIFO, EDF e híbrido.
- **Negativo:** partição estática deixou tarefas presas em agentes fora do ar ou sem cota (175–232 de 240 concluídas no horizonte; Jain 0,65–0,93).
- **Negativo:** fallback para FIFO quando o erro de previsão passa de 20% apagou o ganho (base, previsão ruim: 88 prazos perdidos). Fallback para EDF sem previsão manteve (11). O detector de erro também disparou em 20% das execuções com previsão boa: foram as de nuvem com atraso que o modelo não previa. Ele é útil para detectar desvio real.
- Coerente com GOVERNANTIA GV-07 (prazo + idade venceu) e DI-03 (sem ganho genérico por velocidade).

## E3 · comunicação, memória e segurança

**Polling × eventos** (simulação, 200 dias, ~6 tarefas/dia, 5% de eventos perdidos; nenhum agendamento real alterado):

| Modo | consultas/dia | atraso p50 / p95 (min) | tarefas nunca vistas |
|---|---|---|---|
| polling 5 min | 289 | 2,6 / 4,4 | 0 |
| polling 20 min | 73 | 11,0 / 17,6 | 0 |
| polling 60 min | 25 | 32,3 / 52,6 | 0 |
| 60 min só 08–22h (como hoje) | 15 | 37,4 / 61,3 | 0 (o que chega à noite espera até 8h) |
| eventos | 6 | 0,3 / 0,4 | **52** |
| eventos + reconciliação a cada 60 min | 31 | 0,3 / 0,5 | 0 |

Eventos sozinhos perdem tarefas; eventos com uma consulta de reconciliação horária ficam com atraso de segundos e 0 perdas.

**Envelope assinado de tarefa** (protótipo `scripts/e3_envelope.py`, Ed25519 pela biblioteca `cryptography` já presente no host, 3 sementes, 450 envelopes cada): o validador deu o resultado esperado em **100%** dos casos de cada tipo. Assinatura forjada, alteração depois de assinar, projeto errado, ciclo de delegação, mais de 3 saltos, expirado, replay, conflito de chave idempotente e revisão velha: todos rejeitados. Ampliar escopo sem aprovação humana assinada ou incerteza acima de 20% foram para revisão humana. Uma aprovação humana forjada também. O controle ingênuo (só confere o destinatário) aceitou **todos** os ataques bem formados. Custo: 134–141 µs por envelope.

- Limite: injeção de instrução no texto da tarefa passa pelo validador como dado (20 de 20 aceitas). O validador garante que as permissões vêm só dos campos assinados, não que o executor ignore o texto. Isso precisa ser garantido na execução.
- A fila no GitHub **não** é autoridade de segurança: quem tem escrita no ramo pode publicar uma linha READY. Hoje a autoridade real é a aprovação do Maxx no Claude Duet antes de começar; o envelope assinado é o passo para que a própria fila carregue essa prova.

## Integração local proposta e rollback

Ver `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`. Resumo: fila SQLite atômica no host local como fonte de verdade, espelhada para nuvem por arquivo GitHub só como transporte; envelopes assinados; lease + token ligados ao Resource Ledger (`record_intent`/`confirm_applied` com chave idempotente); EDF + envelhecimento como ordem padrão, previsão só como desempate; fallback determinístico para EDF; revisão humana acima de 20% de incerteza. Rollback: tudo atrás de uma flag desligada por padrão; desligar volta ao fluxo atual (consulta horária + aprovação no Duet).

## Limitações

- Simulações usam modelos simplificados de rede, relógio e destino externo; números absolutos não se transferem para o host real.
- P1 e P2 são de um container Linux; Windows e macOS não foram medidos. P2 teve só 5 rodadas com 2 escritores, por respeito à cota do repositório.
- Issues reais não foram criados (evitar escrita pública fora do ramo); o modelo de Issues é simulado.
- Nenhuma medição de tokens; nada aqui é estimativa de tokens.

## Arquivos

`scripts/` (código), `data/` (resultados brutos e resumos), `tests/test_distributio.py` (5 testes, todos passando), `CHECKPOINTS.md`, `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`, `STATUS_AGENTE.md`, `HANDOFF_AGENTE.md`. Reprodução: `python3 -I scripts/<arquivo>.py data/<saida>.json` a partir desta pasta; P2 com `bash scripts/p2_git_cas_race.sh DIR 5 data/p2_git_race.csv` (escreve no ramo de pesquisa).
