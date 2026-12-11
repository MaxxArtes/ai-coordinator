# Segurança e evidência

| Controle | Exercitado | Limite |
|---|---|---|
| Recibo ligado ao conteúdo | Versão velha, afirmação sem prova, valor divergente e ID reaproveitado exercitados | Autoridade é interna à fixture; persistência e autenticação entre atores pendentes |
| Conflito | Dois valores verificados resultam em recálculo; alegação sem recibo não prevalece | Não identifica independente a causa da divergência |
| Entradas não confiáveis | Pares de inteiros e tipos fechados, sem comando executável | Prompt injection em LLM e adaptadores reais não executado |
| Recurso | Orçamento comum de trabalho e quatro slots simulados, com conservação verificada | Memória, CPU e cancelamento do SO não homologados |
| Isolamento | Artefatos de pesquisa separados dos produtos e dados sintéticos | Processo órfão, autorização de efeito, Windows e corrida de lançamento permanecem testes nativos |

Nenhum código do ARTEX foi baixado ou executado. Nenhuma API de modelo, VPS, alvo externo ou dado sensível foi usado. Qualquer execução de produto deverá usar as autoridades e backend do Core já homologados.

CP-002: um consumidor de fixture distinto revalidou escopo, janela e digest contra o SQLite real. O comparador com prova não entregou respostas com escopo divergente ou prova insuficiente. O grant atual e o término do executor no ensaio de recuperação são sintéticos; proteção contra concorrência e validação de autorização em entrega real permanecem condições de homologação.

CP-003: comandos de teste deram início somente a subprocessos próprios, encerrados e coletados no probe; processos descendentes permanecem fora da evidência. A prova de digest completo vincula resultado e emissor confiável da fixture. Rejeitou alteração de resposta, alteração de digest, revogação e assinatura incorreta. No produto a assinatura e seu material de autenticação precisam ficar no domínio do Core, com persistência, rotação, proteção contra replay, versão de schema e autorização independente do destinatário.

CP-004: 8 rodadas por condição com seis consumidores concorrentes. Revogação e troca de snapshot impediram entrega após adesão inicial. O teste representa autorização no mesmo processo sob lock; não comprova revogação redistribuída em vários processos ou máquinas.

CP-005: saída abrupta de filhos da fixture testou atomicidade do SQLite local e recuperação sem duplicação. A hipótese de durabilidade após queda de energia, replicação e fencing distribuído permanece aberta.

CP-006 preservou a distinção entre uma operação já registrada e acesso ao seu resultado. Na alpha.2, a consulta por operation_key retornou metadados, sem disponibilizar o conteúdo após ACK perdido. A futura entrega deve permanecer restrita ao consumidor que possua sua própria autorização.
