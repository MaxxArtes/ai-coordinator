# Continuidade · resultados e próximos gates

Os resultados CP-002 permanecem na branch original. A tabela reúne medições complementares com sementes próprias e limites explícitos.

| Protocolo | Unidade e volume | Resultado |
|---|---|---|
| GV-05 | 960 simulações | Reserva inflada é a ablação que mais penaliza. Em erro forte, FIFO 74,5 concluídas / 19 no prazo; ordem predita 76 / 20; somente reserva 52,5 / 10. Grandes: 89% FIFO vs 63% reserva inflada (medianas arredondadas). |
| HU-02/03 | 1.152 simulações | Gargalo humano e deslocamento de espera. Até 180 ticks, perfil limitado teve 35 aprovações medianas em compute e gate humano (rotina), com pico 180→3. |
| VA-04 | 36 ensaios e 16 reinícios físicos | Perfil leitor ativo, mediana p99: unitário 1,161 ms, lote fixo 0,592 ms, adaptativo 0,382 ms. CPU 20,23→6,22 ms e WAL 4.354.872→288.432 bytes, sem reduzir durabilidade no ensaio. |
| CM-02 | 144 medições locais de fixture | Em 4.096 chaves, 256 consultas por rodada, cache simples retornou mediana de 151 respostas erradas, verificado zero. |
| DI-02 | 1.728 simulações | Em congestionamento, adaptativo 1.755 ticks com 8 slots, 1.779 com 16 e 1.827 com 32. |
| PR-02 | 1 smoke físico | Wheel offline e upgrade/remoção, estado preservado após desinstalação do pacote. Diferença de contrato no resume. |

## Mecanismo e limites

No GV-05, a regra por idade obteve mediana de 21 conclusões no prazo versus 19 no FIFO com previsão correta. Em erro forte manteve 21 sem queda mediana do grupo grande. Trata-se de idade da fila com prazo, não de acerto da previsão. O mecanismo calibrado ficou próximo ao FIFO e teve 17,5 versus 19 no prazo em carga correta. Sem previsão, todos coincidiram. O Core público ainda precisa testar composição em shadow com cap/leases reais. Nesta bateria a demanda para admissão é conhecida da fixture e é comum aos braços, salvo ablação explícita de super-reserva. Os resultados não definem um algoritmo global.

No HU-03, horizonte 480 e rajada, só computação: 94,5 aprovações, 223,5 ticks na revisão e 236 desde chegada; gate humano: 94,5, 11 e 236,5. Reduz o trabalho antecipado e muda onde a demanda espera. Pendências não são canceladas nem equivalem a desperdício definitivo. Usar indicadores separados admissão, decisão obrigatória e execução. O agrupamento calculado conserva um sinal individual por resultado e agrupa apenas os informativos. Esforço de compreensão, interrupções reais, explicação progressiva, acessibilidade e personalização dependem de estudo humano consentido.

No VA-04, o intervalo de chegada é definido pela fixture. O lote adaptativo usa três tamanhos, alvo de 1,5 ms de idade e pressão de WAL para decidir cadência de checkpoint passivo. Toda ocorrência terminal é commit individual. O tempo total dos três ficou próximo de 30 ms pela cadência da fonte. Sem leitor, o lote fixo obteve p99 mediano de 0,288 ms, abaixo de 0,338 ms do adaptativo. Interrupção controlada preservou ambas as tabelas nos oito casos pós-commit e zero linhas em ambos nos oito pré-commit. Não testa perda de alimentação, durabilidade de disco remoto ou concorrência multiprodutor.

No CM-02, sessão produtora fecha SQLite e consumidor reabre somente leitura. A prova de fixture vincula projeto, chave, versão e resultado; recusa grant inválido. Não representa confiança criptográfica entre agentes reais ou protocolo remoto. Em cálculo barato, 0,696 ms refazendo versus 2,957 ms verificando e reusando. Em cálculo caro, 20,384→14,757 ms. Mediana de 101,5 reusos no verificado com 249 verificações de candidatos. Consulta incompleta pode ser matematicamente correta e ainda insuficiente para publicação. A refação é feita com autoridade da fixture, e comparador ingênuo isolado nunca é recomendado.

No DI-02, tanto custo de ingressos quanto cadastro virtual crescem conforme regime. O simulador mantém cada slot até confirmação de término em falha, verifica sobreposição e não duplica conclusão. Resultado depende da latência e do canal modelados. A escala física e os requisitos de cgroups permanecem sem homologação.

## Reproduzir

    python3 -m experiments.cp3_sqlite
    python3 -m experiments.cp3_memory
    python3 -m experiments.cp3_distribution
    python3 -m experiments.cp3_human_holdout
    python3 -m experiments.cp3_token_attribution
    python3 -m unittest discover -s tests -v

Arquivos compactados em data/cp3. Uso de CPU medido somente no ensaio SQLite; seu RSS é por processo iniciado, não pico agregado do host.
