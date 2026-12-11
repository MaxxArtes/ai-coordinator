# Handoff para o agente local (0.7.0-alpha.2 → alpha.3)

Branch: `research/cloud/efficiency-002`, a partir de `794f319` (INTEGRATIO 001). Nada foi alterado em `main`, `feature/core-evolution-001` ou no Desktop. Os protótipos importam o Core de `src/` sem modificá-lo.

## Aplicar primeiro (ordem)

1. **`alwaysLoad: true` no servidor MCP do Coordinator** (entrada do `.mcp.json` / plugin). Mudança de uma linha; nos dados, removeu 100% das chamadas ToolSearch e ~80–94% do excesso do modo mediado.
2. **Trocar "negar nativo" por "não oferecer nativo"** no perfil estrito: `--tools`/`disallowedTools` sem Read/Grep/Glob + MCP `alwaysLoad`. Braço D: −30% tokens vs nativo.
3. **Perfil padrão = proxy transparente** (braço E): hooks PreToolUse/PostToolUse → daemon → `ToolBroker.execute("native_access")`. Portar `prototypes/eff002/{daemon,hook}.py` para `ai-coordinator hook pre|post` + `ai-coordinator mediator` no Core. Hook sem decisão no caso permitido; `deny` com motivo de política; falha fechada.
4. **Bash por `updatedInput` → wrapper de compactação** (−49% tokens no teste de log). Só depois de: parser estrito no lugar de `argv0`, não colapsar linhas com `error|fail|warn|traceback`, e decisão `allow` emitida apenas quando o Broker autorizou.
5. Adaptador MCP: devolver texto compacto sem envelope do Broker (−32% a −62% de bytes); envelope fica no SQLite.
6. `SessionStart` com `additionalContext` ≤ 1 KB (tarefa ativa, revisão, restrições) em vez de o modelo chamar `bootstrap_project` [não medido].

## Validar localmente (pendente aqui)

- Repetir `BENCHMARK_SPEC` com o modelo que você usa (Opus/Sonnet), n ≥ 5, e **tarefa longa** no próprio repositório.
- Reproduzir no binário local: `claude --version`; conferir 0 ToolSearch com `alwaysLoad`.
- Windows nativo/WSL2: transporte do hook (named pipe com ACL), latência do Python, timeout de hook no settings.
- Identidade: vincular `CLAUDE_PID`/peer credentials ao token; revogação em voo; mover o registro `post` para o SQLite do Broker (atomicidade).
- Edit/Write: `ResourceLedger.record_intent` no pre e `confirm_applied(post_hash)` no post.
- **Verificação cruzada com o `agy`** (regra `fechar-com-agy` do projeto): o binário não existe neste container, então as conclusões daqui **não** passaram por ele. Brief sugerido: tabelas de `EXPERIMENTAL_RESULTS.md` + as 5 recomendações acima + perguntas "o que não medi antes de recomendar `alwaysLoad` como padrão?" e "qual risco do proxy transparente eu não nomeei?".

## Rollback

Cada item é configuração ou adaptador: remover `alwaysLoad`, remover hooks do settings, voltar `--tools`. O Core não muda.

## Comandos

```bash
cd research/efficiency-002
python3 -m unittest tests/test_eff002.py
python3 experiments/bench.py --arms A,D,E,H,I,J --reps 5 --model sonnet --out experiments/results/local
python3 experiments/summarize.py experiments/results/local/runs.jsonl
```
