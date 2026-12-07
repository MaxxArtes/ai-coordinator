# Compatibilidade e resiliência · Windows

P0 para diagnosticar e preservar isolamento. P1 para validar adaptação em sombra. O responsável reportou melhora ao mudar simultaneamente o uso do sandbox e a seleção de PowerShell 7 em seu PC. O relato documenta o efeito combinado no ambiente dele. A contribuição individual de cada mudança, as versões, o canal do shell selecionado e o impacto do Coordinator seguem sem confirmação independente. A homologação mantém o sandbox ativo.

## Triagem upstream em 07/12/2026

| Frente | Relatos públicos consultados | Estado observado |
|---|---|---|
| Shell e token | [#35871](https://github.com/openai/codex/issues/35871), [#19550](https://github.com/openai/codex/issues/19550) | Abertas |
| Órfãos e sondas | [#17229](https://github.com/openai/codex/issues/17229), [#25453](https://github.com/openai/codex/issues/25453), [#34001](https://github.com/openai/codex/issues/34001) | Abertas |
| Sondas Git e saída de descendentes | [#30345](https://github.com/openai/codex/issues/30345), [#21994](https://github.com/openai/codex/issues/21994) | Fechadas, versão com correção ainda sem confirmação |
| Preparação de sandbox e ACL | [#60202](https://github.com/openai/codex/issues/60202), [#50349](https://github.com/openai/codex/issues/50349) | Abertas |
| Revisão, cota e fila | [#39408](https://github.com/openai/codex/issues/39408), [#55036](https://github.com/openai/codex/issues/55036), [#46479](https://github.com/openai/codex/issues/46479) | Abertas, fenômenos distintos |
| Revisões e provisionamento | [#51799](https://github.com/openai/codex/issues/51799) | Fechada, versão com correção ainda sem confirmação |

O mecanismo que conecta incompatibilidade, repetição, pressão e novos timeouts permanece hipótese. Vincular relato → PR → commit → release → ensaio nativo antes de registrar uma correção como disponível. Comparar B3‑09 com a trilha de criação e limpeza de ACEs assim que houver checkout verificável do trecho, fixture representativa e executor Windows.

## Diretriz permanente

Investigar compatibilidade de agentes, ferramentas, provedores, terminais, shells, sistemas operacionais, drivers, sandboxes, MCP e bibliotecas. Manter um registro consultivo versionado com componente, versão/canal, ambiente, sintoma, origem da evidência, confiança, última verificação, validade, alternativa, risco e correção upstream. Causas permitidas no diagnóstico: interna, externa, ambiental, compartilhada ou indeterminada. Relacionar a experiência do usuário e a condição atual da missão com o sintoma e a medida aplicada. Revisar atribuição diante de evidência nova.

O registro pode sugerir preflight, quarentena ou alternativa. Core decide com o Oracle, Ledger, Admission Controller e Cascade Guard, observando a política de revisão humana do projeto. Nenhuma regra ativa permissão, instala componente ou relaxa sandbox. Fingerprint e telemetria registram anomalia; ATB e Experience Store registram decisão e recuperação. Homologar novas versões em canários autorizados, com rollback governado. Ampliar gradualmente a Codex CLI/Desktop, Claude Code, Antigravity, OpenCode e demais integrações suportadas. Começar em 4D.5.3; levar preflight e ATB a 4D.5.5–4D.5.8 e experiência verificada a 4E.
