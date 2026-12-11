# Eficiência

O wrapper local mostrou duas linhas de resumo para 400 linhas armazenadas em log, com código de saída preservado. Essa medição cobre volume de saída.

No Core, o ToolBroker passou a limitar leitura/listagem durante a operação e ganhou leitura por intervalo e mapa de símbolos Python. A captura existente de stdout/stderr foi reaproveitada com limites por bytes UTF-8 na memória e em disco. `ToolBroker.execute_read_batch` agrupa até oito leituras ou listagens e interrompe a sequência na primeira falha, mantendo os resultados anteriores e a trilha de auditoria individual.

Experimentos a seguir: medir o mesmo fluxo com leituras integrais e tipadas, registrar custo por tarefa correta e verificar qualidade de diagnóstico. AST, batching e cache entram como grupos independentes. As métricas devem distinguir estimativa, contagem observável e dado indisponível.
