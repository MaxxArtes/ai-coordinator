# Matriz de compatibilidade (gerada por scripts/render_matrix.py)

Nível: 0 desconhecido · 1 documental · 2 unitário · 3 confirmado. Célula vazia = 0 (sem evidência).
Fonte: documentos da alpha.2 (feature/core-evolution-001 @ 89f3b4f). Nada aqui foi medido nesta missão.

| capacidade | claude_code 2.1.322 | codex 0.175.0 | opencode 2.5.1 | agy 1.5.16 |
|---|---|---|---|---|
| mcp_stdio | 3 | 1 | 1 |  |
| cli_bridge | 3 |  |  |  |
| executor_observation | 3 | 1 | 1 |  |
| read_mediation | 3 |  |  |  |
| hook_fail_closed | 3 |  |  |  |
| cancel |  |  |  |  |
| streaming |  |  |  |  |
| structured_result |  |  |  |  |
| state_query |  |  |  |  |
| token_telemetry | 2 | 2 | 2 |  |
| quota_telemetry | 2 | 2 |  | 2 |
| os_sandbox | 0 |  |  |  |

## Evidência por célula

- claude_code · mcp_stdio: confirmado (CLAUDE_CODE_ADAPTER.md, gate G02)
- claude_code · cli_bridge: confirmado (INTEGRATION_MATRIX.md, linha CLI)
- claude_code · executor_observation: confirmado (CLAUDE_CODE_ADAPTER.md, cadeia [claude])
- claude_code · read_mediation: confirmado (PreToolUse deny em Read/Grep/Glob, 2/2 rodadas)
- claude_code · hook_fail_closed: confirmado (onFailure block bloqueia; sem ele a falha é aberta)
- claude_code · token_telemetry: unitário (provider-telemetry-matrix.md, fixtures sintéticas)
- claude_code · quota_telemetry: unitário (provider-telemetry-matrix.md, depende da statusline)
- claude_code · os_sandbox: desconhecido (modo controlado indisponível no Windows nativo)
- codex · mcp_stdio: documental (INTEGRATION_MATRIX.md: MCP stdio documentado, pendente)
- codex · executor_observation: documental (KNOWN_LIMITATIONS.md: reconhece o processo, sem teste real)
- codex · token_telemetry: unitário (provider-telemetry-matrix.md, sessions/*.jsonl)
- codex · quota_telemetry: unitário (provider-telemetry-matrix.md, rate_limits podem vir nulos em exec)
- opencode · mcp_stdio: documental (INTEGRATION_MATRIX.md: MCP e plugins documentados, pendente)
- opencode · executor_observation: documental (KNOWN_LIMITATIONS.md: reconhece o processo, sem teste real)
- opencode · token_telemetry: unitário (provider-telemetry-matrix.md, opencode.db somente leitura)
- agy · quota_telemetry: unitário (provider-telemetry-matrix.md, cache do quota-guard)

## Plano fail-closed resultante (exige nível 3)

- claude_code 2.1.322: {'dispatch': True, 'reads': 'mediated', 'cancel': 'fence_kill_reconcile', 'output': 'final_only', 'result': 'human_review', 'reconcile': 'uncertain_to_review'}
- codex 0.175.0: {'dispatch': False, 'reason': 'transporte não verificado para esta versão'}
- opencode 2.5.1: {'dispatch': False, 'reason': 'transporte não verificado para esta versão'}
- agy 1.5.16: {'dispatch': False, 'reason': 'transporte não verificado para esta versão'}
- qualquer outra versão, versão sem parse ou agente desconhecido: dispatch False
