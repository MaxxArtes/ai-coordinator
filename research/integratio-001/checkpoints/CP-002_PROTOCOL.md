# INTEG-L2 · protocolo de agrupamento

Comparar a mesma lista de seis intervalos em seis chamadas MCP individuais e em uma chamada MCP read_batch. Doze pares em uma conexão, com ordem invertida a cada par. Tamanho de payload é JSON reserializado no cliente, sem transporte. Hipótese: pelo menos 20% de redução na mediana de latência e preservação de 100% dos resultados e recibos por passo. Registrar redução por par, payload, número de chamadas e recibos. Protocolo usa apenas leitura e mede ambiente local; sem tokens e sem pressão real de concorrência.
