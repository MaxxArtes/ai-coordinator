# Consistência CLI, API e MCP

16 casos por interpretador (3.12 e 3.13), com criação/consulta/checkpoint, reserva abandonada e 12 disputas por revisão, total de 32. O benchmark não usa MCP em transporte: o dublê registra os callbacks de produto, e a operação chama a fachada real. O executável real falhou com saída 2 no ambiente disponível. A homogeneidade de respostas não deve ser avaliada com a equivalência irrestrita de resume.

| Superfície | Operação | Observação |
|---|---|---|
| CLI, Python e callbacks | Criação administrativa | Cada criação obteve identidade própria e foi listada no mesmo Core |
| CLI, Python e callbacks | Checkpoint concorrente | 24/24 disputas produziram um único incremento de revisão, após mesma revisão inicial. Não mede equidade do escalonador |
| CLI versus Python/callback | Resume | API e callback viram reserva existente; CLI reconciliou como interrupted e trouxe contextual_insights |
| API e callbacks | Consulta | Sem alteração de snapshot, runs ou revisão na consulta sobre tarefa existente |
| Node e CLI | Rotas | 24 pares iguais; desconexão e reconexão permitiram a mesma identidade de tarefa |

O dublê não valida initialize, stdio, Streamable HTTP, autenticação, tolerância a versão de SDK ou cancelamento em trânsito. A gestão de efeitos de execução, política de autorização completa, logs equivalentes e workers reais exigem fixtures da candidata. Ausência de processo em testes administrativos corresponde a zero workers reais.

## CP-002 · Transporte real, adaptador de laboratório

M07 exercitou stdio do MCP 1.29.0 em três diretórios e seis sessões, com inicialização MCP 2025-11-25, listagem, consulta e reconexão. O adaptador cadastra somente consulta/capacidades e delega ao Core público. O estado do fixture permaneceu sem efeitos. Isso amplia a evidência de integração de um aplicativo externo, sem validar o servidor interno alpha.2 exigente de SDK 2.x nem a ponte UNIVERSALIS. [Resultados](data/mcp-transport.json)

## Atualização CP-006

Consulta sem efeito em API e protótipo somente leitura; CLI resume reconcilia uma vez e é idempotente; a abertura do Core espera escritor e o protótipo não. [M17](data/contract.json) · [M20](data/query.json)
