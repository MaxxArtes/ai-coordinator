# CP-004 · Retestes de governança, SQLite e paridade

## Governança e supervisão

A auditoria pareada de GV-05 (GV-06, 32 sementes por regime, 2.000 reamostragens) estimou diferença mediana de +2 tarefas no prazo para envelhecimento por fila e prazo, IC bootstrap 95% [1, 5,5], nos regimes preciso, errado e de choque, dentro da mesma forma de carga. Inflar apenas a reserva sob previsão errada perdeu 9,5 conclusões no prazo [−12, −6]. Recuar por confiança calibrada teve efeito inconclusivo na previsão precisa +0,5 [−2,5, 2,5] e sob choque +1 [−2, 3]. A precisão da reserva e o casamento do critério de fila com o objetivo precisam de gates distintos. Zero violações na família sintética auditada, com o mesmo Oracle e Ledger em todos os braços comparáveis.

No holdout GOV-084, perfil com disponibilidade reduzida, 480 ticks, mediana de 94,5 aprovações em ambas as políticas. Diferença pareada 0 [0, 0]. O filtro de admissão levou a espera mediana na revisão de 223,5 para 11 ticks, ao custo de fila antes da admissão. A diferença no tempo integral até revisão foi +1,5 [−0,75, 2,5]. A redução do trabalho dos executores foi 414,5 ticks pareados [404, 421]. O modelo conta decisões e alertas operacionais. Compreensão, acessibilidade cognitiva e experiência humana seguem abertas.

## VA-05 · Concorrência SQLite medida

Medianas de quatro repetições com 8.192 eventos, fila saturada, leitor concorrente e commit independente por evento terminal.

| Escritores | Lote máx. | Tempo ms | P99 do evento ms | CPU ms | Pico WAL amostrado bytes |
|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 130,529 | 128,357 | 134,694 | 33.878.792 |
| 1 | 16 | 16,282 | 16,067 | 18,928 | 2.781.032 |
| 4 | 1 | 100,072 | 98,819 | 92,416 | 35.708.072 |
| 4 | 16 | 42,322 | 41,962 | 29,611 | 4.249.812 |

32/32 ensaios conservaram contagens e integridade, com observação monotônica. O p99 inclui a espera desde a chegada comum dos eventos; VA-04 mediu outro regime de chegadas. Neste replay o escritor único em lote teve menor tempo, p99 e pico WAL do que quatro escritores no mesmo lote. Na configuração sem lote a ordem se inverteu em tempo. O ensaio anterior de aborto do processo preservou as fronteiras de commit em 16 casos; queda de energia, Windows e cargas nativas ainda exigem homologação.

## QB002 e controles históricos

Nos 18 registros históricos do QB002, E–A somou +141.255 tokens. Leitura de cache respondeu por +123.514 (87,4% da diferença), criação de cache +18.282, entrada direta +8 e saída −549. As categorias operacionais pedidas têm identificação insuficiente nesse agregado. Os 38 registros normalizados das outras campanhas fornecem controles históricos separados, sem misturar braço, provedor ou campanha. No recorte Haiku TypeScript R3 (3 por braço), H teve mediana 39.048 e 5 turnos, I 27.170 e 4, J 24.238 e 3. H teve mediana de uma chamada ToolSearch e uma negação, I e J zero. No recorte Sonnet R2 (2 por braço), A registrou 14.363, H 29.421 e I 15.276,5 tokens. Amostras pequenas e intervenções compostas impossibilitam atribuir a diferença a uma única causa.

O ledger sintético por categoria explora sensibilidade a definições de ferramentas, chamadas intermediárias, contexto repetido, recibos, coordenação, resultados de busca, reenvios e memória. Esses dados são custos hipotéticos. Priorizar ablações separadas de exposição de ferramentas, turnos ocasionados por consultas e reenvio de contexto. Vincular contadores a cada chamada do provedor, com qualidade, escopo de autorização, cache e custo de leitura do recibo integral observáveis.

## PR-03 · Divergência real de resume na alpha.2 pública

Em 8/8 bancos sintéticos Linux, uma reserva sem worker criado foi inicialmente exibida pela API como reservada. Em seguida, o resume da CLI reconciliou a reserva como interrompida, estado que a API passou a observar. A CLI também expôs contextual_insights. A inspeção do código mostra que resume_task do MCP chama a API. Falta homologar o transporte e o produto alpha.3. O controle anterior reuniu instalação offline, atualização 0.6.1 → 0.7.0a2 e desinstalação em ambiente virtual com dependências herdadas, preservando estado persistido. Um assert inicial de igualdade integral falhou e originou PR-03.

Antes de unificar as interfaces, decidir explicitamente o contrato do comando. Uma opção é manter consulta de snapshot e reconciliação autorizada como operações distintas e nomeadas, ambas delegadas ao Core. Verificar efeitos e formato, incluindo ausência ou presença de campos, em CLI, API e MCP. A interrupção nativa relatada no Windows segue em investigação local.

## Balanço de evidências da continuidade

3.840 rodadas sintéticas, 236 ensaios locais SQLite, memória ou retomada, e um smoke isolado de instalação/atualização, com uma primeira asserção de igualdade integral registrada como descoberta. Auditoria automatizada de pares, integridade e conservação. A alpha.3 operacional, os 16/16 estruturais e de estabilidade, os 18 critérios de segurança e os 20/21 adversariais são informados pelo agente local. A branch local de consolidação e o commit posterior reportado permaneceram inacessíveis. Maturidade oficial permanece sob responsabilidade do painel e da homologação local.
