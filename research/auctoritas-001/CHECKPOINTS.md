# AUCTORITAS 001 · checkpoints
Base `89f3b4f` (alpha.2). Nada fora de `research/auctoritas-001/`.
## CP-001 · 2026-12-16 ~15:05Z · relatório completo
- Evidência lida: adaptador, auditoria e gate da alpha.2, hook observador, `bridge.open_session`. RC4 ausente.
- Protótipo `proto/auth.py`, corpus de 45 casos com ablação e controles, fuzz de 20.000 requisições com oráculo, custo por decisão, 7 testes.
- Erro do próprio protótipo achado pelo corpus (nomes de processo) e corrigido.
