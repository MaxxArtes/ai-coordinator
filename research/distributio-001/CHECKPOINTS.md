# DISTRIBUTIO 001 · checkpoints

Base: `feature/core-evolution-001` @ 89f3b4f (v0.6.1 alpha.2). alpha.3 não está no remoto. Nenhum arquivo fora de `research/distributio-001/` foi alterado.

## CP-001 · 2026-12-15 ~22:40Z · filas e protocolos
- E1 (simulação, 32 sementes × 4 filas × 5 variantes, 160 tarefas, 6 agentes): `data/e1_summary.csv` (medianas) e `data/e1_totals.csv` (somas de eventos raros).
- P1 (medição física, SQLite 3 WAL, 8 processos, 4.000 tarefas, 3 repetições por modo): `data/p1_sqlite.json`.
- Achado principal: reivindicação atômica + lease + token de fencing + chave idempotente foi a única combinação sem perda, sem duplicata de efeito e sem escrita velha aceita em todas as filas atômicas. Sem atomicidade (Issues), o fencing troca duplicata por retrabalho e deixa 287 tarefas sem conclusão no horizonte (somadas em 32 sementes).

## CP-002 · 2026-12-15 · corrida git, agendamento, comunicação e segurança
- P2 (físico): 5/5 rodadas com um vencedor e um recusado; push 1,6–2,0 s.
- E2: EDF + envelhecimento reduziu prazos perdidos em 28,9–86,6% contra FIFO sem previsão; previsão acrescentou pouco; estático e fallback para FIFO negativos.
- E3: eventos + reconciliação horária: 0 perdas e p95 < 1 min com 31 consultas/dia; envelope assinado 100% do esperado no corpus adversarial, controle ingênuo aceitou todos os ataques.

## CP-003 · relatório final
- DISTRIBUTIO_001_REPORT.md, NEXT_IMPLEMENTATION_INSTRUCTIONS.md, STATUS_AGENTE.md, HANDOFF_AGENTE.md, tests/test_distributio.py (5 ok).
