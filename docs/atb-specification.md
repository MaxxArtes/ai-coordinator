# Adaptive Transition Buffer (ATB) — Especificação Arquitetural e Inserção no Roadmap

**Status:** Especificação, matriz de reaproveitamento e contratos isolados (Frente C — Missão `2c656bc9173d4f90`)  
**Princípio:** Inspirado nas torres de purga das impressoras 3D (pilar industrial): toda transição entre agentes, modelos, contextos, ferramentas, estratégias ou escopos deve passar por preparação, isolamento, estabilização e validação proporcionais ao risco antes de assumir operações na missão principal.

---

## 1. Posicionamento Arquitetural

O **ATB (Adaptive Transition Buffer)** **não** é um novo daemon ou serviço autônomo. Ele é um **protocolo lógico transversal** posicionado entre o escalonador (`mission.py` / `runtime.py`), a memória (`ai_memory_adapter.py` / `experience.py`) e a execução (`process.py` / `fs_sandbox.py` / `tool_broker.py`), compondo primitivas já existentes no `Store` e no `Supervisor`.

---

## 2. Matriz de Auditoria e Reaproveitamento dos Componentes Existentes

| Componente existente | Módulo / Símbolo | O que já faz hoje | Papel no ATB | Lacunas a endereçar (4D.5.2–4E) |
| :--- | :--- | :--- | :--- | :--- |
| **Checkpoints & Fencing** | `storage.py`: `Store.checkpoint`, `reconcile`, `activate_trajectory_proposal` | Fencing otimista por `revision`, SQLite WAL, reconciliação de espelhos `state.json`, gate de ativação de propostas | Preservação do estado confirmado e bloqueio de escrita de revisões obsoletas | `reconcile()` não expira leases de workers vivos silenciosos por TTL; falta objeto único de transição |
| **Handoff & HITL** | `human_workspace.py`: `HumanWorkspace`, `save_focus_checkpoint`, `resume_human_project` | Continuidade offline humana, captura privada com lock de workers, HMAC session token | Base para transições com intervenção humana (`H`) e preservação de foco | Unificar aprovações operacionais (`tool_broker` / `trajectory`) em fila HITL consultável |
| **Fallback & Disponibilidade** | `availability.py`: `Health`, `classify`; `runtime.py`: `route_plan` | Classificação de falhas (`quota`, `rate_limit`, `auth`, `timeout`), cooldowns por escopo (`client`/`provider`/`model`) | Detecção de indisponibilidade pós-falha e filtragem binária de candidatos | Sem pontuação dinâmica por custo/latência/qualidade nem pré-aquecimento/seleção proativa |
| **Trajectory Predictor** | `trajectory.py`: `TrajectoryPredictor`, `AlertDeduplicator` | Projeção de horizonte de orçamento e histerese de desvios (`NOMINAL`, `AT_RISK`, `DEVIATED`) | Sinalizador antecipado de risco antes de esgotar cota ou orçamento | Não consome distribuições de `cognitive_telemetry` nem dispara buffer de transição |
| **Invariant Oracle** | `invariants.py`: `InvariantOracle.evaluate`, `evaluate_revision` | Verificação criptográfica de evidências (HMAC, trusted verifiers, SHA-256 de artefatos, `plan_revision`) | Gate eliminatório de validação antes/depois da troca de executor ou revisão | Integrar verificação automática de pré/pós-condições em handoffs heterogêneos |
| **Resource Ledger** | `resource_ledger.py`: `ResourceLedger`, `record_intent`, `apply_compensation_step` | Rastreio em 2 fases (`INTENT_RECORDED` -> `APPLIED` / `UNCERTAIN`), backup físico de `MODIFY` e rollback idempotente | Detecção de efeitos residuais e compensação de arquivos antes da troca | Falta executor de compensação para `DATABASE`/`PROCESS`/`EXTERNAL` e backup automático em `DELETE` |
| **Sandbox** | `fs_sandbox.py`: `ExecutionSandbox`, `AppContainer`/`Landlock`/`Seatbelt` | Isolamento fail-closed no SO e importação segura (`import_output_to_file`) | Ambiente seguro de estabilização/validação sem contaminar o workspace principal | Não acoplado automaticamente ao `runtime.py` nem ao `ResourceLedger` na importação |
| **AI Memory** | `ai_memory_adapter.py`: `AIMemoryAdapter.fetch_context` | Recuperação read-only com lock de workers, isolamento por `repo_path` e `workstream_id`, framing `untrusted_data` | Isolamento de escopo e prevenção de vazamento entre projetos/perfis | Sem escrita controlada de retorno pós-transição aprovada |
| **Experience Store** | `experience.py`: `ExperienceStore`, `ExperienceVisibility` | Persistência local com cercamento de privacidade (`private_human`, `project_shared`, `global_authorized`) | Armazenamento de experiências de transição (sucessos, falhas e compensações) | Sem extração automática de lições a partir de transições abortadas ou compensadas |
| **Insight Engine** | `insights.py`: `InsightEngine`, `promote_to_trajectory_proposal` | Incubação de rotas alternativas (`explore`, `connect`, `reevaluate`) e promoção segura para proposta | Fonte de estratégias candidatas quando uma rota falha repetidamente | `reevaluate()` é manual; integrar gatilho consultivo em falhas recorrentes de transição |
| **Reconstrução** | `reconstruction.py`: `TrajectoryReconstructor`, `splice_alternative_route` | Rewiring determinístico de arestas em DAG e dry-run com checagem de `UNCERTAIN` | Reconstrução topológica ao redor de nós falhos sem mutar estado ativo | Não reconstrói contexto mínimo de prompt/ferramentas entre clientes heterogêneos |
| **Processos & Auditoria** | `process.py`: `ProcessSupervisor`, `safe_process_alive`; `worker_audit.py`; `tool_broker.py` | Job Objects / `pidfd`, start suspenso em 2 fases, trilha hash-chained + âncora externa, capability tokens por PID | Reconciliação física de processos, revogação de credenciais e contenção | `pending_approvals` do broker está apenas em memória; espera de término no Windows precisa respeitar `timeout_seconds` |

