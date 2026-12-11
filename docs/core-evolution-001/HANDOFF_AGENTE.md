# Continuidade

Abra `D:\ai-coordinator-core-evolution-001`, na branch `feature/core-evolution-001`. A `main` continua em `66b1190`. A candidata experimental é `0.7.0a2` (`0.7.0-alpha.2` nos pacotes de harness), sem release publicada. Tarefa do coordenador: `1f8b304f5b844299`.

## Estado

- Ponte implementada em `src/ai_coordinator/bridge.py`, exposta pela CLI (`ai-coordinator bridge`) e pelo servidor MCP. Requer `AI_COORDINATOR_EXPERIMENTAL_BRIDGE=1`; o MCP também exige `AI_COORDINATOR_BRIDGE_SESSION`.
- [CP-004](checkpoints/CP-004.md), [Gate](INTEGRATION_GATE.md), [Adaptador Claude Code](CLAUDE_CODE_ADAPTER.md), [Segurança](SECURITY_AUDIT.md).
- Evidências reais em `evidence/alpha2/`. Scripts para reproduzir em `scripts/integratio/`.

## Reproduzir

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q tests/test_core_evolution_bridge.py
python scripts/integratio/bridge_batch_probe.py --output <json>
python scripts/integratio/claude_coverage_probe.py --runs 2 --output <json>   # usa o Claude Code local
python scripts/integratio/claude_hook_failure_probe.py --output <json>        # usa o Claude Code local
```

## Próximo passo

EFFICIENCY 002 LOCAL. Separe os custos fixos e por operação da integração com o Claude Code e teste, um por vez:

1. Carregamento antecipado: `alwaysLoad: true` no servidor e `_meta["anthropic/alwaysLoad"]` por ferramenta (Claude Code ≥ 2.1.285), em vez de `ToolSearch`.
2. Instrução inicial compacta que indique a ponte antes da primeira leitura, para evitar negações.
3. Recibo compacto no retorno ao modelo, com recibo completo no Core.
4. Só depois disso, adapte o harness do QB001. Ele usa `--safe-mode`, que desliga MCP e hooks; os braços precisam da mesma configuração isolada.

## Pendências anteriores

- CI `48808536120`: o macOS 3.11 falhou no limite de overhead do coletor do Desktop e o macOS 3.14 foi cancelado. A repetição depende de acesso autenticado ao GitHub.
- Auditoria do mediador privilegiado, descendentes por backend, Codex e OpenCode com a ponte, Linux e macOS.
- A política de empréstimo de vagas segue no laboratório.

## Estado após EFFICIENCY 002 (CP-005, `EFFICIENCY_002.md`)

- Flags experimentais em `ea04148`/`39b158f`: `AI_COORDINATOR_BRIDGE_ALWAYS_LOAD`, `AI_COORDINATOR_BRIDGE_HINT`, `AI_COORDINATOR_BRIDGE_RECEIPT=compact`, mais `workspace_search`. A correção do CI Windows/Python 3.11 está em `ea04148`; confira o Verify do último push.
- QB002: 18/18 aprovadas. Mediação sem ganho nas tarefas reais; ponte usada só em `quick01`.
- Harness do QB002 adaptado no worktree `D:\ai-coordinator-quick-benchmark-001` (não versionado; cópia em `evidence/efficiency002/qb002`). O runner original do QB001 está em `benchmark_runner.qb001.py`.

## Próximos passos

1. Encerrar o servidor MCP junto com o agente (processo restante em `quick01`).
2. Resumo de saída de testes com log recuperável pela ponte. É o maior volume de contexto em tarefas de código.
3. Corrigir `reporting.public_run`, que descarta o campo `bridge` no resumo.
4. QB002 com 3 repetições antes de qualquer conclusão.
5. Codex 0.175.0 e OpenCode 2.5.1: sondas reais com a ponte (não executadas).
6. Experimento de autonomia (seção 9 da missão): não iniciado.
