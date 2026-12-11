# Integration Gate local — 0.7.0-alpha.2

Windows 11, Python 3.14.5, Claude Code 2.1.322, SDK MCP 2.3.0. Código da ponte no commit `08e51bc`.

Tipos de evidência: **unitário** = `tests/test_core_evolution_bridge.py`, com executor substituto e Store real; **real** = binário do Claude Code ou servidor MCP real, com recibos conferidos no SQLite do Core; **pendente** = sem evidência nesta etapa.

| Gate | Resultado | Tipo | Evidência |
|---|---|---|---|
| G01 Inicialização de sessão | Aprovado. Flag desligada recusa; revisão desatualizada recusa; worker recusa; vínculo grava executor e época; nenhuma capability exposta | unitário + real | 4 testes; execução real vinculou `claude_code` |
| G02 Leitura via Broker | Aprovado. `claude -p` chamou `workspace_read_lines`; o `operation_id` informado pelo agente coincide com o Core, com audit `allowed`/`completed` | real | Seção "Execução real" |
| G03 Leitura por linhas | Aprovado | unitário + real | conteúdo exato e recibo verificado |
| G04 Consulta AST | Aprovado. Declarações sem corpo | unitário + real | o agente informou 36 símbolos |
| G05 Lote | Aprovado. Três etapas mistas, limite de bytes, prazo | unitário + real | 3 testes e probe de lotes |
| G06 Recibos individuais | Aprovado. Um identificador de correlação por etapa, cada um com o par do audit | unitário + real | idem |
| G07 Autorização negada | Aprovado. Ferramenta fora da sessão, caminho fora do projeto, orçamento esgotado | unitário | 3 testes |
| G08 Capability expirada ou revogada | Aprovado. Revogação, expiração e cerca por época com revogação da capability anterior | unitário | 3 testes |
| G09 Falha do Coordinator | Aprovado após correção. Identidade desconhecida, tipo divergente, outro executor e executor encerrado recusam. Hook do adaptador: sem `onFailure: "block"` a falha libera a ferramenta | unitário + real | 4 testes; [falhas de hook](evidence/alpha2/claude_hook_failure_probe.json) |
| G10 Cancelamento e reconciliação | Aprovado para perda de confirmação e interrupção antes do despacho, sem reexecução. Cancelamento MCP em voo não testado | unitário | 3 testes |
| G11 Operação nativa fora do Coordinator | Observado. No modo cooperativo, 3 de 3 leituras foram nativas. No mediado, o `Grep` nativo foi negado e o agente migrou | real | [cobertura](evidence/alpha2/claude_coverage_probe.json) |
| G12 Cobertura real da mediação | Parcial. Leituras por ferramentas de arquivo: cobertas no modo mediado. Terminal: não coberto. Nenhuma cobertura obrigatória declarada | real | idem |
| G13 Processo filho e descendentes | Pendente. A ponte não cria processos; o gate continua com o backend de execução | pendente | — |
| G14 Limites | Saída e tempo do lote aprovados. Disco e memória pendentes | unitário | byte budget e deadline |
| G15 Regressão | 1.316 aprovados, 4 pulados, 1 falha de ambiente, em 17 min 28 s, sobre cópia congelada do commit `08e51bc`. A falha (`test_phase4d2_desktop_alpha_integration::test_01`) exige `desktop/dist/index.html`, gerado por `npm run build`, ausente em worktree novo. A ponte não toca no Desktop. Não foi contada como aprovação | real | suíte completa local |

## Execução real (G02)

Projeto e home do Coordinator temporários. Sessão aberta pela CLI com `--executor-kind claude_code --max-calls 20`. Claude Code com `--strict-mcp-config`, `--setting-sources project` e só as ferramentas da ponte permitidas. Modelo Haiku.

- Executor vinculado: `claude_code`, cadeia `[claude]`, observado pela tabela de processos.
- Servidor MCP com processo próprio. A capability do Broker estava vinculada ao PID do servidor e consumiu 2 de 20 chamadas.
- Duas operações, `workspace_read_lines` e `workspace_python_symbols`, ambas `completed`, `completion.verified = true`, audit 1–2 e 3–4.
- Resposta do agente: primeira linha do arquivo correta e `operation_id` igual ao do Core.

## Lotes de 2 a 8 passos

`python scripts/integratio/bridge_batch_probe.py --output <json>`. Servidor MCP real da ponte, Broker real, uma sessão stdio, 12 pares por tamanho com ordem alternada, mesmos intervalos de 6 linhas. O cliente é o próprio script, então a sessão usa `--executor-kind any`. Foram 840 etapas verificadas, cada uma com o par `allowed`/`completed` no audit.

| Passos | Individual (mediana) | Lote (mediana) | Redução | Pares favoráveis ao lote | Payload JSON individual → lote |
|---:|---:|---:|---:|---:|---:|
| 2 | 12,95 ms | 9,67 ms | 25,3% | 12/12 | 2.722 → 2.061 B |
| 3 | 20,46 ms | 13,17 ms | 35,6% | 11/12 | 4.092 → 2.654 B |
| 4 | 26,37 ms | 15,94 ms | 39,6% | 11/12 | 5.458 → 3.245 B |
| 5 | 33,13 ms | 18,19 ms | 45,1% | 12/12 | 6.824 → 3.834 B |
| 6 | 41,59 ms | 20,66 ms | 50,3% | 12/12 | 8.190 → 4.423 B |
| 7 | 49,36 ms | 25,94 ms | 47,4% | 12/12 | 9.569 → 5.026 B |
| 8 | 54,05 ms | 26,49 ms | 51,0% | 12/12 | 10.938 → 5.617 B |

O CP-002 do laboratório mediu 13,15 ms contra 5,02 ms com 6 passos (−61,8%). No produto, cada chamada individual custa cerca de 6,9 ms, contra cerca de 2,2 ms no protótipo, porque inclui o gate de sessão, a checagem do executor, o Oracle, o registro da operação e a verificação do audit. O lote amortiza esses custos fixos. Com uma leitura de 6 linhas, o recibo ocupa cerca de 1,1 KB e os dados cerca de 250 B. Latência local de chamadas MCP, sem tokens nem agente. [Dados](evidence/alpha2/bridge_batch_probe.json)

## Empacotamento

Wheel (54 arquivos, inclui `bridge.py`), sdist (135), skill, plugin do Claude Code e tarball do OpenCode verificados por `scripts/package_release_artifacts.py` na versão `0.7.0a2` / `0.7.0-alpha.2`. `scripts/check_support_matrix.py` aprovado. Nenhum artefato foi publicado.

## Achados

1. Executor encerrado no Windows ainda responde ao horário de criação enquanto houver handle aberto. Corrigido com o `is_running` do Core.
2. Sem hook, o Claude Code não usou a ponte. Com hook de negação, usou. A integração voluntária continua ineficaz, como no Quick Benchmark 001.
3. Mediação por negação aumentou turnos, tokens e tempo na pergunta de prova. É o ponto de partida da EFFICIENCY 002.
4. Hooks falham abertos por padrão. `onFailure: "block"` é obrigatório para políticas de mediação.