---

## 3. Protocolo Conceitual de Transição (7 Etapas)

1. **Preservar Estado Confirmado, Objetivos e Invariantes:** Congelar snapshot confirmado (`tasks.revision`, `landing_checks`, `invariants`) e o objetivo canônico da missão.
2. **Identificar Contextos e Operações Residuais:** Consultar `ResourceLedger` (`INTENT_RECORDED`, `UNCERTAIN`), `runs` em estado ativo/incerto e histórico recente de erros.
3. **Reconciliar Processos, Leases e Efeitos Pendentes:** Verificar liveness via `ProcessSupervisor` / `safe_process_alive`, encerrar órfãos, revogar tokens de capacidade (`CapabilityTokenManager.revoke_token`) e aplicar/planejar compensações pendentes.
4. **Isolar ou Remover Informações Obsoletas do Contexto Ativo:** Separar conhecimento validado de hipóteses descartadas e resultados não verificados; **nunca** excluir memória persistente automaticamente durante purga de contexto ativo.
5. **Preparar o Novo Executor:** Montar contexto mínimo suficiente (regras do projeto, invariantes eliminatórios, estado confirmado, escopo explícito), ferramentas e permissões estritamente necessárias ao novo perfil/capacidade.
6. **Estabilizar e Validar a Transição em Ambiente Seguro:** Quando o risco exigir (troca de escopo, falha anterior, contexto comprometido), validar o novo executor/contrato em sandbox ou dry-run antes de liberar escrita no workspace principal.
7. **Autorizar Continuidade e Registrar Métricas/Experiências:** Somente após os gates eliminatórios passarem, liberar execução (com novo fencing de revisão/lease) e registrar latência de preparação, tokens de reconstrução, resíduos reconciliados e resultado.

---

## 4. Matriz de Intensidade Proporcional ao Risco

*Regra absoluta:* **Não usar percentuais arbitrários de purga como critério de segurança.** Invariantes obrigatórios (isolamento de escopo, revogação de credenciais, ausência de escrita concorrente de revisão anterior, `ResourceState.UNCERTAIN == 0`) são **eliminatórios** antes de qualquer otimização de custo.

