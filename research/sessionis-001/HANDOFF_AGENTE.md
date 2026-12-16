# HANDOFF · SESSIONIS 001
- Ler `SESSIONIS_001_REPORT.md`.
- Reproduzir (desta pasta): `cd tests && python3 -m unittest test_sessionis`; `python3 -I scripts/e1_attacks.py data/e1_attacks.json`; `python3 -I scripts/e2_continuity_sim.py data/e2_rows.json`; `python3 -I scripts/e2b_ttl_sweep.py data/e2b_ttl.json`; `python3 -I scripts/e3_latency.py data/e3_latency.json`. Só biblioteca padrão.
- Próximo passo de maior valor: localizar no PC do Maxx onde o RC4 guarda a sessão hoje (com ele).
- Não guardar TOTP, identificadores ou chaves em GitHub, memória ou log.
