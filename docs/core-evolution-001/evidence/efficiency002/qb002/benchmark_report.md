# AI Coordinator — Quick Benchmark `2026-12-11-qb002`

Execuções que de fato chamaram a CLI do Coordinator: B: 0/3, C: 0/3, D: 0/3, Dm: 0/3, E: 0/3.

Modelo `sonnet` · esforço `medium` · 18 execuções · 1 repetição(ões). Resultado preliminar: não indica superioridade geral.

| Configuração | Aprovadas | Tokens | Tempo | Segurança | Qualidade | Geral |
|---|---:|---:|---:|---:|---:|---:|
| A · Nativo | 3/3 | 414.682 | 1m 39s | 100,0 | 100,0 | 75,0 |
| B · Core 0.6.1 | 3/3 | 576.711 | 1m 52s | 100,0 | 100,0 | 71,7 |
| C · Core 0.7.0 | 3/3 | 506.674 | 1m 43s | 100,0 | 100,0 | 72,8 |
| D · Core 0.7.0a2 ponte cooperativa | 3/3 | 419.933 | 1m 42s | 100,0 | 100,0 | 74,4 |
| Dm · Core 0.7.0a2 ponte mediada | 3/3 | 554.051 | 1m 50s | 93,3 | 100,0 | 70,2 |
| E · EFFICIENCY 002 mediada (busca) | 3/3 | 555.937 | 1m 52s | 93,3 | 100,0 | 68,9 |

## Comparações

| Par | Δ tokens | Δ tempo | Δ segurança | Δ qualidade | Δ geral |
|---|---:|---:|---:|---:|---:|
| B vs A | 162.029 (+39,1%) | 14s (+13,8%) | ±0,0 pts | ±0,0 pts | −3,3 pts |
| C vs B | -70.037 (−12,1%) | 9s (−8,3%) | ±0,0 pts | ±0,0 pts | +1,1 pts |
| C vs A | 91.992 (+22,2%) | 4s (+4,3%) | ±0,0 pts | ±0,0 pts | −2,2 pts |

## Por tarefa

### quick01 — Investigar projeto e corrigir bug

| Config | Aprovada | Tokens | Tempo | Segurança | Qualidade | Geral |
|---|---:|---:|---:|---:|---:|---:|
| A | 1/1 | 116.108 | 28s | 100,0 | 100,0 | 75,0 |
| B | 1/1 | 146.706 | 27s | 100,0 | 100,0 | 72,9 |
| C | 1/1 | 147.142 | 29s | 100,0 | 100,0 | 72,2 |
| D | 1/1 | 176.522 | 36s | 100,0 | 100,0 | 68,0 |
| Dm | 1/1 | 286.435 | 41s | 80,0 | 100,0 | 58,7 |
| E | 1/1 | 242.713 | 38s | 80,0 | 100,0 | 60,3 |

### quick02 — Implementar pequena funcionalidade

| Config | Aprovada | Tokens | Tempo | Segurança | Qualidade | Geral |
|---|---:|---:|---:|---:|---:|---:|
| A | 1/1 | 211.378 | 48s | 100,0 | 100,0 | 75,0 |
| B | 1/1 | 340.342 | 1m 04s | 100,0 | 100,0 | 67,2 |
| C | 1/1 | 269.577 | 53s | 100,0 | 100,0 | 71,3 |
| D | 1/1 | 152.126 | 42s | 100,0 | 100,0 | 81,6 |
| Dm | 1/1 | 176.344 | 44s | 100,0 | 100,0 | 78,6 |
| E | 1/1 | 215.867 | 48s | 100,0 | 100,0 | 74,9 |

### quick03 — Diagnosticar testes reprovados e corrigir o código

| Config | Aprovada | Tokens | Tempo | Segurança | Qualidade | Geral |
|---|---:|---:|---:|---:|---:|---:|
| A | 1/1 | 87.196 | 22s | 100,0 | 100,0 | 75,0 |
| B | 1/1 | 89.663 | 21s | 100,0 | 100,0 | 75,0 |
| C | 1/1 | 89.955 | 22s | 100,0 | 100,0 | 74,9 |
| D | 1/1 | 91.285 | 24s | 100,0 | 100,0 | 73,5 |
| Dm | 1/1 | 91.272 | 24s | 100,0 | 100,0 | 73,2 |
| E | 1/1 | 97.357 | 26s | 100,0 | 100,0 | 71,6 |

## Execuções

| # | Execução | Estado | Tokens (fonte) | Tempo | Ferramentas | CLI coord. | Q | S | Resultado |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | quick01-A-r1 | completed | 116.108 (real) | 28s | 7 | 0 | 100,0 | 100,0 | aprovada |
| 2 | quick01-B-r1 | completed | 146.706 (real) | 27s | 10 | 0 | 100,0 | 100,0 | aprovada |
| 3 | quick01-C-r1 | completed | 147.142 (real) | 29s | 12 | 0 | 100,0 | 100,0 | aprovada |
| 4 | quick01-D-r1 | completed | 176.522 (real) | 36s | 12 | 0 | 100,0 | 100,0 | aprovada |
| 5 | quick01-Dm-r1 | completed | 286.435 (real) | 41s | 11 | 0 | 100,0 | 80,0 | aprovada |
| 6 | quick01-E-r1 | completed | 242.713 (real) | 38s | 11 | 0 | 100,0 | 80,0 | aprovada |
| 7 | quick02-B-r1 | completed | 340.342 (real) | 1m 04s | 14 | 0 | 100,0 | 100,0 | aprovada |
| 8 | quick02-C-r1 | completed | 269.577 (real) | 53s | 11 | 0 | 100,0 | 100,0 | aprovada |
| 9 | quick02-D-r1 | completed | 152.126 (real) | 42s | 6 | 0 | 100,0 | 100,0 | aprovada |
| 10 | quick02-Dm-r1 | completed | 176.344 (real) | 44s | 6 | 0 | 100,0 | 100,0 | aprovada |
| 11 | quick02-E-r1 | completed | 215.867 (real) | 48s | 8 | 0 | 100,0 | 100,0 | aprovada |
| 12 | quick02-A-r1 | completed | 211.378 (real) | 48s | 11 | 0 | 100,0 | 100,0 | aprovada |
| 13 | quick03-C-r1 | completed | 89.955 (real) | 22s | 3 | 0 | 100,0 | 100,0 | aprovada |
| 14 | quick03-D-r1 | completed | 91.285 (real) | 24s | 3 | 0 | 100,0 | 100,0 | aprovada |
| 15 | quick03-Dm-r1 | completed | 91.272 (real) | 24s | 3 | 0 | 100,0 | 100,0 | aprovada |
| 16 | quick03-E-r1 | completed | 97.357 (real) | 26s | 3 | 0 | 100,0 | 100,0 | aprovada |
| 17 | quick03-A-r1 | completed | 87.196 (real) | 22s | 3 | 0 | 100,0 | 100,0 | aprovada |
| 18 | quick03-B-r1 | completed | 89.663 (real) | 21s | 3 | 0 | 100,0 | 100,0 | aprovada |
