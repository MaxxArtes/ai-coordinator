# Contrato canônico de operações · proposta v1

## Envelope e autoridade

Cliente negocia versão de protocolo/contrato e solicita capacidades em sessão autenticável. O Core resolve o principal autenticado e os escopos de projeto/tarefa mediante contexto local ou concessão delegada. A identidade do campo enviado pelo cliente não é credencial. O Coordinator gerencia auditoria, revisão, reservas, executor e epoch. Servidor MCP interno delega ao Core. A ponte UNIVERSALIS independente pode anunciar modo sem Coordinator e seu próprio escopo, sem anunciar capacidades do Core ou compartilhar autoridade de sessão. Compatibilidade de protocolo não equivale a autorização.

Toda resposta tipada inclui ID de solicitação. Com efeito, registrar ID da operação, revisão, recibo e estado persistido quando conhecido. Versão maior incompatível bloqueia efeitos antes da execução. Versão menor só usa capacidade anunciada e compatível. Sessão perdida exige renegociação e verificação do desfecho de efeito antes de qualquer retry. A composição deve manter o mecanismo de controle/verificação da versão alvo.

| Operação proposta | Entrada mínima | Autoridade e efeito esperado | Resultado e erros principais |
|---|---|---|---|
| capability.describe | versão mínima/máxima | Consultar capacidades. Exibir limitações da sessão sem conferir efeito | versão, build ID, schema, operações presentes; CONTRACT_UNSUPPORTED |
| route.list | escopo autorizado | Ler configuração, sem prova de execução ou refresh | catálogo; DENIED, UNAVAILABLE |
| task.get | task ID e escopo | Consulta sem efeito de reconciliação no task já inicializado | snapshot, revisão, execuções; TASK_UNAVAILABLE |
| task.create | projeto, objetivo, chave de idempotência | Core autoriza e cria, associa ID próprio | task ID, revisão, recibo; VALIDATION, CONFLICT |
| checkpoint.put | task ID, expected_revision, patch, idempotência | Core valida campos e realiza atualização condicional | revisão nova, recibo; REVISION_CONFLICT |
| execution.start | task, categoria, revisão e intenção | Core governa reserva, orçamento, revisão humana e operador habilitado | run, reserva, recibo; DENIED, LIMIT, INDETERMINATE |
| execution.cancel | task ID, run ID, revisão esperada | Vincular task/run, pedir cancelamento. Encerramento exige evidência própria | CANCEL_REQUESTED ou terminal comprovado; CONFLICT |
| execution.reconcile | task ID, conjunto ou run, revisão | Autorização de operação, reconcilia fatos existentes; não executar novas tarefas implicitamente | estado, evidência, reservas liberadas com prova |
| execution.recover | task/run, revisão e idempotência | Core avalia indeterminação e fencing. Nenhum novo efeito enquanto anterior não encerrado quando necessário | decisão, recibo; INDETERMINATE, CONFLICT |
| settings.update | configuração versionada, expected_revision | Alteração autorizada e validada, registro e rollback | revisão nova, erros de valor e conflito |

Os nomes acima são contrato proposto. No produto público a CLI resume invoca reconciliação; API resume e MCP resume_task consultam no cenário testado. A fachada deve manter consulta e reconciliação como capacidades distintas, preservar compatibilidade legada e anunciar diferenças. Inicializar Coordinator pode executar setup/migração. A garantia de consulta sem efeitos de tarefa não equivale a abertura read-only do banco.

Mapeamento desejado: CLI por operação/subcomando; Python via fachada vinculada ao Core; MCP por ferramentas e versão do próprio transporte; Desk/Web/SDKs consomem adaptadores com os mesmos IDs e estados. Nenhum módulo mantém um Ledger ou concessões paralelos. [MCP Lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle).

## Atualização CP-006

M20 mostrou que task.get pode ser servido por abertura somente leitura que reaproveita Store.task e Store.runs, com resultado idêntico ao da API e sem esperar escritor. Propõe-se ainda uma operação identity, sem efeito, com versão, payload publicado, digest de contrato e assinatura de schema (M16). describe deve listar as ferramentas MCP que só existem com a ponte ativa (M17). [M20](data/query.json)
