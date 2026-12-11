# Especificação · Mediação transparente (proposta para 0.7.0-alpha.3)

## Princípio

O modelo continua usando **as ferramentas que já conhece** (Read, Grep, Glob, Bash). O Coordinator entra como autoridade **antes** (autorização + escopo + recibo) e **depois** (digest de conclusão), sem mudar o nome, o schema ou o resultado visível da ferramenta. Nenhuma ferramenta nova precisa ser descoberta e nenhuma rejeição é usada como sinal de roteamento.

MCP continua existindo para o que a ferramenta nativa **não faz bem** (busca com recibo, outline AST, leitura em lote de intervalos) e é publicado com `alwaysLoad`.

## Comparação das alternativas pedidas (A–G)

| Alt. | Descrição | Descoberta | Rejeição | Turnos extra (medido) | Cobertura de mediação | Status |
|---|---|---|---|---|---|---|
| A | MCP voluntário | ToolSearch se diferido | não | — | só o que o modelo escolher | [T] braço G |
| B | MCP + instrução | idem | não | +1 a +2 com ToolSearch (G) / ~0 sem (B) | parcial; G ainda chamou Grep nativo 3/3 | [T] B, G |
| C | MCP com seleção antecipada (`alwaysLoad` / sem ToolSearch) | **nenhuma** | não | ~0 | escolha do modelo | [T] D, I |
| D | Mediação por hooks (negar nativo) | ToolSearch se diferido | **sim** | +2 turnos, +60% tokens (H) | total para Read/Grep/Glob | [T] H (= cenário local) |
| D' | Hooks negando + MCP `alwaysLoad` | nenhuma | rara | ~0 a +1 | total | [T] F, I |
| E | Ferramentas personalizadas via SDK (`createSdkMcpServer`, `canUseTool`) | nenhuma (in-process) | não | esperado ~0 | total no harness | [D] — SDK não instalado aqui |
| F | Harness adaptativo (escolhe perfil por missão) | — | — | — | — | Desenho abaixo |
| G | **Proxy de operações compatíveis** (hook mediador sobre a ferramenta nativa) | **nenhuma** | só em violação de política | ~0 (variação do modelo) | Read/Grep/Glob/Bash: autorização+recibo; conteúdo lido pelo Claude | [T] braço E: 9/9 recibos pareados |

## Contrato do proxy (alternativa G)

```
PreToolUse(tool ∈ {Read,Grep,Glob,Bash})
  → hook (stdlib, ~32 ms) → socket Unix 0600 → daemon do Coordinator
  → Gateway.preflight()  (InvariantOracle, falha fechada)
  → ToolBroker.execute(token, "native_access", {kind, path|command|pattern})
        ├─ escopo: _resolve_workspace_file / contenção do workspace
        ├─ política Bash: argv0 em allowlist + padrões proibidos
        └─ auditoria SQLite: allowed → completed | error
  ← allow  : hook sai sem decisão (fluxo normal de permissões continua) e grava correlação por tool_use_id
  ← deny   : permissionDecision=deny + motivo da política (o modelo vê a razão real, não "use outra ferramenta")
  ← falha  : deny "fail-closed" (COORD_FAIL=closed, padrão) ou passa sem recibo (open, explícito)
PostToolUse(mesmas ferramentas)
  → {op:post, correlation, sha256(tool_response), bytes, sha256(tool_input)}
  → evento JSONL pareado com a correlação do Broker
```

Verificação: um recibo é válido quando a correlação tem `allowed, completed` no SQLite do Broker **e** um `post` com a mesma correlação no JSONL. `pre` sem `post` = operação **indeterminada** (crash/timeout entre os dois), nunca sucesso.

## Bash: reescrita compatível (`updatedInput`)

`bash_rewrite_hook.py` troca `command` por `python3 coord_exec.py -- bash -c '<original>'`. O modelo continua chamando Bash; o código de saída é preservado; stderr é mantido; stdout repetitivo é colapsado e o log integral fica em disco com sha256. Resultado real em [EXPERIMENTAL_RESULTS](EXPERIMENTAL_RESULTS.md).

Limites honestos:
- **Não é contenção.** O comando reescrito roda com os mesmos privilégios. O modo controlado continua exigindo backend de SO (Landlock/bwrap/AppContainer), que segue recusado no Cloud.
- A política `argv0` é fraca contra `bash -c`, `env`, `xargs`, substituição de comando etc. Para decisão de autoridade, adotar parsing estrito estilo argv‑prefix (o ARTEX só casa comandos simples, sem pipes/subshell/wrappers) e tratar o resto como `ask`/negação.
- Comandos com heredoc, background ou já embrulhados não são reescritos (passam pelo pré-hook de política normalmente).

## Operações que não podem ser mediadas de forma transparente

| Operação | Motivo | Tratamento |
|---|---|---|
| Conteúdo lido por Read nativo | Quem lê é o processo do Claude; o Broker só autoriza e recebe o digest | Recibo de autorização + digest de conclusão; leitura com conteúdo pelo Broker só via MCP |
| Efeitos de Bash fora do workspace | Sem isolamento de SO | Política + recibo; "controlado" continua bloqueado |
| Subagentes e `Task` | Hooks valem para ferramentas do subagente na mesma sessão, mas a identidade do executor é a do Claude | Registrar `agent_id` do evento do hook; validar localmente [D] |
| Ferramentas de outros MCPs do usuário | Fora do matcher | Fora do perímetro declarado; registrar como `unmediated` |
| Edit/Write | Política existe (`allow_mutation=False` nega) mas sem Resource Ledger pré/pós ainda | Próximo passo: `record_intent` no pre, `confirm_applied(post_hash)` no post |

## Harness adaptativo (alternativa F)

Perfil escolhido pelo Coordinator **antes** de iniciar a sessão, nunca durante:

| Perfil | Quando | Config |
|---|---|---|
| `native` | tarefa curta, sem exigência de auditoria | sem MCP, sem hooks |
| `transparent` (padrão recomendado) | auditoria obrigatória | hooks pre/post + MCP `alwaysLoad` com 3 ferramentas |
| `mediated-strict` | política exige conteúdo pelo Broker | Read/Grep/Glob **removidos de `--tools`** (não negados) + MCP `alwaysLoad` |
| `controlled` | só com backend de SO demonstrado | idem + sandbox; hoje indisponível |

A diferença decisiva para o cenário local: em `mediated-strict` a ferramenta nativa **não existe** no prompt — o modelo não a tenta, não é negado e não precisa procurar alternativa (braço D: 3 turnos, −30% tokens vs nativo).
