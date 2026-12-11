# Autonomia, paralelismo e antecipação

## D/E · trabalho e tempo físicos

Em 180 execuções isoladas, cinco braços resolveram as 80 consultas com conteúdo exato. A entrada contém objetivo de soma por chave e não fixa a rota. O executor determinístico cria um índice auxiliar quando a estimativa de número de inspeções justifica o custo. Ele escolhe execução local quando o pool opcional está declarado indisponível. A tabela mostra medianas de seis sementes em Linux, dados variados e 24.000 linhas.

| Braço | Tempo mediano (ms) | CPU mediana (ms) | Linhas visitadas | Pico mediano do controlador (KiB) |
|---|---:|---:|---:|---:|
| A · varredura individual | 27,182 | 27,203 | 1.920.000 | 15.488 |
| B · quatro varreduras independentes | 34,155 | 80,769 | 1.920.000 | 18.900 |
| C · deduplicação compartilhada | 18,304 | 18,321 | 1.272.000 | 15.488 |
| D · escolha adaptativa e índice local | 1,247 | 1,259 | 24.000 | 15.488 |
| E · quatro índices replicados | 24,705 | 46,703 | 96.000 | 18.900 |

O tempo inclui criação do pool e IPC quando partem da operação; exclui geração da tabela, oráculo e inicialização do subprocesso de medição. CPU inclui controlador e filhos por getrusage. RSS informa máximos individuais, não somatório concorrente. O alvo de 20% de D frente a A foi superado. E usou fallback local quando o pool foi considerado indisponível, com mediana de 1,194 ms nesse cenário. A recuperação foi a escolha de um caminho apto após a indicação de indisponibilidade; falha física do dono foi exercitada em outro ensaio.

Holdout: 36 execuções, 24 mil–480 mil linhas, três estratégias. Em 480 mil, particionar por chave reduziu o tempo de 386,10 ms do índice replicado para 167,92 ms, e ainda ficou acima de 26,85 ms do índice único. Custos de cópia/IPC estão incluídos. Nenhuma escala justificou paralelizar a operação de índice em relação a um único processo. As tarefas são somas sintéticas e não medem criação de programas por agentes de linguagem.

## F · antecipação e custo do palpite

Primeira matriz: 512 rodadas, 32 sementes, cache de oito entradas, 80 consultas para treino e 160 para avaliação. A política congelada de transições, sem aprender na janela de avaliação, levou a mediana de espera de 740 para 205 ticks em rotina. Após mudança, a política por janela levou de 712,5 para 530, frente a 590 da congelada. Popularidade elevou I/O mediano de 800 para 1.118 em consultas inéditas, sem ganho de espera.

Holdout: outras 512 rodadas e 32 sementes. Uma regra que escolhe durante a operação entre o modelo congelado e o de janela, com observações em sombra e limite mínimo de confiança, reduziu a espera mediana sob mudança de 597,5 para 390 ticks (−34,7% vs congelado). Em padrão estável, 222,5 para 122,5. O critério conjunto falhou: em ruído, I/O mediano subiu de 670 para 672 sem ganho de espera frente ao modo desligado. Manter em sombra até medir o custo de atualização, rede concorrente e desligamento sob falta de retorno. A simulação admite prefetch concluído antes da próxima demanda, sem disputar capacidade simultânea de I/O.

## A/B · controles físicos complementares

- 40 cenários com subprocessos próprios: 8 execuções por cenário normal, ACK perdido, cancelamento, encerramento inesperado e resposta incompleta. As 8 perdas de ACK foram recuperadas sem iniciar novo processo. As 24 falhas sem resultado completo foram recuperadas com um novo processo após coletar o retorno do anterior. A primeira execução do runner perdeu ACK também no controle normal devido a buffering da leitura do pipe. Removemos esse buffering e instrumentamos uma asserção para distinguir perda voluntária de ACK de falha de medição. O ensaio não prova a drenagem de uma árvore de processos, a atomicidade sob perda de energia ou fencing do Core.
- Quatro leituras reais ToolBroker de 16, 256, 2.048 e 16.384 bytes. O reuso com auditoria antiga foi aceito nas duas menores e recusado nas duas maiores. Uma prova experimental emitida na fronteira confiável do Gateway e autenticada por HMAC validou os quatro tamanhos, além de recusar 16 controles por dados modificados, digest recalculado, autorização revogada e emissor incorreto. Chaves geradas em memória para o laboratório, autenticação do consumidor representada por grant de fixture. A implementação final deve nascer no Core e usar digest canônico versionado; o protótipo também consulta o prefixo legado de auditoria para reteste de compatibilidade, sem assumir que o prefixo comprova completude.
