# Publicação atômica · retomada após saída abrupta

Em 96 execuções de subprocesso próprio, quatro pontos de término foram comparados com 12 repetições por política. Na interrupção entre gravar prova e descoberta, os commits separados deixaram 12 provas sem descoberta visível; a transação única deixou zero. Não houve descoberta visível sem prova em qualquer braço. Em todos os 24 casos de perda de ACK após commit, a abertura somente para leitura reconciliou resultado e evidência e evitou novo despacho. Após falha antes de concluir, o reinício idempotente produziu exatamente uma prova e uma descoberta.

A transação única remove a ambiguidade de publicação parcial do par, embora os dois desenhos tenham negado reuso parcial quando a consulta exigia ambas as linhas. O resultado é SQLite local em WAL com synchronous FULL e encerramento abrupto do subprocesso. Não valida durabilidade após perda de energia, filesystem remoto, concorrência entre máquinas, nem a fusão das bases existentes do ToolBroker e Ledger.

Recomendação: modelar no Core envelope de resultado, associação e marca de conclusão numa transação, ou usar outbox e reconciliação explícita quando fronteiras não compartilharem o mesmo banco.
