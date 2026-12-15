# GOVERNANTIA 001

**Problema.** GOV-078 foi recuperado como hipótese do relatório periódico 123. Pergunta: os erros de prioridade e capacidade mudam quais tarefas são atendidas sem mudar quem está autorizado a produzir efeitos?

**Mecanismo observado no Core público.** TrajectoryPredictor normaliza telemetria e projeta orçamento em trajectory.py. InvariantOracle avalia evidência e revisão em invariants.py; a ponte alpha.2 usa pré-voo separado, identidade e fencing. resource_ledger.py registra intenção, aplicação, retenção e compensação de efeitos; Store.reserve tem semântica de reserva de execução. A semântica de reserva de CPU/RAM por máquina também precisa dialogar com Resource Governor e ATB. Classes separadas e testes individuais existem; falta prova de integração unificada GOV-078 na candidata local, especialmente em transições com quota e efeitos em voo.

**Garantia demonstrada.** GV-01/GV-03: 1.440 simulações com Oracle, capacidade e revisão conferidos por auditor separado do caminho de decisão. Zero violações nos rastros gerados. A falha de confirmação conservou a reserva no modelo. Controle negativo verificou sobrecapacidade, efeito sem reserva e promoção com escritores ainda ativos. Modelo A imita três domínios independentes, com quatro unidades por domínio; todas as políticas têm 12 no agregado, mas A não consegue executar tarefa de cinco unidades sem entreajuda.

| Recorte | FIFO B | Priorizado D | Idade/envelope F |
|---|---:|---:|---:|
| GV-01 previsão ruim, concluídas | 63 | 45,5 | — |
| GV-03 previsão ruim, concluídas | 62 | 42 | 53 |
| GV-03 previsão ruim, no prazo | 19,5 | 14 | 12 |
| GV-03 normal, concluídas | 60 | 56 | 49 |

**Limites e transferência.** Critério de adoção de F falhou. Não promover prioridade adaptativa nem alterar tempo do Governor com base nisso. Manter decisão sugestiva no Predictor e autorizações em outra autoridade, e testar a composição real em shadow. O modelo cobre previsão ruim, erro de reserva, fallback por intervalo, indisponibilidade do Oracle, grants revogados, rascunho obsoleto, rajada e retenção de estado indeterminado. Conflitos entre agentes, órfãos de SO reais, queda de supervisor real e contorno de mediador não foram reproduzidos nesta rodada. A regra real de revisão humana >20% deve ser preservada ao instrumentar estimativas. [Protocolos](PROTOCOLS.md) · [Resultados](EXPERIMENTAL_RESULTS.md)

## GOV-078 já existe em parte no Core público

GV-04 compôs APIs reais no snapshot 89f3b4f, em oito bancos SQLite descartáveis. O mesmo plano, com orçamento 5 versus 120, mudou `at_risk / replan_proposal` para `nominal / continue`. Em ambas as condições: ausência de aprovação causou ProposalNotApprovedError; Oracle sem prova, InvariantVerificationError; recurso incerto, UnresolvedResourceError. Revisão continuou em 1 nos seis bloqueios e avançou para 2 nas duas combinações aptas. Não havia workers vivos nem efeitos externos. Evidência de que a fronteira já opera no gate de ativação da revisão. Próximo incremento é validar as fronteiras compostas e medir capacidade real global, evitando reimplementar a separação demonstrada.

## Atualização CP-004

Atribuir à estimativa de capacidade a maior perda observada no novo fixture. Preservar separação Predictor, Oracle e Ledger; a confiança estimada não justificou promoção. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-005

GV-07 fez holdout por formato de carga, regime de previsão e classe. Não promover heurísticas com perda de prazo ou injustiça. Preservar separação de prioridade, capacidade e autoridade. [Evidências](CP005_RESULTS.md)
