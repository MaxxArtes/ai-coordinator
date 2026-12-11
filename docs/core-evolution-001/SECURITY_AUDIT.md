# Segurança do Core

- O ToolBroker preserva HMAC, expiração, revogação, escopo e consumo atômico no SQLite. O token exige vínculo entre identificador e payload autenticado. A ausência de registro persistente exige reemissão.
- A reconciliação distingue erro de consulta de ausência de processo e mantém execuções indeterminadas no estado `identity_unknown`. A inspeção local não termina processos com identidade desconhecida.
- Leituras de arquivo e diretório passam pelos limites na origem e pelas verificações do workspace e do diretório privado. A confirmação de vínculo forte com o objeto aberto segue como frente de auditoria separada.
- O mediador privilegiado do laboratório permanece isolado. Não houve execução privilegiada nesta validação.

## Ponte experimental (0.7.0-alpha.2)

A ponte não cria autorização paralela. Cada etapa continua autorizada e auditada pelo `ToolBroker.execute`. A ponte acrescenta controles de ciclo de vida antes do Broker:

| Controle | Implementação | Teste |
|---|---|---|
| Autoridade de emissão | `bridge open` exige a revisão atual da tarefa, finalidade, tipo de executor esperado, ferramentas, TTL e orçamento. Workers (`AI_COORDINATOR_ROLE=worker`) são recusados | G01 |
| Segredo fora do modelo | Nenhum token é devolvido por `open`, `status` ou pelo MCP. A capability do Broker fica só na memória do processo servidor | G01 |
| Identidade do executor | Processo agente ancestral mais próximo, observado pela tabela de processos do SO, com PID e horário de criação. A cadeia para quando o pai é mais novo que o filho (PID reutilizado) | G01, G09, execução real |
| Identidade indeterminada | Sem horário de criação verificável não há vínculo nem capability | G09 |
| Executor encerrado | A cada chamada, o `is_running` do Core confere horário de criação e estado de término. O Oracle recebe evidência só quando o executor vinculado segue vivo | G09 |
| Troca de executor | Sessão vinculada recusa outro processo, mesmo do tipo esperado | G09 |
| Reinício do servidor | Cada vínculo MCP incrementa a época e revoga a capability anterior. A instância antiga recebe `epoch_fenced` | G08 |
| Revogação e expiração | `bridge revoke` revoga a sessão e a capability do servidor. Sessões expiradas recusam vínculo e chamadas | G08 |
| Orçamento | Débito atômico por etapa em SQLite, antes do despacho | G07 |
| Reexecução | `operation_key` devolve o recibo gravado e não chama o Broker de novo. A mesma chave com outros parâmetros é recusada | G10 |
| Perda de confirmação | Os identificadores de correlação são gravados antes do despacho. `bridge reconcile` decide entre concluída sem confirmação, não iniciada e indeterminada consultando o audit, sem reexecutar | G10 |
| Lote | Autorização e recibo por etapa, limite agregado de bytes com retenção do conteúdo excedente, prazo entre etapas, parada no primeiro erro | G05, G06, G14 |

### Achado corrigido durante o gate

A primeira versão conferia só o horário de criação do executor. No Windows, um processo encerrado continua respondendo a `GetProcessTimes` enquanto houver um handle aberto para ele. O teste G09 de executor encerrado falhou: a leitura passou com o executor morto. A ponte passou a usar o `is_running` do Core, que também consulta o estado de término.

### Achados do adaptador Claude Code

- Hooks `PreToolUse` falham abertos por padrão. Com o binário 2.1.322, crash com código 1 e timeout deixaram o `Read` executar. Com `onFailure: "block"`, as duas falhas bloquearam. Todo hook de mediação obrigatória precisa de `onFailure: "block"` e de saída 2 em exceções.
- Um intérprete que sai com código 2, como o Python diante de um script ausente, bloqueia a ferramenta. Esse bloqueio acidental não deve ser contado como política.
- O modelo pode abrir sessões para si mesmo pela CLI se o terminal permitir. O guia do adaptador inclui regras `deny` para `bridge open` em Bash e PowerShell.
- O modo mediado cobre `Read`, `Grep` e `Glob`. Terminal continua sendo desvio. Nenhuma cobertura obrigatória é declarada.

### Limites atuais

- O identificador de sessão não é segredo. A proteção contra uso indevido vem do vínculo ao processo executor. Um processo do mesmo usuário pode ler o SQLite do Coordinator; isso está fora do modelo de ameaça desta etapa.
- O Oracle verifica a evidência que a própria ponte produz sobre o executor. Ele fixa a decisão à tarefa, revisão e operação, mas não atesta isolamento do SO.
- Subagentes do mesmo processo `claude` compartilham o vínculo.
- O `bridge_operations` e o audit do Broker ficam no mesmo SQLite, mas em commits separados. A reconciliação cobre a janela entre eles.
