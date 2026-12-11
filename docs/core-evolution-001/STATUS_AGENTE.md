# CORE EVOLUTION 001

Branch `feature/core-evolution-001`. Base `66b1190`, Core `0.6.1`. Versão de desenvolvimento `0.7.0a2` (`0.7.0-alpha.2` nos pacotes de harness).

- Reprodução do WPS-02 concluída, com conferência de integridade do pacote remoto.
- Primeiros commits de implementação `bd468bd` (ToolBroker) e `4eb047f` (versão do Core).
- Reconciliação mais conservadora (`e642944`), leitura tipada por linhas e limites em bytes nos streams (`4eaba43`) passaram em testes dirigidos. Empacotamento da alpha validado (`18d0d62`).
- Suíte completa Windows iniciada na base. Consulte [baseline](BASELINE_REPORT.md) para a distinção entre CI, testes dirigidos e homologação.
- A primeira variante de empréstimo foi comparada em 192 pares. A perda no pior caso e a latência com prazos curtos mantiveram a variante no laboratório.
- **0.7.0-alpha.2:** ponte Core → CLI/MCP → ToolBroker (`08e51bc`), atrás de `AI_COORDINATOR_EXPERIMENTAL_BRIDGE=1`. Gate local de 25 testes aprovado. Suíte completa com 1.316 aprovações e 1 falha de ambiente do Desktop. Claude Code real usou a ponte com recibos verificados. Sem hook, não houve adoção voluntária; com negação das leituras nativas houve adoção, com mais turnos e tokens.

[Checkpoint 004](checkpoints/CP-004.md) · [Gate](INTEGRATION_GATE.md) · [Adaptador Claude Code](CLAUDE_CODE_ADAPTER.md) · [Plano](IMPLEMENTATION_PLAN.md) · [Handoff](HANDOFF_AGENTE.md)
