# CP-005 · Robustez das políticas e custo de verificação

## Resumo

3.456 rodadas virtuais e 128 medições locais adicionais. Reproduções determinísticas byte a byte para as simulações. Os ensaios físicos retêm todas as repetições; latências mudam em reexecuções. Ambiente Linux 6.18.64 x86-64, glibc 2.41, Python 3.12.16, SQLite 3.55.0, Git 2.56.1, afinidade de 9 CPUs. Limites cgroup v2 em localização padrão indisponíveis; não extrapolar capacidade ou latência para Windows/produção.

## GV-07 · Fila, robustez e justiça

Em 2.304 rodadas, a auditoria verificou capacidade, autorização, expiração, duplicidade e reserva residual. O ganho mediano pareado da ordenação por prazo com envelhecimento foi 3 entregas no prazo [1; 6] quando tarefas grandes chegaram primeiro, 2 [0; 5] nas rajadas intercaladas e 9 [4; 12] com tarefas pequenas urgentes. As diferenças foram iguais para previsões precisas, parciais ou erradas porque o braço usa idade e prazo quando a previsão está presente. Com o Predictor indisponível, caiu para FIFO e perdeu a meta pré-especificada de ganho mínimo em todos os estratos. A hipótese forte foi refutada. A estratégia ainda tem valor como política de prazos e idade em avaliação, especialmente com tarefas pequenas urgentes.

A proteção rígida para tarefas grandes antigas reprovou. Nas rajadas intercaladas, frente ao envelhecimento simples, a mediana perdeu 17 entregas no prazo [−21; −13], 17,0 pp de conclusão das pequenas e 10,9 pp das grandes. Parar de examinar tarefas que cabem quando uma grande espera deixa capacidade ociosa no fixture. Gate de prazo e métrica por classe devem acompanhar qualquer alternativa. Independência da previsão de duração e da autorização permanece uma hipótese de integração, com prazos conhecidos como entrada separada e teste fora desta distribuição.

## VA-06 · Lote × checkpoint × perfil de chegada

96/96 execuções preservaram 1.024 linhas, 16 commits terminais, integridade e a visão de snapshots mantidos. Resultados com leitor longo, medianas de seis repetições:

| Chegadas por rajada | Checkpoint | Lote | p99 de stream ms | p99 terminal ms | WAL pico bytes | CPU ms | Chamadas de checkpoint |
|---:|---|---|---:|---:|---:|---:|---:|
| 4 | Periódico | Fixo | 3,350 | 3,213 | 420.272 | 20,168 | 4 |
| 4 | Periódico | Adaptativo | 0,383 | 0,233 | 4.354.872 | 36,678 | 64 |
| 4 | Seletivo | Fixo | 3,196 | 3,039 | 420.272 | 20,842 | 3 |
| 4 | Seletivo | Adaptativo | 0,440 | 0,184 | 4.354.872 | 45,115 | 18 |
| 32 | Periódico | Fixo | 0,421 | 0,451 | 420.272 | 7,295 | 4 |
| 32 | Periódico | Adaptativo | 0,396 | 0,300 | 288.432 | 6,348 | 2 |
| 32 | Seletivo | Fixo | 0,259 | 0,233 | 420.272 | 6,741 | 3 |
| 32 | Seletivo | Adaptativo | 0,265 | 0,386 | 288.432 | 7,174 | 1 |

O adaptativo reduziu p99 de stream no fluxo esparso com leitores livres e longos. O ganho de tempo de confirmação trocou espera por commits, CPU e crescimento do WAL. Em rajada de 32 com leitor longo e checkpoint seletivo, o p99 terminal foi aproximadamente 66% pior, apesar da pequena variação no p99 de stream. A variante falha como configuração geral. No fluxo esparso, checkpoint seletivo reduziu chamadas com leitor longo (64→18 no lote adaptativo) e p99 de stream cresceu 14,8%, perto do teto proposto. O p99 terminal mediano melhorou nesse estrato, mas o pico do WAL ficou igual. Encerrar ou drenar snapshots cooperativamente é uma questão separada de chamar checkpoints com mais frequência.

## CM-03 · Revalidar no momento da entrega

32 medições locais com oito seeds, produtor, controle e consumidor em sessões distintas. Para cada grupo de 256 pedidos, 96 negados e 160 publicados em ambos os braços. A revalidação reutilizou 64 resultados e recalculou 96 (40% de recomputações evitadas). O cache simples teria selecionado um candidato para 96 pedidos sem concessão e 64 candidatos obsoletos ou incorretos para pedidos autorizados; esses resultados de referência foram contabilizados sem publicação. Com computação barata, recalcular teve mediana de 5,76 ms contra 6,64 ms para revalidar. Com computação cara, 64,17 ms contra 41,48 ms. O banco experimental serializa verificação de concessão, revisão e entrega sintética. A estratégia precisa de um contrato diferente quando o efeito e a autoridade vivem em serviços separados.

## HU-04 · Notificações e detalhes

1.152 rodadas, 32 sementes em cada perfil/criticidade/variante aplicável. O agrupamento de avisos não críticos reduziu a mediana de 140 para 21 com criticidade de 10% e para 63 com criticidade de 40%, conservando decisões, aprovações e avisos críticos. Esta ablação separa apresentação de admissibilidade. Com fila por prioridade e envelhecimento, a carga intermitente de alta criticidade piorou o p95 crítico mediano em 6 ticks (352,5→358,5), acima do teto de 5. Na carga limitada com alta criticidade, reduzir artificialmente o custo de leitura de casos simples elevou a mediana de decisões de 88 para 101. Com reabertura penalizada, caiu para 74. Nenhum desses custos foi observado em pessoas. Reportar pendências e decisões junto com p95 para evitar premiar uma política que simplesmente deixou de concluir casos tardios. No cenário intermitente de baixa criticidade, um seed ficou sem aprovação crítica e foi preservado; p95 de críticas usa os 31 seeds com medida definida.

[Critérios prévios](checkpoints/CP-005_PROTOCOL.md) · [Dados](data/cp5/) · [Scripts](experiments/) · [Handoff](HANDOFF_AGENTE.md)
