# Próximos passos (ADAPTATIO 002)
Nada aqui autoriza mexer na main, runtime, MCP ou percentuais oficiais; tudo depende de revisão do Maxx.
1. **Medir no Windows** (com aprovação do Maxx): `p1_contention.py` e `p2_physical_sched.py` (troque `taskset` por afinidade do Windows ou rode só o cenário base). Critério: se carga 5 em 4 núcleos custar < 20%, manter a trava desligada.
2. **Integrar atrás de bandeira** o módulo do patch; ligar primeiro em modo sombra (calcula a ordem, registra, não despacha) e comparar com a ordem atual.
3. **Reserva da cabeça da fila:** obrigatória para não haver espera infinita com a trava; começar com 1000 (custo zero na simulação, inconclusivo no físico), confirmar no Windows com mais sementes e registrar cada evento `reserve`.
4. **Fallback:** manter a regra de cair no EDF 0,5 quando a previsão for inválida; registrar `fallback` e `predictor_error` no ledger.
5. **Calibração:** manter a razão limitada a [0,25; 4]; desvio > 20% gera `needs_review` (revisão humana).
6. **Homologar na alpha.3** quando existir; até lá, nenhuma compatibilidade declarada.
