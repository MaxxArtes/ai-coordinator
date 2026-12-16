# Próximos passos de implementação (INTELLIGENTIA 004)

Nada aqui autoriza mudar a main, o runtime operacional, o MCP ou os percentuais oficiais. É proposta para quem implementar, depois de revisão humana.

1. **Memória por faixa.** Gravar para cada fato `valor`, `range_hash` (sha256 das linhas da definição atual), `file_sha` (auditoria), `verified`, `writer`, `fencing_token`. Servir só se houver exatamente um valor verificado com `range_hash` igual ao atual; senão, ler a faixa. Escrita não verificada fica na trilha de auditoria e nunca é servida.
2. **Montagem por faixas.** Substituir o mapa completo por faixas exatas com 2 linhas de margem, mescladas por arquivo, até um orçamento de bytes; o que não couber vira ponteiro `nome arquivo:a-b`. Começar com 2.048 bytes por tarefa.
3. **Conflito e fallback.** Dois valores verificados diferentes para a mesma faixa: recusar a memória, ler a faixa, registrar o conflito no ledger. Oráculo indisponível ou arquivo ilegível: ler a faixa (fail-closed para leitura, nunca servir memória).
4. **Medição real antes de virar padrão.** Rodar o harness com um modelo real numa máquina do Maxx, com aprovação dele, medindo tokens reais de entrada, número de chamadas de leitura e acerto da tarefa, contra o braço seletivo da 003. Critério de aceite: tokens reais pelo menos 30% menores, acerto igual, zero valor velho servido.
5. **Rollback.** Bandeira `context_mode=selective_003` volta ao comportamento atual; a memória por faixa pode ser desligada sem migração, porque o `file_sha` continua gravado.
6. **Testes que devem existir na implementação:** os 4 de `tests/test_intelligentia_004.py` (edição cosmética, edição de valor, conflito e escrita não verificada, orçamento nunca excedido) mais um teste com duas sessões concorrentes gravando a mesma faixa.