| Tipo de Transição | Fatores de Risco | Nível de Preparação (ATB) | Invariantes Eliminatórios |
| :--- | :--- | :--- | :--- |
| **Mesmo agente, mesma tarefa** | Baixo (continuidade nominal) | **Mínimo:** revalidação leve de revisão, lease e saúde da rota | `revision` atual, sem `UNCERTAIN` pendente |
| **Mesmo agente, nova tarefa** | Médio (contaminação de objetivo) | **Seletivo:** separação de objetivos, limpeza de contexto ativo residual | Escopo e `task_id` isolados |
| **Troca de modelo / capacidade (`P↔E↔D↔S`)** | Médio-Alto (contrato/contexto) | **Adaptativo:** tradução de contrato, ajuste de janela/formato, checagem de saída | Contrato headless válido, orçamento reservado |
| **Troca de ferramenta / permissão** | Alto (superfície de execução) | **Rigoroso:** revogação de tokens antigos, reemissão least-privilege por PID | `CapabilityToken` reemitido, política deny-by-default |
| **Troca de perfil ou projeto** | Crítico (vazamento de escopo) | **Isolamento total:** bloqueio cross-project, novo contexto sem herança não autorizada | Autorização explícita do projeto/perfil |
| **Falha inesperada / crash** | Crítico (efeitos parciais) | **Reconciliação completa:** `reconcile()` de processos, `ResourceLedger`, compensação | Zero processos órfãos escrevendo, zero `UNCERTAIN` |
| **Mudança de planejamento (DAG)** | Alto (divergência de estado) | **Fencing de revisão:** preservação de invariantes, revisão do contexto ativo, proposta aprovada | `expected_base_revision` e `InvariantOracle` |
| **Contexto comprometido / injeção** | Máximo (integridade) | **Quarentena e reconstrução segura:** quarentena do contexto suspeito, reconstrução apenas de fontes confiáveis | Dados históricos tratados estritamente como não-confiáveis |

---

## 5. Reaproveitamento, Quarentena e Higiene de Informações

- **Conhecimento validado e autorizado:** Elegível para recuperação futura em escopo compatível (`AIMemoryAdapter` / `project_shared`).
- **Experiências úteis:** Registradas no `ExperienceStore` com visibilidade explícita (`private_human`, `project_shared`, `global_authorized`).
- **Estratégias candidatas:** Incubadas no `InsightEngine` sem mutar a DAG ativa até aprovação.
- **Hipóteses descartadas e resultados não verificados:** Mantidos marcados como não-verificados; **proibido** promover automaticamente a conhecimento validado.
- **Informações obsoletas:** Removidas do contexto ativo do próximo executor sem apagar histórico auditável.
- **Dados sob quarentena:** Isolados de novos prompts e recuperações padrão até revisão humana.
- **Credenciais e tokens:** Revogação imediata (`CapabilityTokenManager.revoke_token`) na troca ou falha de executor.
- **Limite de autoridade:** O Coordinator não presume limpar o estado interno de modelos externos (SaaS/APIs); controla exclusivamente os contextos, recursos, credenciais, leases e processos sob sua própria autoridade.

---

## 6. Métricas Observáveis do ATB

1. Tempo de preparação da transição (`transition_prep_ms`).
2. Tokens consumidos na reconstrução do contexto (`reconstruction_tokens`).
3. Conhecimento relevante preservado vs. contexto obsoleto descartado.
4. Operações pendentes reconciliadas / compensadas.
5. Falhas de continuidade pós-transição.
6. Violações de escopo ou tentativas bloqueadas (deve permanecer `0`).
7. Retrabalho após troca de agente/modelo.

---

## 7. Inserção Incremental no Roadmap

| Fase | Escopo do ATB na Fase | Dependência Principal |
| :--- | :--- | :--- |
| **4D.5.1 (Atual — Consolidação)** | Diagnóstico, especificação, matriz de reaproveitamento e contratos isolados (sem alterar fluxo de produção) | Missão `581b2e832e9949a2` |
| **4D.5.2 (Processamento Heterogêneo)** | Compatibilidade de transições entre capacidades lógicas (`P/E/D/S/H/V`) e estimativa de custo de troca | Contratos de capacidade 4D.5.2 |
| **4D.5.3 (Escalonamento Dinâmico)** | Inclusão do custo/risco de preparação do ATB na função de roteamento, pipeline e paralelismo | Roteador dinâmico + `TrajectoryPredictor` |
| **4D.5.4 (Hierarquia de Memória)** | Purga seletiva do contexto ativo, separação de camadas e reconstrução mínima suficiente | `AIMemoryAdapter` + `ExperienceStore` |
| **4D.5.5 (Coerência e Segurança)** | Validação eliminatória de invariantes, quarentena, revogação de tokens e reconciliação de efeitos | `InvariantOracle` + `ResourceLedger` + `ToolBroker` |
| **4D.5.6 (Handoff e Continuidade)** | Protocolo governado de continuidade/handoff entre IAs e perfis com fencing de revisão e lease TTL | `Store.reconcile` + `HumanWorkspace` |
| **4D.5.7 (Eficiência de Transição)** | Minimização do desperdício de tokens/tempo de preparação mantendo invariantes intactos | Métricas ATB coletadas em `cognitive_telemetry` |
| **4E (Meta-Coordinator)** | Aprendizado adaptativo sobre estratégias e políticas de transição a partir das evidências históricas | Histórico consolidado 4D.5.x + `ExperienceStore` |
