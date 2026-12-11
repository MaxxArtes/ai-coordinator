# Resultados experimentais

WPS-02 reproduzido duas vezes com Python 3.14.5. JSON idêntico após normalizar a quebra de linha do Windows, com SHA-256 `95ac507efdae806f4866f2dab31f7f559b88994228f5a331f4abdbe68f493de6`, igual ao manifesto do Work. Foram 1.152 simulações em seis políticas.

| Carga | Variação para missões menores | Variação geral |
|---|---:|---:|
| Rajada | +19,8 pp | −3,0 pp |
| Sobrecarga sustentada | +55,3 pp | −1,5 pp |
| Prazo curto | +8,1 pp | −2,2 pp |
| Esparsa | 0 pp | 0 pp |

Os valores são medianas pareadas do candidato contra FIFO de 16. [Protocolo e dados](https://github.com/MaxxArtes/ai-coordinator/blob/ed73a51921c055991f2c477faf58fa0f83fcdf88/research/continuum-001/reports/APPROVAL_FAIRNESS.md).

## Empréstimo de capacidade

`python scripts/core_evolution_wps02.py <approval_fairness.py>` compara o candidato do CP-006 com um limite emprestável. Ele reserva uma vaga por outra missão que ainda esteja sem pedidos na fila. A comparação usa 48 sementes por cenário e mantém o teto agregado.

O ganho de conclusão geral mediana foi de 0,72 pp em rajada e 0,35 pp em sobrecarga sustentada. A mediana das missões menores ficou em 0 pp de variação. Na sobrecarga, houve perda para missões menores em três pares, com mínimo de −2,27 pp. Com prazo curto, o P95 dos pedidos concluídos passou de 3 para 4 ticks. A variante permanece restrita ao laboratório.

## Leitura limitada

Em um arquivo local de 32 MiB, ambas as rotas retornaram o mesmo trecho de 64 KiB. Cinco execuções por rota, Windows/CPython 3.14.5, `tracemalloc`:

| Rota | Mediana | Pico de alocação Python |
|---|---:|---:|
| Leitura integral antes do recorte | 19,268 ms | 33.620.514 bytes |
| Leitura limitada na origem | 2,101 ms | 200.038 bytes |

A medida é local e usa um único arquivo sintético. `tracemalloc` mede alocações Python, sem estimar RAM total do processo ou tokens.

## Serialização de resultados homogêneos

`python scripts/core_evolution_serialization.py` usa `tiktoken` em um ambiente de benchmark separado. O conjunto contém 128 linhas sintéticas de mapa de símbolos, quatro campos por linha e os mesmos dados em todos os formatos.

| Formato | Bytes UTF-8 | `o200k_base` | `cl100k_base` |
|---|---:|---:|---:|
| JSON indentado | 14.508 | 5.045 | 5.045 |
| JSON compacto | 10.667 | 2.997 | 2.997 |
| JSON Lines | 10.665 | 3.123 | 3.123 |
| JSON colunar | 7.132 | 2.114 | 2.113 |
| CSV | 6.078 | 1.849 | 1.849 |
| TSV | 6.078 | 1.721 | 1.721 |

TSV usou 42,6% menos tokens que JSON compacto nesse conjunto. A comparação cobre somente o payload. Utilização real inclui mensagens, esquemas e custos específicos do provedor. O contrato JSON do MCP segue aplicável.

## Ponte 0.7.0-alpha.2

Lotes pelo servidor MCP real e pelo Broker, de 2 a 8 passos, 12 pares por tamanho e 840 etapas com recibo verificado. A mediana caiu 25,3% com 2 passos, 50,3% com 6 e 51,0% com 8. Detalhes em [INTEGRATION_GATE](INTEGRATION_GATE.md#lotes-de-2-a-8-passos).

Uso real pelo Claude Code 2.1.322 (Haiku), com a mesma pergunta e sem nomear ferramentas:

| Modo | Rodadas | Leituras pela ponte | Turnos | Tokens totais (entrada + cache + saída) | Tempo |
|---|---:|---:|---:|---:|---:|
| Cooperativo | 2 | 0 de 3 | 3 e 2 | 67.715 e 45.351 | 11,4 s e 8,9 s |
| Mediado (`Read`/`Grep`/`Glob` negados) | 2 | 2 e 2, com recibo | 5 e 5 | 120.978 e 119.533 | 21,2 s e 19,4 s |

As duas configurações responderam corretamente. A mediação por negação custou um turno de negação, um de `ToolSearch` e a troca de ferramenta. Não há redução de tokens demonstrada. [Dados](evidence/alpha2/claude_coverage_probe.json)
