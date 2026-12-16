# ADAPTATIO 002 — checkpoints

- CP-001 (2026-12-16 ~17:37Z): protótipo `proto/adaptive_dispatch.py`, 15 testes, P1 (contenção física), P2 (ensaio físico, 60 rodadas), patch com bandeira desligada e regressão da suíte principal. Defeito de espera infinita com a trava de CPU encontrado e corrigido (reserva da cabeça da fila).
- CP-002 (2026-12-16 ~18:12Z): P2b/P2c (reserva 250 e 1000, físico), P3 (8.640 rodadas, mesmo código), limiar padrão da reserva 1000, patch refeito e reverificado, relatório final.
