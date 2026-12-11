# Adaptador Claude Code — ponte experimental 0.7.0-alpha.2

Verificado em Windows 11, Claude Code `2.1.322`, Python `3.14.5`, SDK MCP `2.3.0`. Em outras versões e plataformas, cada contrato abaixo precisa ser medido de novo.

## Modos

| Modo | Como liga | O que garante | O que não garante |
|---|---|---|---|
| Cooperativo | Plugin ou `--mcp-config` com a flag e a sessão no ambiente | Toda chamada às ferramentas da ponte tem recibo verificado no Core | Que o agente use a ponte. Nos testes reais ele não usou nenhuma vez |
| Mediado (leituras) | Cooperativo + hook `PreToolUse` que nega `Read`, `Grep` e `Glob` | Leituras pelas ferramentas nativas de arquivo são negadas e o agente migra para a ponte | Bash e PowerShell continuam como desvio. O hook só registra essas chamadas |
| Controlado | Não disponível | — | Exige isolamento do SO. O sandbox do Claude Code não roda em Windows nativo |

## Uso

Supervisor, fora do canal do modelo:

```powershell
$env:AI_COORDINATOR_EXPERIMENTAL_BRIDGE = "1"
ai-coordinator bridge open --task <id> --revision <rev> --purpose "<finalidade>" --executor-kind claude_code --max-calls 200 --ttl 3600
# devolve session_id (público, não é segredo)
$env:AI_COORDINATOR_BRIDGE_SESSION = "<session_id>"
claude
```

O Claude Code repassa o próprio ambiente aos servidores MCP stdio. Isso foi confirmado com um `mcp.json` sem o identificador da sessão: o servidor recebeu o valor do ambiente do `claude` e a leitura teve recibo. Por isso o plugin existente (`ai-coordinator-mcp`) expõe a ponte sem mudar o `.mcp.json`. Sem a flag, o servidor lista só as ferramentas da 0.7.0a1.

Ferramentas expostas: `bridge_status`, `workspace_read_lines`, `workspace_python_symbols` e `read_batch`. Nomes no Claude Code: `mcp__<servidor>__<ferramenta>`; no plugin, `mcp__plugin_ai-coordinator_ai-coordinator__<ferramenta>`.

Modo mediado, em `.claude/settings.json` do projeto:

```json
{"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
  "command": "python <repo>/scripts/integratio/claude_tool_observer.py --log <arquivo>.jsonl --mode mediated",
  "timeout": 10, "onFailure": "block"}]}]},
 "permissions": {"deny": ["Bash(ai-coordinator bridge open*)", "PowerShell(ai-coordinator bridge open*)"]}}
```

A regra `deny` impede que o próprio modelo abra sessões pelo terminal. Sem ela, o agente pode emitir sessões para si mesmo. A sessão só concede leitura dentro do projeto, o mesmo alcance das ferramentas nativas, mas a operação é de supervisor.

## Contratos medidos com o binário real

| Contrato | Resultado | Evidência |
|---|---|---|
| Servidor MCP stdio com a ponte, chamado por `claude -p` | Confirmado. O `operation_id` informado pelo agente é o mesmo do Core, com o par `allowed`/`completed` | G02 em [INTEGRATION_GATE](INTEGRATION_GATE.md) |
| Herança do ambiente do `claude` pelo servidor MCP | Confirmado | idem |
| Executor observado pelo SO | `claude_code`, cadeia `[claude]` no servidor MCP; `[bash, bash, bash, claude]` na CLI chamada pelo Bash | recibos da ponte |
| Adoção voluntária da ponte | 0 de 3 leituras em 2 rodadas cooperativas | [claude_coverage_probe.json](evidence/alpha2/claude_coverage_probe.json) |
| Hook `PreToolUse` com `deny` | O agente migra para a ponte. Houve 2 chamadas pela ponte com recibo em cada uma das 2 rodadas | idem |
| Carga de esquemas MCP | As ferramentas MCP chegam como diferidas. O agente chamou `ToolSearch` antes de usá-las, o que custou um turno | idem |
| Hook que sai com código 1 ou estoura o timeout | A ferramenta executa (falha aberta) | [claude_hook_failure_probe.json](evidence/alpha2/claude_hook_failure_probe.json) |
| Mesmas falhas com `onFailure: "block"` | A ferramenta é bloqueada | idem |
| Hook com intérprete que sai com código 2 (por exemplo, script ausente) | Bloqueia, porque 2 é o código de bloqueio de `PreToolUse` | primeira rodada do probe, descartada como teste da política |

## Riscos do adaptador

- O hook observa somente chamadas de ferramenta. Comandos de terminal que leem arquivos (`cat`, `type`, `Get-Content`) não passam pela ponte. Não ocorreram nas rodadas medidas, o que não prova que não ocorram.
- O identificador da sessão não autentica o agente. A autenticação vem do vínculo com o processo executor (PID e horário de criação), observado pelo SO. Outro processo do mesmo usuário que conheça o identificador só consegue usar uma sessão ainda não vinculada, e somente se for um executor do tipo esperado.
- Subagentes do Claude Code rodam no mesmo processo. A ponte vincula o processo `claude`, e o recibo não distingue o subagente. O hook recebe `agent_id` e o registra.
