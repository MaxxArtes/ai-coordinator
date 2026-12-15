# Eficiência computacional · VA-01

SQLite temporário, WAL e synchronous FULL. O grupo trata somente telemetria; cada evento terminal continua tendo transação própria. 36 medições em processos separados. Medianas de quatro execuções no Linux para 8.192 registros:

| Tamanho do lote | Tempo total (ms) | CPU (ms) | p50 / p95 / p99 da idade até commit (ms) | Pico individual (KiB) |
|---:|---:|---:|---:|---:|
| 1 | 110,393 | 110,397 | 0,0058 / 0,0109 / 0,1122 | 15.232 |
| 8 | 31,954 | 31,955 | 0,0114 / 0,0646 / 0,2429 | 15.232 |
| 32 | 21,855 | 21,829 | 0,0337 / 0,1572 / 0,6341 | 15.232 |

Lote de 32 completou o processamento ~5,05× mais rápido, mas sua cauda mediana subiu de 0,112 para 0,634 ms. A idade mede inserção→commit no produtor imediato; não contempla tempo para um lote encher sob tráfego esparso. Integridade e contagens ao fechar passaram. Não há afirmação sobre durabilidade de alimentação, concorrência real, standby do app ou RSS agregado. Guardar telemetria agrupada somente se tempo limite de flush e persistência crítica forem mantidos, medir sob concorrência sustentada antes de alterar repos.

INTEGRATIO CP-002 já testou leitura agrupada. EXPLORATIO CP-003 encontrou índice local melhor que subprocessos nas cargas ensaiadas. Os ativos devem ser medidos por rota: diferença CPU, bytes, turnos e qualidade. Não houve evidência nova que justifique portar o Core para Rust/Go. Suítes na máquina local devem reproduzir contexto de p99 da FIRMITAS separadamente.

VA-03 adiciona 12 execuções físicas. Com leitor segurando snapshot, o pico mediano de WAL cresceu de 156.592 para 1.203.072 bytes (~7,68×); a mediana de p99 por commit foi de 0,216 para 0,230 ms. No checkpoint passivo típico final, 292 frames com dois transferidos, frente a 36/36 sem leitor. Soltar o leitor permitiu truncamento e os 4.096 registros permaneceram íntegros. Monitorar idade do leitor, frames e tamanho de WAL no piloto. Extrapolar perda em disco ou congestionamento multimeios exige ensaio específico.

## Atualização CP-004

VA-05 comparou 1/4 escritores com a mesma política terminal. Lote 16 com 1 escritor teve 16,3 ms de mediana em 8.192 eventos contra 42,3 ms com 4, neste replay. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-005

VA-06 revela troca entre p99 de fluxo esparso, CPU e WAL sob leitor longo; p99 terminal deve ser gate separado. Lote adaptativo geral reprovado nessa regra de promoção. [Evidências](CP005_RESULTS.md)
