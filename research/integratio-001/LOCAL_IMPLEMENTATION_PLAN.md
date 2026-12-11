# Proposta 0.7.0-alpha.2

1. Expor workspace_read_lines, workspace_python_symbols e lote limitado na CLI e MCP a partir da mesma API do Core. Validar dependência MCP 2.x declarada. Preservar estado de truncamento e devolver IDs da operação e correlação em contrato definido.
2. Resolver identidade via supervisor ou peer autenticado. Exigir scope de tarefa, sessão, revisão, finalidade e ferramenta. Vincular decisão do Oracle e reserva de capacidade ao recibo do Broker. Evitar expor chaves ao modelo. Manter logs completos fora da área do agente.
3. Validar Codex App Server/MCP em versão fixada e sem confiança implícita em hooks. Validar OpenCode com a mesma fixture e documentar diferenças. Claude Code segue em frente própria. MSIX precisa de prova com sandbox ativo.
4. Homologar backend Linux e Windows. T12 nativo obrigatório antes do modo controlado: confirmar políticas para operações nativas, cancelamento e descendentes, fencing, limite de disco, saída e tempo, revogação e recuperação. Terminal começa restrito a comandos aprovados em fixtures. Aproveitar WPS‑02 para proteger fila e outliers.
5. Gate: 100% de recibos nas operações obrigatórias, resultado funcional equivalente, nenhuma falha crítica, cobertura desconhecida explícita e nenhuma operação indevida observada no perímetro nativo testado. Só depois executar campanha real.
6. Rollback: desligar exposição experimental, revogar capacidades, bloquear despacho obrigatório, reconciliar operações pendentes, guardar recibos e confirmar extinção da autoridade anterior. Reaplicar adaptador anterior apenas após revalidação. Nenhuma alteração de Desktop ou release é necessária para o piloto.

O ponto de partida é a integração de leitura, pois a ponte já demonstrou ida e volta no Broker real. Preâmbulo e disponibilidade de ferramentas continuam como mecanismos cooperativos. O experimento 001 demonstrou o limite dessa adoção voluntária.
