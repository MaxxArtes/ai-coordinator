# Status — PROBATIO 002
Concluída em 2026-12-16. Sem alpha.3, sem candidata 1b18e3c no GitHub, sem agentes reais, sem homologação.
- 5 patches integrados: main 1200 passaram (+43), alpha.2 1245 (+41), só as 2 falhas antigas.
- D-reconcile v1 deixava sobreviver o mutante "COMPENSATED sem confirmação"; v2 corrige o teste.
- Memória verificada com 10 processos reais: 0 erradas (também com 39 kill -9); controle legado 2.358; principal forjado 488.
- U-recover é redundante na alpha.2 (já corrigido lá).
