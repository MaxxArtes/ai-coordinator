# HANDOFF_AGENTE: GOVERNANTIA 002
Reproduzir: `python3 -I scripts/e1_compare.py data` (cerca de 4 min em 4 CPUs) e `python3 -I scripts/e2_recommended.py data`.
Testes: `python3 -I tests/test_governantia_002.py`.
Arquivos: `scripts/sched.py` (simulador), `data/e1_summary.csv`, `data/e2_summary.csv`, `data/e*_rows.json`.
Próximo agente: usar na SYNTHESIS 001; não reabrir. O passo que destrava a implementação é a medição física de CPU.
