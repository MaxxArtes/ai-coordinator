# WPS-02 · Justiça e reentrada na fila de revisões

Protocolo escrito antes da execução. P — no WPS-01, o teto de oito protegeu a fila e descartou trabalho legítimo sob rajadas distintas. M — comparar FIFO, round-robin por missão, round-robin com teto por missão, e reentrada limitada sobre FIFO e sobre round-robin com teto. Todos compartilham fila de 8, serviço de dois pedidos por tick e mesmo horizonte. Reentrada acrescenta até 8 pedidos em espera fora da fila, custa novas tentativas e tem um limite de três reentradas. Essa memória adicional é explícita. Incluir FIFO com fila de 16 como controle com mesmo teto de armazenamento agregado, mas com todos os pedidos visíveis ao revisor.

Usar as sementes pareadas 42100–42147 em quatro cargas: rajada de pedidos distintos, sobrecarga sustentada, rajada com prazos curtos e tráfego esparso. Medir taxa cumprida antes do prazo por missão, taxa de missões de baixo volume, pior missão, total cumprido, latência P95 entre pedidos concluídos, pico de estado retido e tentativas de reentrada. Registrar também recusas por capacidade e expiração. FIFO usa a ordem observada de chegada, com rotação aleatória por tick derivada da carga comum.

Hipótese confirmatória: a política com round-robin, teto por missão e reentrada melhora a mediana de conclusão no prazo das missões de baixo volume em ≥10 pontos percentuais nas cargas de rajada distinta e sobrecarga sustentada comparada com FIFO de 16, com queda de no máximo 5 pontos percentuais na conclusão geral em cada uma. No cenário esparso, nenhuma das duas pode perder pedido. Reportar falha de qualquer critério sem ajuste retrospectivo. G — conservar o número de pedidos, cumprir os tetos de fila e retenção e nunca concluir após a expiração. L — o relógio e os revisores são simulados, sem serviços ou autorizações reais. T — contratos de backpressure por missão e diagnóstico de saturação do Coordinator.

## Resultado

Foram 1.152 execuções. As variações abaixo são diferenças pareadas medianas entre round-robin com teto por missão e reentrada e o FIFO de 16, em pontos percentuais.

| Carga | Missões menores | Geral | P95 concluído FIFO → candidato | Pico retido FIFO → candidato |
|---|---:|---:|---:|---:|
| Rajada | +19,8 | −3,0 | 7 → 7 ticks | 16 → 13 |
| Sobrecarga sustentada | +55,3 | −1,5 | 7 → 8 ticks | 16 → 13 |
| Prazos curtos | +8,1 | −2,2 | 4 → 3 ticks | 16 → 13 |
| Esparsa | 0 | 0 | 0 → 0 ticks | 3 → 3 |

O critério operacional por mediana foi atingido. Na rajada, a perda geral passou de cinco pontos em 2 das 48 sementes e chegou a 6,6 pontos. O modelo tem uma missão de alta demanda, que sustenta a maior parte do custo. A pior taxa mediana por missão na sobrecarga foi 33,3% no FIFO de 16, 23,0% com teto por missão sem reentrada e 24,8% com reentrada. Portanto o ganho de representatividade para missões menores veio com perda na missão de alta demanda. Round-robin isolado pouco alterou a taxa de conclusão. Na carga sustentada, a reentrada elevou a taxa geral mediana de 33,9% para 35,5% frente ao teto sem reentrada, com custo mediano de 151 tentativas adicionais e P95 de 2 para 8 ticks. O P95 cobre somente pedidos concluídos.

A simulação pressupõe serviço instantâneo dentro de um tick, sem revisões em voo, erros de classificação ou autorizações reais. Medianas por política são descritivas. O intervalo observado nas sementes acompanha os resultados pareados no JSON. Como próxima ablação, testar teto emprestável, prioridade de prazos e justiça com múltiplas missões sobrecarregadas.

Reprodução a partir de `research/continuum-001` com `python3 experiments/approval_fairness.py`. Duas execuções geraram JSON idêntico. Os dados íntegros e as sementes estão em `benchmarks/approval-fairness-WPS-02.zip`. O manifesto registra o SHA-256 do JSON e do ZIP.
