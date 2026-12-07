# Plano de homologação Windows

Executar em bancada Windows autorizada com usuário e diretório descartáveis e sandbox ativo. Fixar build do SO, versões do Codex, perfil, tipo de token, runtime, terminal e canal de instalação. Fazer primeiro o fatorial shell (5.1, 7 MSI, 7 MSIX) × host (sem UI, Terminal) e testar modos de sandbox suportados separadamente. Cada célula recebe a mesma fixture e dez repetições com ordem alternada. Testar modo frio e quente e registrar executável efetivo, versão, código de erro, tempos e observação de descendentes.

1. Contenção: fixture controlada de líder, filho e neto. Cancelar, simular timeout e derrubar o supervisor do laboratório. Comparar notificação com estado do job, identidade dos processos e fencing no armazenamento de ensaio.
2. Provisionamento: repetir sob caminhos descartáveis e concorrência controlada. Medir CPU acumulada, RAM de pico, duração, máximo de processos/threads/handles, ACEs, SIDs e resíduos por criação. Comparar serialização e cache de runtime usando o mesmo acesso autorizado.
3. Revisão: reexecutar tráfego gravado em revisores sintéticos com demora, recusa, expiração e ordem embaralhada. Medir fila, P95, tentativas, recuperações, falsos positivos e trabalho útil sem chamadas de fornecedor.
4. Integração em sombra: medir pelo mesmo roteiro CLI/Desktop com e sem a observação do Coordinator, sem mudar as proteções. Comparar versões afetadas e versões candidatas a correção quando houver vínculo verificável com upstream.

Portões de aceitação: zero liberação prematura, zero autoridade simultânea conflitante, zero propagação indevida de aprovação, zero alterações fora da raiz de teste. Preservar rastros com comandos sanitizados. Medir fora do fatorial interações de PowerShell, segurança e telemetria que surgirem. Aceitação de desempenho depende da linha de base nativa. Estado atual: plano pronto, execução Windows pendente.
