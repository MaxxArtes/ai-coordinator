# Plano de integração local

1. Iniciar em sombra a projeção de conhecimento derivada de recibos reais de leitura do INTEGRATIO. Versionar a chave por snapshot e dependências. Usar tipos fechados e a autoridade do Core.
2. Introduzir verificador independente para promoção. Manter candidatos, conflitos e valores obsoletos consultáveis na trilha histórica. Exigir zero reutilização incorreta em mudança de versão e contradição nos testes aplicáveis.
3. Medir custo real de memória, bytes, tokens, trabalho, RSS e latência contra cache simples e grafo sem prova. Usar dados inéditos para a decisão de admissão; manter o caso sem memória como controle.
4. Testar coalescência somente para leitura idempotente com identidade e permissões equivalentes. Fazer ensaios com cancelamento, timeout, falha do dono e mudança de revisão enquanto há consumidores.
5. Proteger mudanças de política e invariantes por revisão humana. Rollback: desligar promoção/reuso e coalescência por flags, manter recibos e voltar a executar pelo caminho já autorizado do Core.

Evitar aplicar adaptação de índice por variedade recente até melhorar o resultado no holdout. A pesquisa não altera a entrega local da alpha.2.

CP-002: adicionar ao recibo do Core um digest canônico dos parâmetros e do resultado completo, versão de schema e identidade de snapshot. Guardar referência ao artefato, contrato de TTL e evidência do autorizador de entrega. Implementar protocolo de reconciliação com estado desconhecido fail-closed e sucessor com grant próprio. Não habilitar promoção adaptativa em tarefas de alto risco sem validação independente.

CP-003: para cálculo local barato, medir deduplicação e índice único antes de abrir novos processos. Em prefetch, registrar previsão, resposta, custo e latência em sombra. Exigir ausência de expansão de I/O em ruído antes de ligar o seletor. Integrar digest completo ao ponto de conclusão do Broker e associar identidade do executor e escopo de entrega ao registro persistente.

CP-004: manter inscrição individual separada da operação coalescida. Entrega deve rever principal, escopo e versão sob a autoridade de autorização vigente. Último cancelamento só libera slot após atestar término. Integrar primeiro em leituras idempotentes, sem retransmissão implícita quando o dono falha.

CP-005: persistir prova, associação ao resultado e conclusão em uma transação; quando existirem bancos distintos, explicitar estados intermediários e reconciliar por ID estável. A publicação só pode ser reutilizada após checar prova completa, identidade, versão e autorização atual. Não reexecutar após ACK perdido quando o estado de conclusão foi confirmado.

CP-006 confirma que a alpha.2 já oferece idempotência por chave e reconciliação sem novo despacho. Não duplicar esse mecanismo. Acoplar a extensão de memória ao registro de conclusão existente e testar recuperação de payload de maneira autorizada. Na operação concluída sem payload preservado, manter desconhecido o conteúdo; política pode pedir uma nova leitura independente somente sob autorização explícita.
