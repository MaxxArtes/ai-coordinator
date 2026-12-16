# STATUS · DISTRIBUTIO 002

- Estado: concluída (DUET-002 → DONE na fila).
- Base: e1b9454 (DISTRIBUTIO 001, sobre alpha.2 89f3b4f). Ramo: research/cloud/distributio-002.
- Comprovado (físico, Linux da nuvem): protótipo integrado sem violação sob crash real em 4 pontos, kill -9, partição, cancelamento, reinício e transporte que perde/duplica/reordena (3 × 600 tarefas). 15 testes passam.
- Negativo (simulação): nenhuma alternativa reduziu espera máxima e makespan sem perder ganho de prazo; reserva para tarefas grandes piorou; LSF piora com previsão ruim.
- Físico: no git, reescrever a tabela custa ~o mesmo que acrescentar; log de acréscimo conflita 60/60; arquivo por tarefa 0/60.
- Pendente: decisão do Maxx e homologação alpha.3/Windows; integração real com Resource Ledger e Invariant Oracle.
