# Contrato experimental de revisão sob rajadas

P — pedidos equivalentes podem consumir toda a fila de revisão. M — coalescer pedidos simultaneamente pendentes e economicamente equivalentes sob a mesma autoridade. Chave proposta no adaptador: principal autenticado, agente, missão, revisão, perfil, sandbox/política, escopo de destino e digest canônico da operação completa. Identidade ausente preserva o estado indeterminado. O simulador usa quatro campos sintéticos e nenhum digest real.

G — aprovação continua vinculada ao seu escopo e validade. Expiração, cancelamento, mudança de política e fencing invalidam o vínculo. Recusa permanece recusa. Uma revisão jamais inicia recursivamente sua própria revisão. Sob pressão, o Core registra backpressure com motivo e prazo, preserva orçamento de diagnóstico e recuperação e usa retry limitado com backoff somente em condição transitória. Uma falha determinística exige evidência versionada e confirmação de perfil antes de suprimir repetição automática. Incerteza material segue a política humana atual.

L — em WPS-01 o teto sozinho perde revisões distintas; o filtro depende de classificação perfeita por construção. Antes de integração: medir falsos positivos com erros ambíguos, testar expiração durante revisão, troca de autoridade, concorrência de duplicatas e falha de reconciliação. Medir P95, injustiça por missão, revisões úteis dentro do prazo e idade da fila.

T — o mesmo contrato pode conter provisionamento repetido do sandbox e health checks de serviços, desde que autorização e idempotência sejam verificadas em seus próprios domínios.
