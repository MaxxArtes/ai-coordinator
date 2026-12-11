# Consumidores concorrentes · controle físico

Quarenta e oito rodadas, oito por caso. Seis threads de clientes iniciam concorrentemente e um executor de fixture produz o resultado. Consultas com a mesma chave de projeto, escopo, revisão e conteúdo só compartilham operação após autorização independente. Resultado exige autorização novamente na entrega. A fonte é constante, e o registro de grants e versões é sintético.

| Caso | Execuções únicas | Entregas | Recusas |
|---|---:|---:|---:|
| Normal | 8 | 48 | 0 |
| Cancelamento de um consumidor | 8 | 40 | 8 |
| Revogação de um consumidor | 8 | 40 | 8 |
| Mudança de versão | 8 | 0 | 48 |
| Separação de escopo | 16 | 48 | 0 |
| Falha do executor | 8 | 0 | 48 |

A revogação não converteu o resultado em dado público nem cancelou a execução dos consumidores válidos. Na falha do executor, todos receberam a falha e não houve retry automático. O teste complementar cancela explicitamente o iniciador e ainda entrega ao segundo consumidor. Quando ninguém quer o resultado, o slot permanece reservado até a conclusão comprovada. Um consumidor sem grant é recusado antes de criar I/O. Este é um protótipo de threads em memória: perdeu o processo, perdeu o estado. O candidato ao Core necessita coordenação persistente, validação na mesma autoridade do grant, propagação de prazos, fencing e auditoria externa ao processo.

Reproduzir com python3 -m experiments.concurrent_consumers. O teste usa barreiras e eventos, sem sleep para ordenar a corrida.
