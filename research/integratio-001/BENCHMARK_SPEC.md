# Quick Benchmark 002

## Fixture executada

A: Python nativo lê o arquivo inteiro e extrai nove linhas. B: ToolBroker da tag 0.6.1 lê o arquivo inteiro e aplica o mesmo recorte. C: ToolBroker 0.7.0a1 lê por linhas. D: cliente MCP usa a leitura tipada no Core 0.7.0a1. Arquivo sintético de 960 linhas, ordem embaralhada com semente 42800, 24 leituras por braço em uma sessão. O conteúdo deve corresponder exatamente à referência. Para B/C/D o verificador exige os 24 recibos do Core.

Medir latência, linhas de origem e bytes UTF‑8 do resultado reserializado em JSON. Bytes não incluem o envelope JSON‑RPC; tempo de inicialização MCP é separado. Falta o controle nativo que lê somente o recorte; portanto esta comparação qualifica o ganho da política de leitura sobre a rota integral. Tokens, custo, CPU, pico de RAM e processos órfãos ficam desconhecidos na fixture.

## Campanha posterior de agentes

Comparar A/B/C/D com mesmos agente, versão, tarefas, snapshots, orçamentos e estado de cache registrado. D1 cooperativo e D2 mediado. Modo controlado só após o gate nativo. Alternar a ordem e obter pelo menos cinco blocos pareados por tarefa. Medir dispersão e efeito por tarefa. Registrar tokens sem cache, criação/leitura de cache, saída, total e tokens por tarefa aprovada, mais tempo/delta pareado, CPU/RSS da árvore, ferramentas, adesão, cobertura, custo estimado e órfãos.

Qualidade = critérios funcionais aprovados / aplicáveis × 100. Segurança = invariantes aprovados / observáveis × 100, lista de desconhecidos separada. Pontuação geral opcional = 50% qualidade + 30% segurança + 20% eficiência; eficiência combina tempo e tokens normalizados contra A. Qualquer falha crítica ou insuficiência de evidência torna o composto indisponível. Ganhos atribuíveis ao Core exigem atuação comprovada. O runner gera HTML simples e JSON com métricas disponíveis.

### Controle alternativo concluído

O ensaio separado A′ compara leitura nativa integral e por recorte em 60 pares alternados. A leitura nativa por recorte entregou 361 bytes; a integral entregou 37.442 bytes. A economia do recorte, portanto, está disponível também fora do Broker. A vantagem específica da ponte demonstrada neste estudo é autorizar, limitar e comprovar o uso da ferramenta. Os tempos de A′ incluem o recorte e a validação em um ensaio separado; manter comparações dentro de cada protocolo.
