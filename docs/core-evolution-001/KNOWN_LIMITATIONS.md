# Limitações conhecidas

- Listagem truncada ordena somente o lote coletado. A API ainda não oferece paginação com cursor.
- Leitura por linhas usa limites de varredura e resposta. Intervalos além do orçamento podem retornar um resultado truncado.
- Os cenários de WPS-02 usam relógio e revisão simulados. Ganho para missões menores tem custo de vazão observado.
- Métricas nativas de tokens variam por adaptador. Ainda não há benchmark do ganho de tokens da candidata.
- O Desktop está fora do escopo da missão. Testes de compatibilidade de seus contratos permanecem na suíte quando aplicáveis.
