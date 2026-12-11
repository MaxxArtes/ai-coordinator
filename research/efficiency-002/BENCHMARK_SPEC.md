# Especificação do benchmark (reproduzível no agente local)

## Execução

```bash
cd research/efficiency-002
python3 -m unittest tests/test_eff002.py                       # 12 testes, sem modelo
python3 experiments/bench.py --arms A,D,E,H,I,J --reps 5 --model sonnet --out experiments/results/local-sonnet
python3 experiments/bench_bash.py --reps 5 --model sonnet --out experiments/results/local-bash.jsonl
python3 experiments/summarize.py experiments/results/local-sonnet/runs.jsonl
python3 experiments/format_compare.py
```
Requisitos: Claude Code no PATH (registrar `claude --version`), Python ≥ 3.11, `mcp>=2`, `cryptography`, checkout do Core (`src/`) no mesmo repositório. Unix socket: Linux, macOS, WSL2. Windows nativo exige trocar o transporte do hook (named pipe) — ver handoff.

## Braços

| Id | Configuração | Corresponde a |
|---|---|---|
| A | nativo, `--tools Read,Grep,Glob,Bash` | Claude Code nativo |
| B | + MCP + instrução (sem ToolSearch → MCP carregado) | cooperativo |
| C | + hook nega Read/Grep/Glob (sem ToolSearch) | mediado por hook, sem descoberta |
| D | `--tools ""` + MCP `alwaysLoad` | ferramentas antecipadas, nativo ausente |
| E | nativo + hooks pre/post → daemon → ToolBroker | proxy transparente (melhor arquitetura) |
| F | C + MCP `alwaysLoad` | — |
| G | B com ToolSearch disponível | cooperativo como no uso real |
| H | C com ToolSearch disponível | **"mediado" observado localmente** |
| I | H + MCP `alwaysLoad` | correção mínima do modo local |
| J | A com ToolSearch disponível | nativo real |

## Métricas (campos de `runs.jsonl`)

`total_tokens` = input + cache_read + cache_creation + output; `uncached_tokens` = input + cache_creation + output; `turns`, `duration_ms` (CLI), `wall_s` (harness), `tool_names`, `toolsearch_calls`, `mcp_calls`, `tool_errors` (resultados `is_error`), `denials`, `receipts` (pareamento Broker+hook ou Broker MCP), `score` (0–1, quatro checagens), `cost_usd` (base de lista do CLI). Bash: `tool_result_bytes`, `full_logs`, `correct`.

## Controles obrigatórios

Mesmo modelo e versão do CLI por tabela; sessão isolada (`--strict-mcp-config`, `--setting-sources local`, `--disable-slash-commands`, `--no-session-persistence`); fixture e estado novos por execução; braços intercalados; registrar descartes (ex.: rodada inválida de permissão do Bash). Não comparar tabelas de modelos diferentes entre si em valor absoluto.

## Extensões pedidas para a próxima rodada

1. Tarefa longa (≥ 15 turnos) com leitura + edição + `pytest` no próprio Core, para medir lote, cache por versão e dedup.
2. Opus e o modelo padrão do usuário; n ≥ 5.
3. Windows nativo e WSL2: latência do hook (cold start do Python) e named pipe.
4. Agent SDK com `canUseTool`/hooks em processo em vez de hook de comando.
