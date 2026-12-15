# Protocolos do reteste CP-004

- VA-05. 32 ensaios físicos, 2.048/8.192 eventos, quatro repetições, um/quatro escritores e lotes 1/16. Um leitor amostra progresso em eventos de commit. Sem writer lock aplicativo entre conexões SQLite concorrentes. Cada ocorrência terminal sempre commit próprio. Exigir contagem integral, monotonia sob observação e integridade. Medir p99 da fila saturada, rejeições e pressão de WAL.
- GV-06. Auditoria retrospectiva pré-especificada do CP-003. Estimar IC bootstrap 95% de diferenças medianas pareadas por semente, 2.000 reamostragens, manter a mesma unidade e não interpretar CI de simulador como generalização do produto. Sem escolha pós-hoc de seeds.
- PR-03. Checar efeitos e formato de API, CLI e MCP em código/fixture. Testar comportamento de retomada de banco local com estado de revisão sintético. Escopo Linux/public alpha.2. Nenhum teste de reprodução para a falha nativa Windows.
