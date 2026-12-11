# STATUS · EFFICIENCY 002

**Estado:** concluída a rodada Cloud (~60 min). Branch `research/cloud/efficiency-002` (base `794f319`).

| Frente | Situação | Evidência |
|---|---|---|
| A Descoberta | Mecanismos identificados e testados no binário 2.1.345 | [TOOL_DISCOVERY_ANALYSIS](TOOL_DISCOVERY_ANALYSIS.md) |
| B Mediação transparente | Proxy por hook implementado e medido; 100% recibos pareados | [TRANSPARENT_MEDIATION_SPEC](TRANSPARENT_MEDIATION_SPEC.md) |
| C Rejeições | Ciclo local reproduzido (+59%/+105% tokens) e eliminado com `alwaysLoad` (+11%/+6%) | [EXPERIMENTAL_RESULTS](EXPERIMENTAL_RESULTS.md) |
| D Contexto | Prefixo fixo é o custo dominante; formato compacto −32–62%; Bash −49% | [CONTEXT_OPTIMIZATION](CONTEXT_OPTIMIZATION.md) |
| E Autonomia (ARTEX) | Só padrões de arquitetura aproveitados; nenhum código importado ou executado (plataforma de pentest ofensivo) | [CLAUDE_NATIVE_INTEGRATION](CLAUDE_NATIVE_INTEGRATION.md), seção ARTEX em [CHECKPOINT](checkpoints/CP-001.md) |
| F Custo real | 52 execuções reais Haiku/Sonnet, US$ 0,19 | [BENCHMARK_SPEC](BENCHMARK_SPEC.md) |
| G Segurança | Fail-closed, timeout, escopo testados; identidade, descendentes e SO pendentes; modo controlado **não** declarado | [SECURITY_ANALYSIS](SECURITY_ANALYSIS.md) |

**Bloqueios/limites:** sem Opus, sem Windows/macOS, sem Agent SDK instalado, `agy` ausente no container (verificação cruzada pendente), tarefas curtas. Próximo passo: [HANDOFF_LOCAL_AGENT](HANDOFF_LOCAL_AGENT.md).
