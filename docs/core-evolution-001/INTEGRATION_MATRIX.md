# Matriz de integração

| Contrato | Evidência atual |
|---|---|
| ToolBroker | Testes dirigidos locais de capacidades, auditoria e leitura |
| CLI Python | `--version` apresenta `0.7.0a1` na branch |
| Claude Code e OpenCode | Metadados dos pacotes em SemVer `0.7.0-alpha.1`; matriz de suporte aprovada |
| MCP e demais harnesses | Validação funcional da nova operação pendente por adaptador |
| Linux | Resultados reais do protótipo remoto; integração com a candidata pendente |
| Windows | Testes dirigidos locais; homologação de órfãos pendente |

## Ponte 0.7.0-alpha.2

Classificação: **confirmado** = medido com o binário real nesta máquina; **unitário** = coberto pelo gate automatizado com executor substituto; **documental** = só documentação; **pendente** = sem evidência.

| Agente | Versão local | Transporte | Ferramentas | Mediação | Evidência |
|---|---|---|---|---|---|
| Claude Code | 2.1.322, Windows 11 | MCP stdio (`ai_coordinator.mcp_server`) e CLI `bridge call` | `bridge_status`, `workspace_read_lines`, `workspace_python_symbols`, `read_batch` | Cooperativa confirmada sem adoção (0/3). Mediada para `Read`/`Grep`/`Glob` confirmada (2/2 rodadas migraram para a ponte). Terminal não coberto | [Adaptador](CLAUDE_CODE_ADAPTER.md), [cobertura](evidence/alpha2/claude_coverage_probe.json), [falhas de hook](evidence/alpha2/claude_hook_failure_probe.json) |
| Codex | 0.175.0 | MCP stdio documentado | — | Pendente. Hooks do Codex não são equivalentes aos do Claude Code | Pendente |
| OpenCode | 2.5.1 | MCP e plugins documentados | — | Pendente | Pendente |
| CLI | branch | `ai-coordinator bridge` | as mesmas | Mesma API e mesmo Broker do MCP | Confirmado: chamada pelo Bash do Claude Code identificou `claude_code` pela cadeia de processos |
