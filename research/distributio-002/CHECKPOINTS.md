# DISTRIBUTIO 002 · checkpoints

Base: `research/cloud/distributio-001` @ `e1b9454` (que parte de `feature/core-evolution-001` @ `89f3b4f`, v0.6.1 alpha.2). alpha.3 não está no remoto. Nada fora de `research/distributio-002/` foi alterado.

## CP-001 · 2026-12-16 ~13:45Z · protótipo integrado
- `proto/dq.py`: fila SQLite WAL com inbox (dedupe), lease + token de fencing, lápide de cancelamento, outbox durável, ledger simulado (intenção → aplicado → compensação), destino simulado com chave idempotente, envelopes Ed25519 com key_id, rotação, revogação e escopo; oráculo de invariantes simulado. Transporte separado da autoridade.
- `tests/test_distributio002.py`: 15 testes (replay, ACK perdido, crash antes/depois do commit, reinício, intenção sem efeito, partição, conflito, cancelamento antes/depois do efeito, revisões, rotação, revogação, chave de outro emissor, escopo, adulteração/ciclo/destinatário, tarefas em revisão nunca reivindicadas). Todos passam.
- P1 físico (`data/p1_crash.json`): 3 × 600 tarefas, 6 processos, crash com os._exit em 4 pontos + kill -9 + partição + 12 cancelamentos + reinício: 0 violações nas três; controle sem chave idempotente teria duplicado 39, 3 e 53 efeitos.

## CP-002 · 2026-12-16 ~14:10Z · despacho, transporte e relatório
- E2 (simulação, 32 × 7 × 7 × 2): EDF+env 0,5 melhor em prazo em todos os cenários; guarda de starvation reduz cauda com custo em prazo; reserva para grandes e LSF negativos.
- P4/P4b (físico, git local): bytes por push ~iguais entre formatos; conflitos 3/60 tabela, 60/60 log, 0/60 log com union, 0/60 arquivo por tarefa.
- E4 (simulação): eventos sem reconciliação perdem 58 de ~1.200; dedupe zera duplicatas; buraco na sequência não pega a última perda; reconciliação incremental fecha a cauda; leitura incremental ~315× menos bytes.
- Relatório final, NEXT_IMPLEMENTATION_INSTRUCTIONS, STATUS_AGENTE, HANDOFF_AGENTE.
