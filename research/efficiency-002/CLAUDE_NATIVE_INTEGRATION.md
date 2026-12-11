# Integração nativa com o Claude Code · EFFICIENCY 002

Data: 11/12/2026. Binário inspecionado e executado: **Claude Code 2.1.345** (Linux, Cloud). Base: `research/cloud/integratio-001@794f319`, Core 0.7.0a1.

Legenda de evidência: **[T]** testado aqui com o Claude Code real · **[B]** presente no binário 2.1.345 (strings de schema/ajuda), não exercitado · **[D]** apenas documental/memória, validar localmente.

## Mecanismos e o que cada um resolve

| Mecanismo | O que faz | Evidência | Uso recomendado no Coordinator |
|---|---|---|---|
| `--tools <lista>` / `tools` do SDK | Define as ferramentas embutidas presentes. **Sem `ToolSearch` na lista, a busca de ferramentas desliga e todas as ferramentas MCP entram completas no prompt.** | [T] braços B/C/D/F: `init.tools` já lista `mcp__coord__*`, 0 chamadas ToolSearch | Missões com poucas ferramentas MCP: omitir ToolSearch. |
| `alwaysLoad: true` na entrada do servidor em `--mcp-config` | Ferramentas do servidor nunca diferidas, mesmo com ToolSearch ativo; bloqueia a inicialização até o servidor conectar. | [T] braço I: 0 ToolSearch com ToolSearch presente. Texto do schema no binário [B] | **Mecanismo principal** para o servidor do Coordinator. |
| `_meta["anthropic/alwaysLoad"]` por ferramenta | Mesma coisa, por ferramenta; `false` força diferir uma ferramenta de servidor `alwaysLoad`. | [B] + implementado em `mcp_srv.py` (`COORD_TOOL_ALWAYS_LOAD=1`), não medido isoladamente | Expor só 3–5 ferramentas quentes sempre carregadas; o resto diferido. |
| `ENABLE_TOOL_SEARCH` (`true`/`false`/`auto`/`auto:N`/`force`) | Liga/desliga a busca globalmente; `auto` só difere acima de um limiar. Desliga também por modelo/provedor. | [B] mensagens no binário | Não usar como alavanca principal: afeta todos os servidores do usuário. |
| Hook `PreToolUse` (deny / allow / ask + `permissionDecisionReason`) | Decide antes da execução; negação volta ao modelo como erro de ferramenta. | [T] braços C/F/H/I/E, testes T-H1..T-H6 | Política e recibo de pré-autorização (braço E). |
| Hook `PreToolUse` `updatedInput` | Reescreve a entrada da ferramenta nativa mantendo a ferramenta. | [T] `bench_bash.py` (Bash → `coord_exec`) | Roteamento transparente do terminal para o wrapper do Coordinator. |
| Hook `PostToolUse` `updatedToolOutput` | Substitui a saída antes de chegar ao modelo; precisa respeitar o formato de saída da ferramenta (senão é ignorado com aviso). `updatedMCPToolOutput` vale só para MCP. | [B] mensagens "does not match ... output shape" | Compactação pós-execução; **não** é mediação de autoridade (a operação já ocorreu). |
| `--strict-mcp-config`, `--setting-sources`, `--disable-slash-commands` | Isolam a sessão de plugins/conectores do usuário. | [T] init com 4 ferramentas; prompt base caiu de ~58 mil para ~24 mil tokens | Benchmark e sessões de missão controladas. |
| `--append-system-prompt` | Instrução inicial. | [T] braços B/G | Uma linha basta; não substitui disponibilidade. |
| Plugins / Skills | Distribuem MCP, hooks e instruções. Skill é texto sob demanda. | [D] (o plugin `plugins/claude-code` atual só tem skill) | Empacotar MCP `alwaysLoad` + hooks num plugin do Coordinator. |
| Agent SDK (`tools`, `allowedTools`, `mcpServers`, `canUseTool`, hooks programáticos) | Mesmo motor do CLI; `canUseTool` decide permissão em processo. | [D] — o SDK não está instalado aqui; o CLI headless usado é o mesmo motor | Harness local: hooks em processo eliminam o custo de ~30 ms por chamada do hook de comando. |
| `--bare` | Modo mínimo. Exige `ANTHROPIC_API_KEY`; OAuth não é lido. | [B] ajuda do CLI | Não disponível em sessões OAuth (Cloud/assinatura). |

## Configuração concreta recomendada (0.7.0-alpha.3 experimental)

```jsonc
// mcp.json do plugin do Coordinator
{"mcpServers": {"coord": {
  "command": "ai-coordinator-mcp", "args": ["--profile", "read"],
  "alwaysLoad": true            // sem ToolSearch para as ferramentas quentes
}}}
```
```jsonc
// settings.json (hooks) — modo mediado transparente
{"hooks": {
  "PreToolUse":  [{"matcher": "Read|Grep|Glob|Bash", "hooks": [{"type": "command", "command": "ai-coordinator hook pre"}]}],
  "PostToolUse": [{"matcher": "Read|Grep|Glob|Bash", "hooks": [{"type": "command", "command": "ai-coordinator hook post"}]}]
}}
```
Regras: nunca negar uma ferramenta nativa sem que a alternativa já esteja no prompt (ver [TOOL_DISCOVERY_ANALYSIS](TOOL_DISCOVERY_ANALYSIS.md)); preferir mediar a ferramenta nativa a substituí-la ([TRANSPARENT_MEDIATION_SPEC](TRANSPARENT_MEDIATION_SPEC.md)).

## Não presumido

- Os nomes de campos acima foram confirmados em **uma** versão (2.1.345). Fixar versão no manifesto do adaptador e re-sondar (`init.tools`, contagem de ToolSearch) em cada atualização.
- Desktop/Windows: hooks de comando chamam `python3`/shell; validar intérprete e latência no Windows nativo e WSL2.
