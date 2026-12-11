# Reteste na alpha.2

A branch externa feature/core-evolution-001 avançou durante a sessão para 8161b5b32bc7b64783638b7c10ddb750b69dbe6a, versão 0.7.0a2, árvore 477780f7d672c48719417c7d611e53e1e044650d. O reteste usou checkout destacado e a referência experimental original permanece pinada para reproduzir a rodada anterior.

A suíte dirigida de produto no Linux retornou 23 testes aprovados e dois ignorados vinculados a MCP. O probe da ponte chamou diretamente o BridgeRuntime com observador de identidade Python da fixture e ToolBroker real. Não chamou Claude. Criou duas leituras reais, quatro eventos no Broker e provocou a perda da conclusão na ponte após o resultado do Broker estar registrado. A operação foi reconhecida como completed_unacknowledged. Repetir a mesma operation_key devolveu metadados tanto após conclusão normal quanto após perda de ACK. As repetições não produziram novas leituras nem devolveram o payload. Os dois resumos de resultado da auditoria continuaram limitados a 500 caracteres e o recibo de conclusão não inclui digest de conteúdo destinado a reuso.

Os 80 casos da fixture de recibos repetidos na alpha.2 conservaram suas decisões. A auditoria antiga rejeitou 2.048 e 16.384 bytes, e o adaptador experimental com digest completo validou os quatro tamanhos. Assim, reaproveitar o mecanismo já existente de reconciliação e de idempotência por operação. O incremento ainda necessário para memória coletiva é prova completa de conteúdo + referência ao resultado recuperável + revalidação explícita da autorização do novo destinatário. Não equiparar concluir execução anterior a poder redistribuir seu resultado.

[Commit de referência do produto](https://github.com/MaxxArtes/ai-coordinator/commit/8161b5b32bc7b64783638b7c10ddb750b69dbe6a)
