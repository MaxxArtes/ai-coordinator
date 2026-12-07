# Tempestades de solicitações · protocolo WPS-01

Protocolo definido antes da primeira execução. Problema: novas tentativas e revisões podem competir com trabalho útil quando uma incompatibilidade se repete. Mecanismo: agrupar somente pedidos simultâneos de identidade completa, limitar a fila e impedir que uma falha previamente classificada como incompatibilidade determinística gere novo pedido.

Controle: cada evento gera um pedido. Ablações: deduplicação isolada, teto isolado, filtro isolado, conjunto. Mesmos eventos oferecidos por política e semente. Cenários: rajada duplicada, rajada com escopos distintos, falha determinística recorrente e tráfego legítimo. Sementes 42000–42031, horizonte 100 ticks, capacidade de serviço dois por tick e de fila oito quando ativa. Duplicata significa mesmo agente, missão, revisão e operação; cada revisor concluído representa somente trabalho de revisão. A simulação não concede autorização.

Hipótese operacional: na rajada duplicada, o conjunto reduz o pico mediano da fila em pelo menos 50% e preserva pelo menos 95% dos escopos legítimos concluídos pelo controle; em tráfego legítimo esparso preserva todos. Refutação: ausência de redução ou queda abaixo desse piso no cenário-alvo. Rajadas de escopos distintos medem o custo de rejeição sob saturação e não são usadas para ajustar os limites. Medidas: pico, quantidade de eventos coalescidos, adiados, filtrados, revisados e escopos legítimos revisados. Sem CPU, RAM, processos reais, tempo real ou cotas de fornecedor. Transferência: Cascade Guard e Admission Controller podem aplicar controles sem criar outra autoridade.

## Resultados

640 execuções, cinco políticas em 128 cargas, com JSON idêntico em duas execuções. Valores abaixo são medianas.

| Cenário | Pico controle → combinado | Escopos legítimos revisados controle → combinado |
|---|---:|---:|
| Duplicatas | 74,5 → 2 | 23 → 23 |
| Escopos distintos | 74,5 → 8 | 113 → 47 |
| Falha determinística rotulada | 74,5 → 1 | 22 → 22 |
| Legítimo esparso | 1 → 1 | 22,5 → 22,5 |

O limiar pré-definido foi atingido nas 32 sementes da rajada duplicada, com redução de 96,7% a 97,8% no pico e preservação dos escopos legítimos. A ablação atribui o efeito nesse cenário à deduplicação. Com pedidos distintos, cada semente perdeu entre 53 e 82 revisões legítimas dentro do horizonte. O campo `deferred` registra pedidos recusados pelo teto naquela chegada. O modelo não os reapresenta, portanto não mede recuperação nem latência de reentrada. O filtro usa um rótulo conhecido no gerador, sem estimar falsos diagnósticos de compatibilidade. Ainda faltam filas em voo, reentrada justa e distribuição de latências de revisores. Próxima experiência usa chegadas com escopos distintos e orçamentos por missão, reentrada limitada e prazo explícito.

Reprodução: `python3 experiments/approval_storm.py > approval-storm.json` a partir de `research/continuum-001`. Dados em `benchmarks/approval-storm-WPS-01.zip`. Testes em `tests/test_approval_storm.py`.
