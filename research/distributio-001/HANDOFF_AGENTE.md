# HANDOFF · DISTRIBUTIO 001

Para quem continuar:
- Ler `DISTRIBUTIO_001_REPORT.md` primeiro; dados brutos em `data/`.
- Reproduzir: `cd research/distributio-001 && python3 -I scripts/e1_queue_sim.py data/e1_rows.json` (≈1 min), `e2_sched_sim.py` (≈1,5 min), `e3_polling_sim.py`, `e3_envelope.py` (precisa da biblioteca `cryptography`), `p1_sqlite_claims.py /tmp/p1 data/p1_sqlite.json`. Testes: `cd tests && python3 -m unittest test_distributio`.
- P2 escreve commits reais no ramo de pesquisa; não rodar em outro ramo.
- Frente mais promissora para aprofundar: P1 no host local (Windows/macOS) e integração do token ao Resource Ledger.
- Não tocar src/, main, MCP, agendamentos ou percentuais oficiais sem autorização do Maxx.
