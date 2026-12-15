# HUMANITAS 001

HU-01 simula 384 fluxos, 240 eventos por fluxo, 32 sementes, três regimes e quatro políticas. Intervenções obrigatórias foram tratadas como sinais individuais, com latência zero em todos os braços. Nenhuma perda dos 240 eventos por execução.

| Carga | Individual | Painel | Agrupado | Personalizado |
|---|---:|---:|---:|---:|
| Rotina | 240 | 108 | 177 | 176,5 |
| Rajada | 240 | 78 | 108 | 96 |
| Pico de aprovações | 240 | 168,5 | 213 | 213 |

Medianas de sinais mostrados; em rajada, mediana de 36 eventos obrigatórios preservados, e no pico de aprovações 109,5. Atraso máximo virtual de 3/6/4 para painel/agrupado/personalizado. O painel combina tópicos numa fila única; ganho menor de sinais pode acarretar mais esforço de leitura por sinal, que o simulador não mede. A política personalizada não demonstrou vantagem universal. Testar protocolo de consentimento escrito, estados pendentes e notificação de incerteza antes de UI.

O próximo estudo humano deve avaliar interpretação correta de estado, tempo até decisão, interrupções, confiança calibrada, acessibilidade cognitiva, consentimento e ajuste de comunicação. Sem participantes nesta sessão. A pesquisa é preparatória e mantém as 12 dimensões. [Amostra pública](USER_FEEDBACK_RESEARCH.md)

## Atualização CP-004

GOV-084 reduziu espera já admitida e trabalho do executor, com espera integral estável no reteste longo. Priorizar métrica chegada até decisão, expor demanda antes da admissão e preservar cada aprovação. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-005

HU-04 preservou avisos críticos e aprovações individuais ao agrupar avisos informativos. A política prioritária com envelhecimento falhou no p95 crítico com disponibilidade intermitente. Custos de explicação e reabertura foram hipóteses sintéticas. [Evidências](CP005_RESULTS.md)
