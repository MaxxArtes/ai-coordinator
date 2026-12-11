# Recuperação, memória entre processos e verificação adaptativa

## A · 1.344 simulações com leituras idempotentes

Em 32 casos de ACK perdido, a reconciliação preservou todas as entregas autorizadas e fez uma execução de leitura por caso, frente a duas no reenvio imediato. O trabalho virtual mediano foi de 8 para 5. Em cancelamento, falha confirmada e resultado parcial, a reconciliação e o controle reiniciaram uma vez; a reconciliação pagou uma unidade adicional de inspeção. Se o estado do executor anterior era desconhecido, o candidato reteve as 32 operações e devolveu zero resultados até ter evidência. O reenvio de controle fez 32 despachos sem essa confirmação, válidos apenas como comparação de leitura idempotente.

O agrupamento separou consultas quase iguais e mudanças de snapshot, escala, projeto e escopo. A transferência sem sucessor autorizado bloqueou o novo despacho. Cancelamento e expiração do consumidor vedaram entrega a ele. Os eventos de término são entradas sintéticas, sem afirmação sobre supervisão de processos real. O custo de contenção nas falhas é real no modelo: manter desconhecido atrasa todos os consumidores daquele resultado.

## B · 56 decisões de reuso em processo separado

O produtor usou INTEGRATIO e o Core pinado em 7e21606 para duas leituras reais com o ToolBroker. Após fechar o Gateway, outro processo abriu o SQLite somente para leitura e comparou o par allowed/completed, processo, sessão, operação, parâmetros e digest do resultado. O pedido positivo tinha autorização própria da fixture. A verificação aceitou esse caso, recusou onze casos de escopo, identidade, validade ou integridade inválidos, e recusou dois casos adicionais de alteração do resultado com digest recalculado ou evidência truncada (13 recusas no total). A versão nova foi obtida alterando o arquivo sintético. Não simulamos a autenticação de um consumidor externo pelo Core: a autorização atual e a janela são representações confiáveis fornecidas pela fixture. O vínculo ao conteúdo que cabe na auditoria é real.

Comparadores frágeis retornaram sem todos os controles 13 vezes para texto, 12 para estrutura simples e 10 para cache por versão. Esse total inclui a saída extensa sem comprovação suficiente, cuja qualificação é desconhecida. Nenhuma saída desses comparadores foi entregue fora do avaliador. O resumo de auditoria da alpha é limitado a 500 caracteres, e leituras maiores corretamente recusadas exigem um digest do resultado completo emitido pelo Broker. A camada de reuso deve registrar autorização atual independente da execução original.

## C · 1.280 simulações

Em rotina de 180 tarefas, a política universal teve mediana de 180 corretas e custo de verificação 255. A adaptativa teve 179 corretas, custo 170 (−33,3%) e uma resposta provisória errada. A hipótese operacional de diferença de até 2% passou nesse cenário. Em chaves inéditas, universal fez 125,5 corretas e nenhuma incorreta sob o orçamento; adaptativa fez 175 corretas e cinco provisórias incorretas. Em erro elevado, adaptativa teve 178 corretas e duas provisórias incorretas frente a 180 e zero da universal. Respostas provisórias nunca entraram na memória, e alto risco exigiu prova. O oráculo sintético corrige quando verifica; não mede a taxa de erro de verificadores reais.

Sementes: 44300–44331 para recuperação e 44400–44431 para promoção. [Protocolo de recuperação](../checkpoints/RECOVERY_PROTOCOL.md) · [Protocolo adaptativo](../checkpoints/ADAPTIVE_PROTOCOL_STAGE2.md)
