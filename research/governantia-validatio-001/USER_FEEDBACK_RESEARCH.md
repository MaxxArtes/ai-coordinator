# HUMANITAS · sinais de fontes públicas

Amostra de conveniência, consultada em 14/12/2026. A unidade é uma página/conversa, não um usuário único. Priorizar observações verificáveis, sem percentual de mercado ou atribuição causal de abandono.

| Fonte e data | Ferramenta | Sinal | Limite |
|---|---|---|---|
| [Issue 3536](https://github.com/BloopAI/vibe-kanban/issues/3536), 12/12/2026 | Vibe Kanban | Cartão de pergunta vazio para uma forma de payload. Dor de confiança e recuperação quando suspeita de interação pendente. | Aberta, relato específico. |
| [Issue 25270](https://github.com/stablyai/orca/issues/25270), 04/10/2026 | Orca | Troca da lista de worktrees no Windows encerrava painéis numa sequência de instalação específica. | Fechada, confirmação de correção por versão não investigada. |
| [Issue 20078](https://github.com/stablyai/orca/issues/20078), 11/09/2026 | Orca | Estado visual de permissão e acesso observado divergiam após atualização. | Aberta, ambiente específico. |
| [Thread Reddit](https://www.reddit.com/r/ClaudeCode/comments/1m1b7rf/vibe_kanban_is_now_open_source/), 16/07/2025 | Vibe Kanban | Worktree por agente e separação de tarefas são recursos valorizados na discussão. | Discussão mista com anúncio; sem validação de retenção. |
| [Hacker News](https://news.ycombinator.com/item?id=45800465), 03/11/2025 | Vibe Kanban | Fabricante enquadra uso como planejamento e revisão de trabalho de agentes. | Anúncio de vaga, evidência de posicionamento, opinião de usuário ausente. |
| [Repositório](https://github.com/OrchestratorInc/agent-orchestrator), consulta 14/12/2026 | Orchestrator.inc | Apresenta revisão central, separação de branches e acompanhamento multiagente. | Documentação do fabricante, satisfação e abandono desconhecidos. |

Há dois sinais independentes de divergência entre estado mostrado e experiência observada (permissão e pergunta invisível). Um relato descreve interrupção ao alterar worktrees. Nenhuma frequência populacional pode ser inferida. Necessidades a testar: permitir descobrir e retomar decisões pendentes, conservar contexto após atualização, validar capacidades de fato, comunicar incerteza e oferecer controles de densidade de informação. Não houve base suficiente para avaliar causas de abandono, comparação de acessibilidade humana ou motivos recorrentes de instalação.

Amostra adicional: [Orchestrator.inc #11411](https://github.com/OrchestratorInc/agent-orchestrator/issues/11411), 14/12/2026, solicita manter aviso tardio associado à conta que originou a operação. [#11407](https://github.com/OrchestratorInc/agent-orchestrator/issues/11407), da mesma data, aborda leitura bidirecional em comentários de revisão. São solicitações abertas e evidenciam duas necessidades distintas. Evitar dupla contagem como evidência independente de prevalência.

## CP-004 · Ampliação exploratória

| Fonte pública | Observação | Implicação para HUMANITAS |
|---|---|---|
| [Orca #16581](https://github.com/stablyai/orca/issues/16581), abertura 26/08/2026 | Relato de perda de notas de revisão após edição | Preservar decisões humanas ligadas à revisão e informar quando exigem reconciliação |
| [Vibe Kanban #3501](https://github.com/BloopAI/vibe-kanban/issues/3501), abertura 11/11/2026 | Dificuldade relatada na continuidade da sessão Qwen | Expor estado, último checkpoint e causa de falha por executor |
| [Vibe Kanban discussão #2335](https://github.com/BloopAI/vibe-kanban/discussions/2335) | Pedido de limpeza de worktrees e relato de limpeza já prevista após concluir ou arquivar | Contraexemplo à hipótese de falta do mecanismo; avaliar também descoberta, configuração e confirmação de limpeza |
| [Reddit r/mcp](https://www.reddit.com/r/mcp/comments/1xktb1w/what_happens_to_your_agent_workflow_when_the/), 01/11/2026 | Preocupação pública com continuidade e portabilidade quando ferramentas mudam | Avaliar exportação de checkpoints e retomada por contrato |
| [Relato sobre Orca no Reddit](https://www.reddit.com/r/orca/comments/1yhdosx/i_read_orcas_docs_and_6548_open_issues_before/), 10/12/2026 | Interesse em worktrees isoladas em paralelo | O valor percebido do isolamento pode coexistir com custo de supervisão |

Amostra intencional de relatos públicos. Continuidade aparece em mais de um contexto; frequência de abandono, tamanho da base afetada e preferência por agrupamento permanecem sem medida. Testar resumo por prioridade, detalhe sob demanda e preferências consentidas. Cada aprovação obrigatória preserva decisão, identidade e escopo próprios.
