# Registro de experimentos

| ID | Tipo | Rodadas / repetições | Resultado e limite |
|---|---|---:|---|
| GV-01 | virtual | 800 | Zero violações auditadas. Predição ruim degradou vazão. |
| GV-03 | holdout virtual | 640 | Zero violações; idade/envelope perdeu para FIFO na meta conjunta. |
| GV-02 | virtual | 576 | Benefício de adaptação sob heterogeneidade, sem homologação remota. |
| VA-01 | físico, Linux | 36 | SQLite agrupado mais rápido, p99 maior. |
| VA-02 | sintético, bytes | 96 | Referência íntegra com recuperação amostral; tokens desconhecidos. |
| HU-01 | virtual | 384 | Menos sinais, todas as aprovações intactas; experiência não medida. |
| SE-01 | fixture SQLite | 7 | Uma permissão e seis recusas conforme escopo e prova. |
| CORE-R1 | suíte dirigida a2 pública | 59 aprovados, 3 skips | Testes de Predictor, Oracle/Ledger, ponte; MCP opcional indisponível. |

Total de 2.400 rodadas virtuais de governança, distribuição e fluxo humano. A massa de métricas vem de sementes fixas e braço pareado. SQLite, bytes, fixtures e suíte são contagens independentes. A fonte dos números, scripts, protocolos e resultados negativos são parte do pacote. As operações e aprovações foram sintéticas e o estudo não consumiu tokens de provedores.

VA-03: 12 ensaios físicos adicionais de leitor SQLite, validando 4.096 registros em cada condição. Crescimento WAL de 7,68× com snapshot longo, sem evidência de perda. [Resultados](COMPUTATIONAL_EFFICIENCY_REPORT.md)

RG-R1: 8 testes aprovados e 1 ignorado em 1d170c5b, ramo de Resource Governor. O caso ignorado exige Win32. Não agregar os testes ao denominador de estabilidade do painel.

GV-04: oito composições físicas do Core alpha.2. Mudança da recomendação preditiva, mesmos seis bloqueios exigidos e dois avanços de revisão quando aptos. As fixtures não executam workers.

## Atualização CP-004

CP-003/004 adicionam 3.840 rodadas simuladas e 236 ensaios locais, mais um smoke de empacotamento. A primeira asserção de paridade integral falhou e está documentada em PR-03. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-005

CP-005 acrescentou 3.456 rodadas sintéticas e 128 ensaios físicos, todos disponíveis com script e protocolo. Duas simulações reproduzidas byte a byte. [Evidências](CP005_RESULTS.md)

## Atualização CP-006

CP-006 acrescenta 1.728 rodadas virtuais distribuídas, seis testes de contabilidade de tokens e um de rastro, e empacotamento público em sandbox. São 20 testes aprovados na suíte combinada. [Evidências](CP006_RESULTS.md)
