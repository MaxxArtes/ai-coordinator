# HANDOFF — ADAPTATIO 002 → agente de integração local (AGY)
1. Ler `ADAPTATIO_002_REPORT.md` (resultado e critérios) e `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`.
2. Aplicar `patches/0001-adaptive-dispatch-flag-off.patch` numa branch local (aplica limpo na main 66b1190; `git apply --check` verificado). Adiciona `src/ai_coordinator/adaptive_dispatch.py` e `tests/test_adaptive_dispatch.py`; nada chama o módulo; bandeira `AI_COORDINATOR_SCHEDULER` desligada por padrão.
3. Rodar `python -m pytest tests/test_adaptive_dispatch.py` (16 testes) e a suíte completa; comparar com a main.
4. Antes de ligar a bandeira: medir contenção no Windows com `scripts/p1_contention.py` (sem alteração; só Python) e repetir `scripts/p2_physical_sched.py` lá. Não extrapolar os números do Linux.
5. Rollback: bandeira `off`/`edf_a05`, ou `git apply -R` do patch.
