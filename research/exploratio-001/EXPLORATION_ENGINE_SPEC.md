# Motor experimental

A carga entrega somente chave e objetivo. A estratégia determinística escolhe cálculo por varredura ou índice auxiliar. O cenário de falha torna o índice indisponível em uma janela e permite fallback por varredura. Quatro executores são escalonados pelo menor relógio virtual. A política E usa a variedade recente de chaves para decidir construção. O holdout H avalia uma regra mais conservadora.

O controle em voo agenda conclusões e só publica conhecimento quando o cálculo termina. Consultas idênticas podem ingressar na mesma operação para o mesmo snapshot fixo. O produto deverá exigir também autorização, escopo, versão e prazo compatíveis, com recibos individuais. Cancelar um observador não deve cancelar o dono enquanto houver consumidores autorizados. Falha, cancelamento em voo e convergência por ganho marginal aguardam testes dedicados. [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/)
