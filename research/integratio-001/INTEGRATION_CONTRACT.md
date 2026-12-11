# Contrato experimental

| Operação | Identidade e transição |
|---|---|
| Descobrir e iniciar | Fixar adaptador, versão, plataforma, modo, sessão, executor observado, capacidades e versão da política. |
| Autorizar | Vincular tarefa, operação, revisão, executor, ferramenta, digest dos parâmetros, escopo e expiração. Emitir capability no Core fora do canal do modelo. |
| Executar | Admissão reserva orçamento. Broker aplica o escopo e registra conclusão. Lotes exigem recibos por etapa. |
| Observar | Correlacionar pedido, ferramenta efetiva, origem, autorização, Oracle, reservas e resultado, com origem de cada evidência. |
| Cancelar e retomar | Validar revisão, consultando destino e Ledger antes de reemitir. Invalidar época anterior e parear cancelamento com fato de execução encerrada. |
| Encerrar | Confirmar autoridade extinta e recursos liberáveis com prova do backend. |

O protótipo registra JSONL de operação e SQLite do ToolBroker. Para leituras, exigir o par de eventos allowed e completed com mesma sessão, tarefa, processo, ferramenta e correlação. Para artefatos, associar hash ao Ledger. A ausência de conclusão exige estado pendente ou desconhecido. Uma notificação MCP de cancelamento é um pedido; o executor comprova o encerramento.

| Modo | Escolha e cobertura |
|---|---|
| Cooperativo | Alternativas permitidas; participação observada só nos caminhos instrumentados. |
| Mediado | Política suporta roteamento obrigatório para operações elegíveis. Verificar cobertura por adaptador e versão. |
| Controlado | Isolamento do SO e evidência de ciclo de vida são obrigatórios; estado desconhecido bloqueia o perímetro exigido. |

MCP do laboratório só expõe leitura. Terminal e consulta do vault ainda precisam de API de produto com autorização. O servidor usa o próprio PID, sem autenticar a identidade de um agente externo.
