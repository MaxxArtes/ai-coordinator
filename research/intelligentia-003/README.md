# INTELLIGENTIA 003

Continuação da INTELLIGENTIA 002 sobre a candidata pós-CORRECTIO (alpha.2 + 7 patches CORRECTIO + `0001`).

- `INTELLIGENTIA_003_REPORT.md` — resultados e decisões pendentes.
- `NEXT_IMPLEMENTATION_INSTRUCTIONS.md` — ordem de aplicação, migração, rollback e critérios de aceite.
- `patches/0002-knowledge-migration-and-batched-observations.patch` — aplica depois do `0001`.
- `tests/` — `test_knowledge_migration.py` (vai para `tests/` do produto) e `test_token_harness.py`.
- `experiments/` — E10 (tamanho de tarefa), E11/E11b (sobrecarga), E12 (mutação).
- `prototypes/size_resolver.py` — resolução de tamanho declarado/estimado/desconhecido.
- `harness/` — bateria de tokens reais e protocolo. **Nenhum token real foi medido nesta campanha.**
- `data/` — saídas dos experimentos e da suíte. `checkpoints/` — CP-001, CP-002.

Reproduzir (Linux, Python 3.13):
```
ALPHA2_SRC=<src da candidata> python3 -m pytest research/intelligentia-003/tests
python3 -I research/intelligentia-003/experiments/e10_size_sources.py research out.json 40
python3 research/intelligentia-003/harness/token_harness.py selftest --src <src>
```
