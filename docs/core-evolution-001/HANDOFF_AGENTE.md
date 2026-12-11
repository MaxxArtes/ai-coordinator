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
