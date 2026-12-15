# Economia global de tokens

QB002 público 2026-12-11, uma repetição por tarefa e braço, 18 execuções. Recontagem dos campos publicados no JSON, sem novas inferências.

| Braço | Tokens totais | Sem cache | Leitura de cache | MCP verificado |
|---|---:|---:|---:|---:|
| A nativo | 414.682 | 42.470 | 372.212 | 0 |
| D cooperativo | 419.933 | 41.722 | 378.211 | 0 |
| Dm mediado | 554.051 | 45.645 | 508.406 | 4 |
| E mediado com busca | 555.937 | 60.211 | 495.726 | 3 |

Total no formato do arquivo é entrada + criação de cache + leitura de cache + saída. thinking_in_output é um detalhamento quando presente, sem soma duplicada. CLI zero em todos os braços não equivale a MCP zero. No QB002 público E ficou cerca de +34,1% e Dm +33,6% em total frente ao nativo. Não generalizar tamanhos n=3 ou comparar transversalmente versões e modelos. Uma campanha local distinta foi relatada com 54 execuções e 53 aprovadas, mas seu bruto não foi recuperado. Não agregá-la ao QB002 público. O teste publicado EFFICIENCY 002 cloud tem recorte separado: Haiku D −30% de tokens totais com +21% de tempo e aumento dos tokens sem cache; em Sonnet, a negação com descoberta diferida duplicou o total no recorte n=2. Evidência de influência de descoberta e turnos, não de uma economia universal.

VA-02: em 64 registros sintéticos o envelope completo somou 42.986 B e as referências 5.888 B. Ler 1/8 posteriormente elevou o total a 11.253 B, 73,8% abaixo do integral. Digest e conteúdo recuperável foram conferidos. O teste não mede tokens, preço, autoridade real de entrega ou retransmissão do agente. Nenhuma API de modelo foi chamada.

Próxima campanha padronizada: mesmas tarefas, modelo, provedor, prompt, ordem pareada e orçamentos. Registrar tokens por categoria, sucesso, p95, negações, recibos pareados, hashes, custo de resolução humana e ambos os totais com/sem cache. Pré-registrar três objetivos, menos tokens com qualidade/tempo equivalentes, mesma faixa de tokens com melhor qualidade ou mesmo gasto com menor tempo. Não promover otimização pelo tamanho do recibo sozinho.

## Atualização CP-004

Isolar investigação QB002 de controles históricos de outros modelos. No recorte E–A, +123.514 leituras de tokens cacheados explicam 87,4% da diferença agregada. Sem trace por chamada, o custo real das categorias solicitadas permanece indecomponível. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-006

TE-02 acrescenta normalização de Anthropic Messages e OpenAI Responses em fixtures, sem dupla contagem de cache/raciocínio e com total indisponível quando falta recibo. A medição real continua pendente. [Evidências](CP006_RESULTS.md)
