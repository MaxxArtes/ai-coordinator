# HANDOFF · AUCTORITAS 001
- Ler `AUCTORITAS_001_REPORT.md`.
- Reproduzir (desta pasta): `cd tests && python3 -m unittest test_auctoritas`; `python3 -I scripts/e1_corpus.py data`; `python3 -I scripts/e2_fuzz.py data`; `python3 -I scripts/e3_latency.py data`. Só biblioteca padrão.
- Próximo passo de maior valor: o diagnóstico local do RC4 com o Maxx; depois, a emissão decidida no servidor.
- Nunca contornar o bloqueio do RC4; qualquer ajuste vai por PR com testes.
