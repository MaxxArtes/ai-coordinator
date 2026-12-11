# Segurança e compatibilidade

| Tema | Evidência | Achado | Limite |
|---|---|---|---|
| Hook com falha fechada | [T] T-H4: socket ausente → `deny` "fail-closed" | Padrão seguro | Uma indisponibilidade do daemon bloqueia toda leitura nativa: precisa de supervisão e mensagem clara |
| Hook com falha aberta | [T] T-H5: só com `COORD_FAIL=open` explícito; não grava recibo | Fica visível como `unmediated`/ausência de recibo | Nunca padrão em modo mediado |
| Timeout / mediador travado | [T] T-H6: daemon aceita e não responde → negação em < 3 s (`COORD_TIMEOUT=0.5`) | Falha fechada limitada no tempo | O timeout do próprio hook no Claude Code também precisa ser fixado no settings [D] |
| Crash entre pre e post | [T] desenho: `pre` sem `post` = indeterminado | O verificador nunca promove a sucesso | Reconciliação com Resource Ledger para Edit/Write ainda não implementada |
| Oracle | [T] T-G3: sem evidência → nenhuma execução | Preservado (preflight em toda chamada) | Oracle de laboratório, não atesta isolamento |
| Escopo | [T] T-G2: `/etc/hostname`, `../../`, Write sem concessão, `curl`, `ls; rm -rf /` negados | Contenção de caminho do Core reutilizada (`_resolve_workspace_file`) | Política argv0 é contornável (ver abaixo) |
| Identidade do executor | Token emitido para o PID do daemon; o hook é um cliente sem identidade forte | O socket é 0600 e no mesmo usuário: qualquer processo desse usuário pode pedir autorização | Para modo controlado: SO_PEERCRED (Linux)/named pipe com SID (Windows) + vínculo ao PID do Claude (`CLAUDE_PID` no ambiente do hook) |
| `permissionDecision: allow` | Observado: a reescrita do Bash com `allow` executou mesmo onde a regra de permissão do braço nativo negou | **Um hook que diz `allow` pula a checagem de permissão do usuário** | O mediador só deve emitir `allow` se o Broker autorizou; no modo transparente o hook **não emite decisão** no caso permitido (o fluxo normal continua) |
| Processos descendentes | Não testado | Bash reescrito não muda árvore de processos | Exige backend de SO |
| Revogação / expiração | Token TTL 3600 s, `max_calls` 2000; `revoke_token` existe no Core | Revogação em voo não testada nesta frente | Testar: revogar durante a sessão → próximo pre nega |
| Integridade dos recibos | SQLite (Broker) + JSONL (eventos) sem commit atômico conjunto | Igual à INTEGRATIO 001 | Mover `post` para tabela do mesmo SQLite |
| Saída não confiável | Não implementado | Resultados MCP vão ao modelo como texto | Adotar fronteira com nonce (padrão ARTEX `UNTRUSTED_BOUNDARY`) no adaptador |
| Windows / WSL2 / macOS | Não testado | Unix socket não é portátil para Windows nativo; hook depende de `python3` | Windows: named pipe com ACL; medir latência do hook (python cold start no Windows costuma ser maior) |

Modo **controlado** não é declarado em nenhum resultado desta frente: não houve contenção de SO demonstrada.

## Política Bash: por que não é autoridade

`argv0 ∈ allowlist` aceita `find . -exec rm {} \;`, `sed -i`, `python3 -c '...'`, `git push`. É suficiente como filtro de ruído e recibo, não como limite de segurança. Para autoridade: parser estrito (comando simples, sem `;|&$()` ` `` ` redirecionamentos ou wrappers), regras argv-prefix de 1–8 tokens, e `ask` para o restante.
