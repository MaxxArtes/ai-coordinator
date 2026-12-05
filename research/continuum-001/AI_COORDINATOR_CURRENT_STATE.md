# AI Coordinator · Estado verificado em 5 de dezembro de 2026

## Objetivo e base

O projeto coordena tarefas de agentes de programação e operadores humanos, preservando checkpoints, limites de recursos e autorização. A arquitetura oficial descreve Supervisor central, persistência SQLite, memória durável, contenção de subprocessos e Broker de ferramentas. O código Python declarado suporta 3.11+. A publicação deste laboratório usa uma branch de pesquisa criada a partir de `main@66b11903ca2539c347def5171945bf74276f0bdb`.

| Origem | Estado constatado | Alcance |
|---|---|---|
| `main@66b11903ca2539c347def5171945bf74276f0bdb` | O commit é o manifesto do canal Desktop alpha.53. `pyproject.toml` declara 0.6.1. O README ainda cita alpha.52 e Core estável 0.6.0. | Identidade remota confirmada. Canal, README e versão declarada são superfícies distintas. Nenhuma versão instalada foi inspecionada. |
| `feature/resource-governor-core@1d170c5b675548469e311525bf7f1d18f2123870` | Revisão remota de Governor cujo manifesto declara 0.6.2. | Trabalho em feature branch. Integração na main e homologação local não inferidas. |
| `feature/resource-governor-windows-launch@f2209eb2bdae6787b9aca87188e18d25ed69525b` | Revisão remota para falhar de forma fechada na aplicação dos limites de processo em Windows. | Commit inspecionado via GitHub. Comportamento nativo ainda precisa de teste. |
| `feature/desktop-alpha54-governor@7a8448adc45632f7c839bc8009ce28eb51985487` | Revisão publicada de consistência de versão do Desktop. | Existência da branch não comprova release instalada. |
| `feature/phase4d5-1-2-integration-lab@657479bd0c940f7110ed9553c4fbd979b64a25df` | Revisão publicada da especificação ATB. | ATB governado no produto continua pendente de verificação. |
| `6572c25` / `lab/4d53-resource-admission` | Referência de trabalho local informada pelo responsável. O endpoint de commits não resolveu o SHA nem a branch, e a branch não apareceu na listagem. | Bundle atualizado não utilizado. Nenhuma inferência de inexistência no computador local. |

[Arquitetura no commit base](https://github.com/MaxxArtes/ai-coordinator/blob/66b11903ca2539c347def5171945bf74276f0bdb/docs/architecture.md) · [Manifesto Python](https://github.com/MaxxArtes/ai-coordinator/blob/66b11903ca2539c347def5171945bf74276f0bdb/pyproject.toml)

## Maturidade e gargalos

- **Fase atual de trabalho reportada 4D.5.3.** Admission Controller, Cascade Guard, Resource Governor, Ledger de reservas por escopo, Registry & Pool e Resource Fingerprint estão em investigação ou integração local. A branch integrada reportada não pôde ser lida. A governança deve permanecer central, com autorização antes de efeitos.
- **Validação de laboratório.** 001 avaliou políticas e drenagem por simulação. 002 acrescentou concorrência, testes de SQLite, fencing e perda de autoridade em Linux, com prioridades distintas entre makespan e prazo. 003 mediu telemetria por PID, rajadas, pool real de teste e custo de preparação em Linux. Nenhum desses ensaios foi regressão integral do Core remoto.
- **Próximas fases.** 4D.5.4 memória e purga seletiva, 4D.5.5 coerência e segurança, 4D.5.6 handoff e ATB, 4D.5.7 custo de transição, 4D.5.8 homologação integrada, 4E Meta-Coordinator, 4F conectividade. Experience Store, telemetria L1–L5 e escolha heterogênea devem manter proveniência e desconhecido explícito. O estado de implementação por módulo depende de leitura e testes no commit correto.
- **Decisões pendentes.** Medir o custo de inicialização dos hooks antes de escolher linguagem. Confirmar fencing no destino e término de descendentes antes de liberar reservas. Separar intervalo de coleta rica e sentinela. Medir etapas B3‑09 de ACL, readiness e cleanup no Windows. Usar adoção em sombra para seleção de modelo e aprendizagem.

A branch de pesquisa é pública por herança do repositório. Publicar apenas dados sintéticos, evidência agregada e referências já autorizadas. Nenhum log local privado ou credencial entra na árvore.

## Especificação e evidência nativa adicional

- Governor em `1d170c5b` implementa leitura do sistema, bandas/histerese, admissão compartilhada em SQLite e Cascade Guard. O código diferencia processos governados de carga externa. [governor.py](https://github.com/MaxxArtes/ai-coordinator/blob/1d170c5b675548469e311525bf7f1d18f2123870/src/ai_coordinator/governor.py)
- A especificação ATB o posiciona como protocolo transversal sobre Store, Supervisor, memória e execução. Mapeia Experience Store e invariantes de fencing. Suas lacunas descritas não são tratadas como implementação integrada. [ATB](https://github.com/MaxxArtes/ai-coordinator/blob/657479bd0c940f7110ed9553c4fbd979b64a25df/docs/atb-specification.md)
- **Validação própria do produto em Linux, somente em `1d170c5b`.** Duas seleções da suíte original: 44 aprovados e 1 skip, depois 80 aprovados e 1 skip. Total 124 aprovados e 2 pulados, ambos de Job Objects em Windows. Governor, Trajectory Predictor, Invariant Oracle/Resource Ledger, atomicidade, reconstrução, memória/conhecimento, DAG e ciclo de vida constam na seleção. Não foi o suite integral, nem teste do SHA local `6572c25`.
- **CI remoto, evidência de terceiros.** Verify de `1d170c5b` e de `7a8448ad` com sucesso. Verify de `f2209eb2` com falha e build Windows aprovado. Conclusões de builds e testes são independentes. O teste consultado de lançamento Windows usa mocks para etapas de criação, associação e retomada. [Verify Governor](https://github.com/MaxxArtes/ai-coordinator/actions/runs/46072271424) · [Verify Windows launch](https://github.com/MaxxArtes/ai-coordinator/actions/runs/46449506698) · [Verify Desktop Alpha](https://github.com/MaxxArtes/ai-coordinator/actions/runs/46452757943)
