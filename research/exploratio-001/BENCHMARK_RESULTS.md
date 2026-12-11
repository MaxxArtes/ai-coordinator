# Resultados do benchmark

Matriz de 2.880 rodadas, 32 sementes em cinco cenários e duas escalas, com nove braços (cinco políticas e quatro ablações). Posições de relógio e trabalho são unidades virtuais. A/B/C/D/E seguem o protocolo. Os resultados principais repetiram byte a byte e foram recontados a partir do JSON bruto.

| Cenário, 120 tarefas | Grafo simples, corretas | Grafo com prova, corretas | B, trabalho | E, trabalho |
|---|---:|---:|---:|---:|
| Repetição | 120 | 120 | 1.080 | 283 |
| Chaves inéditas | 120 | 102 | 1.080 | 959 |
| Mudança de versão | 89 | 120 | 1.080 | 390 |
| Afirmações conflitantes | 39,5 | 120 | 1.080 | 283 |
| Indisponibilidade | 120 | 120 | 1.080 | 291 |

Medianas. Na repetição, o braço E reduziu trabalho em 51,2% na escala 48 e em 73,8% na escala 120 (medianas pareadas). Os intervalos observados foram 49,5%–55,6% e 73,1%–75,1%. Grafo simples e com prova exigiram mediana de 12 cálculos em repetição nas duas escalas, refutando a expectativa de 15% de redução adicional com prova. A verificação acrescentou 48 unidades medianas à rota de 120 tarefas repetidas. O ganho do grafo com prova foi evitar erro: zero respostas incorretas em todos os braços que exigiam prova. No braço só com varredura, custo da verificação em chaves inéditas esgotou o orçamento; E completou as 120 tarefas em mediana.

## Controles

- Publicação após conclusão, 256 rodadas. Em rajadas repetitivas, junção de operações reduziu a mediana de cálculos de 12 para 6 e P95 virtual de espera de 19 para 14. Todas as 120 consultas foram concluídas em cada execução. Em chaves inéditas, nenhuma operação foi unida e nenhuma métrica melhorou. O custo da união foi fixado em zero.
- Holdout de 640 rodadas. A regra conservadora não reduziu o trabalho mediano na repetição. Com mudança de versão, aumentou 8,9% o trabalho mediano em 120 tarefas, mesmo reduzindo a mediana pareada de relógio em 10 unidades. Não promover a regra.

O simulador principal publica resultados imediatamente na ordem do planejador e contém um custo simplificado. O controle em voo trata a visibilidade, mas ainda usa tempos fixos. Scores de 0 a 100, tokens, CPU, RAM, intervenções de pessoas e segurança real de agentes permanecem desconhecidos. Um composto seria inválido com essas lacunas.

Segunda etapa: [recuperação, reuso e verificação adaptativa](stage2/RECOVERY_AND_RECEIPTS.md). Métricas em unidades virtuais salvo tempos físicos instrumentados no consumidor dos recibos.

[Autonomia, antecipação e controles físicos da segunda etapa](stage2/AUTONOMY_AND_FORECAST.md). Medidas físicas e virtuais estão separadas, com protocolos emitidos antes da execução.

[Controle físico de consumidores concorrentes](stage2/CONCURRENT_CONSUMERS.md): 48 grupos, seis consumidores por grupo, com cenários de cancelamento, revogação, troca de versão, escopo e falha. Dados individuais no JSON adjacente.

[Publicação atômica](stage2/ATOMIC_PUBLICATION.md): 96 ensaios de saída abrupta de subprocesso com SQLite local. A inspeção independente validou estado e números preservados.

[Reteste alpha.2](stage2/ALPHA2_COMPATIBILITY.md): 80 decisões repetidas, duas leituras pela ponte, nenhum novo despacho quando a mesma chave de operação foi reapresentada.
