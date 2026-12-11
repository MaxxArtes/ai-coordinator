# Limitações conhecidas

- Listagem truncada ordena somente o lote coletado. A API ainda não oferece paginação com cursor.
- Leitura por linhas usa limites de varredura e resposta. Intervalos além do orçamento podem retornar um resultado truncado.
- Os cenários de WPS-02 usam relógio e revisão simulados. Ganho para missões menores tem custo de vazão observado.
- Métricas nativas de tokens variam por adaptador. Ainda não há benchmark do ganho de tokens da candidata.
- O Desktop está fora do escopo da missão. Testes de compatibilidade de seus contratos permanecem na suíte quando aplicáveis.

## Ponte 0.7.0-alpha.2

- Só leitura. Terminal, escrita e consulta do vault ainda não passam pela ponte.
- Cobertura cooperativa observada: 0 de 3 leituras do Claude Code real foram pela ponte. Sem hook, a ponte não muda o comportamento do agente.
- No modo mediado, o terminal (`cat`, `type`, `Get-Content`) continua fora da ponte. O modo controlado depende de isolamento do SO, indisponível no Windows nativo pelo Claude Code.
- Na pergunta de prova, o modo mediado custou mais que o nativo: 5 turnos contra 2 a 3, e cerca de 120 mil tokens contra 45 a 67 mil, na maior parte lidos do cache. Não há evidência de economia de tokens.
- As ferramentas MCP chegam ao Claude Code como diferidas e exigem `ToolSearch` antes do primeiro uso.
- Codex 0.175.0 e OpenCode 2.5.1 estão instalados, mas não foram homologados com a ponte. A observação do executor reconhece os processos `codex` e `opencode`, sem teste real.
- Os testes do gate usam um executor substituto para identidade. A observação real pelo SO foi exercitada apenas com o Claude Code no Windows.
- Linux e macOS: a tabela de processos usa `/proc` e `ps`, sem execução nesta etapa.
