# HANDOFF · DISTRIBUTIO 002

- Ler `DISTRIBUTIO_002_REPORT.md`; dados em `data/`.
- Reproduzir (a partir desta pasta): `cd tests && python3 -m unittest test_distributio002` (precisa de `cryptography`); `python3 -I scripts/p1_crash_run.py /tmp/p1 data/p1_crash.json` (~35 s); `python3 -I scripts/e2_sched_sim.py data/e2_rows.json > data/e2_summary.csv` (~65 s); `python3 -I scripts/e4_events_sim.py data/e4_rows.json`; `bash scripts/p4_git_transport.sh /tmp/p4 data/p4_git_transport.csv`; `bash scripts/p4b_rebase_conflicts.sh /tmp/p4b data/p4b_rebase_conflicts.csv 60 1` (git local, sem rede).
- Frente mais promissora: rodar P1 no Windows da alpha.3 e ligar `complete` ao Resource Ledger real.
- Não tocar src/, main, MCP, agendamentos ou percentuais oficiais sem autorização do Maxx.
