# SDK e integrações externas

| Alternativa | Evidência atual | Decisão |
|---|---|---|
| Wrapper da CLI | 24 consultas routes em Node, mediana 182,3 ms, p95 267,6 ms | Útil para integração eventual. Só expor comandos com semântica canônica conferida |
| Processo Python persistente, cliente Node fino | 24 pares, mediana 0,531 ms, p95 1,138 ms, conexão ~189 ms | Promissor para muitas chamadas locais sequenciais; conexão e recuperação são parte do custo |
| SDK Python separado | API atual funcional | Usar e estabilizar fachada primeiro; só separar pacote se ciclo de publicação justificar |
| npm OpenCode | pacote TypeScript e dependência @opencode/plugin latest; cache vazio falhou | Não promover a SDK geral. Versionar faixa, prover matriz de host e pré-requisitos |
| SDK JS/TS | Cliente Node da prova de conceito e declaração de tipos carregável, sem tsc nesta sessão | Publicar somente após build/types, matriz Node e contrato; nenhum runtime Core reimplementado |
| API HTTP e Web | Proposta; nenhuma interface nova aprovada ou iniciada | Isolar transporte, autenticação, autorização e recuperação. Nunca delegar governança ao browser |
| Adaptador MCP | Protocolo bem demarcado, SDK v2 indisponível nesta sessão | Validar transporte e negociar assinatura/capacidades separadas da versão do Core |

O ensaio alternou ordem do par e comparou objetos de rotas inteiros. Não mede throughput concorrente ou uso de RAM. O reader prototype usa pipe privado de processo filho e define versão de esquema de mensagens. Recusa operações com efeito e versões desconhecidas, rejeita solicitação pendente ao desconectar e abre nova sessão explicitamente. Não é protocolo MCP, API de rede ou SDK homologado. Para o produto, especificar timeouts, limites de mensagem e backpressure, erro estável e sinalização de estado desconhecido. A declaração .d.mts é experimental e exige checagem real em TypeScript com consumidores.

React: selecionar componentes de apresentação sem invoke/listen, serialização de estado e modelos de view testados. Isolar integração Tauri, updater, shell, armazenamento nativo e eventos de vida em porta de plataforma; Web deve operar por interface autenticada, sem emular permissões do Desktop. Fonte histórica: [Desktop no snapshot CORE EVOLUTION](https://github.com/MaxxArtes/ai-coordinator/tree/7e21606601d5558ee1e8a298ad1fa03090a07475/desktop).

## CP-003 · Primeiro uso e RSS de pico

M10, seis pares de processos com estado novo, formou o mesmo catálogo de rotas. A mediana CLI foi 173,1 ms e 27.324 KiB de RSS de pico. O leitor, inicializado até responder e sair, teve 178,8 ms e 28.754 KiB. O custo fixo depende do host. A redução já observada aplica-se às chamadas subsequentes em processo iniciado; não foi demonstrada economia de memória persistente. [Dados](data/rss.json)

## Atualização CP-006

Tipos gerados do Core passam no tsc --strict para API, MCP 2.3.0 e Node e recusam os negativos; tipos à mão e a união atual do cliente falharam. [M17](data/contract.json) · [cliente v2](prototypes/reader_client.v2.d.mts)
