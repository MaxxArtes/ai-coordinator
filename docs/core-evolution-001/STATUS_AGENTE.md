# CORE EVOLUTION 001

Branch `feature/core-evolution-001`. Base `66b1190`, Core `0.6.1`. Versão de desenvolvimento `0.7.0a1`.

- Reprodução do WPS-02 concluída, com conferência de integridade do pacote remoto.
- Primeiros commits de implementação `bd468bd` (ToolBroker) e `4eb047f` (versão do Core).
- Reconciliação mais conservadora (`e642944`), leitura tipada por linhas e limites em bytes nos streams (`4eaba43`) passaram em testes dirigidos. Empacotamento da alpha validado (`18d0d62`).
- Suíte completa Windows iniciada na base. Consulte [baseline](BASELINE_REPORT.md) para a distinção entre CI, testes dirigidos e homologação.
- A primeira variante de empréstimo foi comparada em 192 pares. A perda no pior caso e a latência com prazos curtos mantiveram a variante no laboratório.
- O batch de leitura está disponível no contrato Python do ToolBroker, com autorização individual por etapa. A exposição por adaptador permanece pendente.

[Checkpoint 002](checkpoints/CP-002.md) · [Plano](IMPLEMENTATION_PLAN.md) · [Handoff](HANDOFF_AGENTE.md)
