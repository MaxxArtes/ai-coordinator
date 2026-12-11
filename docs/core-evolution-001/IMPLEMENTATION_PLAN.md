# Plano de implementação

1. Inventariar Core, laboratórios e diferenças do checkout local. Registrar baseline e evidência reproduzível.
2. Endurecer persistência de capacidades, limites na origem e reconciliação de identidade sem migrar o armazenamento.
3. Verificar recibos de efeito e reservas de processos em ambientes isolados. Definir critérios de homologação nativa por plataforma.
4. Comparar políticas de justiça e empréstimo de capacidade sob prazos e várias missões sobrecarregadas. Só então avaliar integração optativa com o fluxo de aprovações real.
5. Comparar wrapper, leitura tipada, AST, batching e cache com o mesmo conjunto de tarefas. Medir tokens, tempo e taxa de sucesso por executor.
6. Preparar candidatos da linha `0.7.0` após os testes relevantes e a verificação de empacotamento. Promoção requer homologação e revisão.

## 0.7.0-alpha.2 — INTEGRATIO 001

| Fase | Estado | Próximo passo |
|---|---|---|
| A. Ponte Core → CLI → MCP | Implementada (`bridge.py`, `bridge` na CLI, ferramentas no MCP), mesma API e mesmo Broker | Expor `workspace_list_dir` e leitura integral no MCP quando houver caso de uso |
| B. Identidade | Executor observado pelo SO, vínculo PID + criação, épocas, revogação, orçamento atômico | Testar em Linux e macOS. Avaliar atestado do executor por handshake do adaptador |
| C. Lotes | Limite agregado de bytes, prazo, recibo por etapa, sem reexecução. Medição de 2 a 8 passos | Política de prazo para lotes longos com leitura real |
| D. Adaptadores | Claude Code confirmado (cooperativo e mediado para leituras). Codex e OpenCode pendentes | Codex App Server/MCP em versão fixada; OpenCode com a mesma fixture |
| E. Gate local | Ver [INTEGRATION_GATE](INTEGRATION_GATE.md) | G11–G13 nativos e G14 de disco e memória |
| F. Quick Benchmark 002 com agentes | Não executado | Harness do QB001 usa `--safe-mode`, que desliga MCP e hooks. Um braço D justo exige a mesma configuração isolada nos quatro braços |
| G. Segurança | Ver [SECURITY_AUDIT](SECURITY_AUDIT.md) | Mediador privilegiado, descendentes, tempestades de autorização |
