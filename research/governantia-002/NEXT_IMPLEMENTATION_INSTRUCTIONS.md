# Próximos passos de implementação (GOVERNANTIA 002)

Proposta para quem implementar, depois de revisão humana. Nada aqui autoriza mexer na main, no runtime operacional, no MCP ou nos percentuais oficiais.

1. **Medir antes:** numa máquina Windows do Maxx, com aprovação dele, rodar 1, 2, 3 e 4 sessões locais simultâneas (Claude Code, Codex) em tarefas pequenas e grandes, medindo CPU, memória e tempo de parede. Objetivo: confirmar ou corrigir os pesos 1/2 e a capacidade usada aqui. Critério: se a lentidão com 2 tarefas grandes for menor que 20%, a trava de CPU perde quase todo o valor e deve ficar desligada.
2. **Trava de CPU local:** antes de despachar para agente local, somar os pesos das tarefas locais em curso; se a nova tarefa passar da capacidade, esperar ou mandar para a nuvem. Se a CPU estiver vazia, despachar sempre (evita travar a fila).
3. **Calibração:** guardar por projeto a média móvel (peso 0,3) de real/estimado e multiplicar a previsão por ela. Registrar no ledger.
4. **Prazos impossíveis e parte justa:** prazo menor que 2× o trabalho calibrado + 60 vira esse mínimo; projeto acima do dobro da sua parte justa de uso recebe penalidade no prazo. Registrar cada ajuste como evento auditável; incerteza acima de 20% vai para revisão humana, como nas outras pesquisas.
5. **Orçamento por agente:** manter como limite rígido (não começar o que não cabe; interromper antes de estourar). Não implementar ritmo de gasto.
6. **Rollback:** bandeira `scheduler=edf_a05` volta ao comportamento da DISTRIBUTIO 001. Nenhum dado novo precisa ser migrado.
7. **Testes mínimos:** os 5 de `tests/test_governantia_002.py`, mais um que confirme que nenhuma tarefa fica parada para sempre com a trava de CPU ligada.
