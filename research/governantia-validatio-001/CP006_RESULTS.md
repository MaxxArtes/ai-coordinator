# CP-006 · Distribuição assíncrona, tokens e empacotamento

## DI-03 · Gargalo deslocado para antes da reserva

1.728 rodadas, 24 sementes por configuração, 96 tarefas por rodada (165.888 conclusões virtuais), 28.080 respostas atrasadas de tentativas aposentadas rejeitadas. O verificador independente reconstituiu pares de reserva e liberação, geração ativa, entregas únicas e confirmação de encerramento antes da retomada. O ensaio inclui atraso de comunicação, choque de velocidade e falha na primeira tentativa de alguns jobs. Uma confirmação chega por construção no modelo; partições indefinidas, autoridade remota real e indisponibilidade da fonte de confirmação ainda precisam de validação.

A seleção pela velocidade estimada não atingiu o ganho mínimo de 5% em 4/8 workers frente à escolha do próximo disponível. Em 8 workers, a mediana pareada melhorou 0,73% no perfil CPU e piorou 0,22% no choque. Ela pode ser mantida em sombra, condicionada a uma vantagem mensurável sobre a política dinâmica simples.

No perfil de ingresso compartilhado, a regra de limite adaptativo baixou a espera após reserva nos tamanhos 8/16/32. Com 4 slots, a mediana pareada de makespan piorou 5,95%, além do limite de 5%. A regra geral foi reprovada. No diagnóstico exploratório posterior:

| Slots | Política | Espera de ingresso após reserva (ticks) | Espera desde chegada até primeiro envio (ticks) | P95 chegada até entrega (ticks) | Makespan (ticks) |
|---:|---|---:|---:|---:|---:|
| 4 | Por velocidade | 10,5 | 429,75 | 963,5 | 1.018 |
| 4 | Com limite | 9,5 | 454 | 1.036 | 1.101,5 |
| 8 | Por velocidade | 44 | 412,75 | 909,5 | 965,5 |
| 8 | Com limite | 16,75 | 415,5 | 912 | 974,5 |
| 16 | Por velocidade | 114 | 412,75 | 913 | 977 |
| 16 | Com limite | 19 | 412,75 | 903,5 | 951,5 |
| 32 | Por velocidade | 242 | 412,75 | 913 | 960 |
| 32 | Com limite | 19 | 412,75 | 903,5 | 951,5 |

Medianas por configuração. Em 32 slots, limitar ingresso reduziu a espera interna em 92,1%, com espera desde a chegada igual na mediana. A conservação de tarefas e o p95 integral são métricas de aprovação; o atraso interno segue como diagnóstico. Assim como em GOV-084, uma melhora em uma fila medida pode coexistir com espera fora dela.

## TE-02 · Contabilidade de tokens com escala explícita

Seis controles unitários com recibos sintéticos validam as duas convenções de provedores, ganhos aparentes por dupla contagem, falta de campos, recibo repetido, recibo conflitante e total inconsistente. O adaptador aceita apenas a resposta de uso final da chamada, não somas de eventos parciais. OpenAI Responses inclui cache de leitura no total de entrada e raciocínio no total de saída. Para Anthropic Messages, entrada direta, leitura de cache e criação de cache formam a entrada integral quando os três campos são conhecidos. A ausência de um recibo impede um total completo de campanha; a ausência de categoria fica sem valor. O escopo da identidade usa campanha, provedor, modelo e resposta. A deduplicação de um recibo não deduplica respostas distintas que tenham sido produzidas numa repetição.

Para a próxima campanha usar inventário separado de tentativas previstas; vincular ao recibo os IDs de tarefa, tratamento, versão de schema, digest por segmento, ordem das ferramentas, indicadores de reenvio e categoria operacional. Usar referência real do provedor para taxas e janela de cache no momento da campanha. Definição de esquema, recibo, busca, memória, coordenação, reenvio e chamadas intermediárias permanecem fatores de ablação. Registrar cada um com presença, contagem de operações e bytes locais. A diferença pareada de tokens entre variantes é o estimador causal sob controle das demais variáveis, e só fica aceitável com mesma qualidade e verificadores. Nenhuma API foi acionada nos fixtures deste laboratório.

Fontes oficiais: [Anthropic Prompt Caching](https://platform.claude.com/docs/pt-BR/build-with-claude/prompt-caching) · [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/retrieve) · [OpenAI Reasoning](https://developers.openai.com/api/docs/guides/reasoning).

## PR-04 · Pacote público e instalação offline limpa

Foram recuperados e conferidos por Git blob o README, LICENSE, NOTICE e pyproject em 89f3b4f5108ad03862566e50d536d1db8af4aadc, além da árvore de código verificada anteriormente. O snapshot parcial inicial não tinha os metadados textuais de distribuição; o ensaio foi retomado com a projeção completa necessária para construir o wheel. Dois builds em diretórios descartáveis geraram o mesmo SHA-256, 37a7ad4d2a0c8b0b8dcd8e5609d106ab4a2a51be32bbf276c7191a7516681e8c, com 54 entradas verificadas no RECORD. Toolchain: Linux/Python 3.12.16, setuptools 84.2.1, wheel 0.48.0 e pip 26.3.

Cliente sem dependências herdadas, sem índice e sem wheelhouse: a resolução de cryptography>=41.0.0 falhou com exit 1 e sem instalação parcial do Core. É o controle esperado. Ainda falta instalação limpa positiva com resolução autorizada/offline via wheelhouse verificado, smoke do extra MCP e atualização/rollback nas plataformas alvo. Registrar os metadados de build e verificar o código pelo commit da versão instalada antes de homologar.

[Critérios](checkpoints/CP-006_PROTOCOL.md) · [Handoff](HANDOFF_AGENTE.md)
