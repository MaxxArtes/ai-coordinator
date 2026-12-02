# Fase 4D.5.3: Service Registry & Pool e Hardware-Aware Scheduler (especificação para aprovação)

> [!NOTE]
> **Status:** especificação para aprovação do operador. É um documento puramente documental: não implementa nada e não altera código, esquema, configuração, serviços nem o host. Tudo o que aparece como "proposto", "tabela nova" ou "fase" ainda não existe.
> **Autorização:** aprovar este documento **não** autoriza implementar. A implementação da 4D.5 exige aprovação própria (roadmap L.1.3, `phase4d-roadmap.md:849`), e cada fase da seção 10 exige registro de aprovação próprio. Nenhuma fase se promove sozinha (`phase4d5-0-impeditive-policies.md:23`).
> **Referência de código:** branch `lab/4d53-resource-admission` em `daa3b82` (worktree limpo). O commit `df47a50` (fingerprint de recursos e tipos ATB novos) **não** é ancestral de `daa3b82`; quando citado, aparece como `df47a50:arquivo:linha`.
> **Commit posterior à leitura:** `348e6ae` (01/12/2026, 19:31, mesma branch) implementou o orçamento de 64 processos do cliente lançado por `launch` (`coordinator_max_subprocesses`, de 1 a 1024, ajustável por `governor config --coordinator-max-subprocesses`) e acrescentou essa coluna ao banco da máquina por `ALTER TABLE` implícito, executado em toda abertura (`_migrate_additive_config_columns`) `[COD 348e6ae:governor.py]`. A F0 (seção 7.1.1) absorve essa implementação; o `ALTER` implícito e o comando de ampliação sem prova humana são tratados em DEC-04 e DEC-27. As demais citações `arquivo:linha` continuam em `daa3b82`.
> **Medições do host:** sondas somente leitura, sem administrador, em 01/12/2026, por volta das 18:22 (hora local).
> **Normas que prevalecem:** invariantes I1–I12, gates G0–G3 e critérios 5.6 de [`phase4d5-0-architecture.md`](phase4d5-0-architecture.md); políticas `B3-03`, `B3-04`, `B3-08` e 6.1–6.4 de [`phase4d5-0-impeditive-policies.md`](phase4d5-0-impeditive-policies.md). Em caso de conflito, prevalecem essas normas e as decisões do operador.
> **Data:** 01/12/2026.

## 0. Escopo, método e convenções

### 0.1 O que esta especificação cobre

Nesta branch, a 4D.5.3 ("Escalonamento adaptativo") já tem o Resource Governor (faixas, leases com peso, reservas de RAM, contenção por Job Object, Cascade Guard), a sonda consultiva de pressão do SO (`os_pressure.py`) e o `exec` governado. Os itens seguintes do roadmap não têm especificação no repositório:

1. **Service Registry & Pool (SR&P):** fonte de verdade, com proveniência e idade, sobre os serviços locais de que o Core depende (identidade, endpoint loopback, dono, custo de partida, concorrência e saúde), mais um pool com empréstimo ordenado e atribuído a um run.
2. **Hardware-Aware Scheduler (HAS):** inventário de dispositivos e drivers, fingerprint de dispositivo com homologação, dimensão GPU/VRAM cooperativa no governor e alocação consultiva entre CPU, GPU e remoto. O objetivo é preparar o uso efetivo da GTX 750 Ti (2 GB) e registrar por que o HD 530 não entra.
3. **Governança das próprias atividades de desenvolvimento:** testes, builds, benchmarks, sondas e agentes passam pelo mesmo caminho de admissão, com classes de atividade, prioridades `B3-08`, fila justa e janelas exclusivas.

Os três dependem de uma **fundação comum (fase F0)**: classes de lease, que é como a decisão do operador de 01/12/2026 (64 processos para clientes de coordenação lançados, 16 para workers) passa a existir no código; token de fencing; consistência entre os dois bancos; e correções de segurança de lease encontradas na verificação.

### 0.2 Fora de escopo

- Despacho autônomo e alocação vinculante antes das aprovações de imposição da seção 10.
- Preempção de trabalho em execução (`phase4d5-0-architecture.md:163`) e cancelamento automático fora do contrato não interativo.
- Iniciar, parar, matar ou atribuir a um Job qualquer processo que o Core não criou. Em especial, matar à força o Chrome do GeminiWeb desloga a conta (`D:\Programas\GeminiWeb-local\LEIA-ME.md:15-17`).
- Instalar runtimes, modelos ou drivers; usar administrador; criar serviço Windows ou tarefa agendada; alterar registro, chaves de TDR, HAGS, firewall ou BIOS. Quando aprovadas, são ações do operador.
- Endpoint que não seja loopback literal, e acesso remoto (4F, `phase4d-roadmap.md:779`).
- Tornar vinculante a pressão L2 do SO (lacuna 16) e deixar aprendizado alterar política (I12).
- Prometer limite rígido de VRAM por processo: esse mecanismo não existe em GPU de consumo sob WDDM.
- Compute no iGPU HD 530.
- Interface do Desktop nas fases F0–F3, além de ler o coletor existente como fonte opcional de observação.
- Corrigir `B3-07` (agy primeiro em 6 rotas): continua item separado.

### 0.3 Método

- Mapa de código verificado em `daa3b82` (`arquivo:linha`), leitura de `df47a50` com `git show`, sondas somente leitura no host e pesquisa externa datada de 01/12/2026.
- Dois desenhos independentes foram escritos, um com foco em governança e outro em capacidade. Este documento os consolida escolhendo, seção a seção, o mais forte e incorporando as melhores ideias do outro. Divergências que restaram viraram decisões numeradas (seção 13).
- Nenhum arquivo do repositório foi alterado e nenhum comando git que muda estado foi executado.

### 0.4 Convenções de evidência

| Marca | Significado | Pode sustentar uma concessão de admissão? |
|---|---|---|
| `[COD arquivo:linha]` | Verificado no código em `daa3b82` | Descreve o comportamento atual |
| `[MED]` | Medido neste host em 01/12/2026, somente leitura | Não. É linha de base documental; a admissão sempre remede |
| `[PESQ P-nn]` | Fonte externa (URL na seção 2.3) | Não. Só restringe (por exemplo, requisito mínimo de driver) |
| `[INF]` | Inferência | Não |
| `[EST]` | Estimativa não medida | **Nunca** como capacidade ou disponibilidade (I7, R10) |
| `[PROP]` | Limiar ou padrão proposto, ajustável | Só depois de aprovado (DEC-20) |
| `[V-nn]` | Verificação pendente (Apêndice A) | Não, até ser verificada |
| `[DEC-nn]` | Decisão do operador (seção 13) | — |

Caminhos sem prefixo são relativos a `src/ai_coordinator/`. `CO\` abrevia `D:\ai-memory\coordinator\`.

### 0.5 Posição no modelo de estágios

- A 4D.5.3 é Estágio 5 / Nível 4 (`phase4d5-0-impeditive-policies.md:37`).
- As fases F0–F3 desta especificação cabem no escopo reduzido seguro (Estágios 1–3, `phase4d5-0-impeditive-policies.md:40-42`). Elas são somente leitura, consultivas ou de imposição que só **aperta** limites, com **três afrouxamentos explícitos na F0**, cada um com decisão própria: (1) orçamento de 64 processos para clientes lançados (decisão do operador de 01/12, já em `348e6ae`); (2) DEC-01, que tira os clientes interativos do teto global, mas os coloca num orçamento agregado de CPU e numa admissão sensível à faixa (seção 7.1.1); (3) qualquer orçamento além do 64/16 decidido, como o `terminal` com 64 (DEC-02). O limite de aquisições da máquina (12 por 60 s, contando toda classe) **não** é afrouxado (DEC-28). Nenhuma dessas fases dá capacidade de despacho com escrita em arquivos.
- As fases F4–F6 acrescentam capacidade de execução nova (cargas de GPU, serviço local de inferência, candidato de rota local). Cada uma exige, como critério de entrada da seção 10 (não só como intenção): aprovação própria, reconferência da linha de base de segurança do driver (DEC-14) e revisão de segurança independente sem achados altos, com escopo nos hashes exatos de runtime e modelo e no código novo da fase.

---

## 1. Resumo executivo

1. **SR&P:** cada serviço local (ai-memory, ChatGPT-Web2API, GeminiWeb, OpenCode serve, MCPs stdio, host IPC do Desktop e, no futuro, inferência local) ganha um descritor aprovado pelo operador, uma instância observada com identidade (`pid + create_time`, executável, endereço) e um estado derivado com proveniência e idade. Serviços de vaga única, como o GeminiWeb, passam a ter empréstimo em ordem FIFO e atribuído a um run, em vez do caminho atual "503 busy → cooldown do cliente" `[COD availability.py:100-116]`.
2. **Classes de propriedade** delimitam o que o Core pode fazer com cada serviço: `core_owned` (o Core inicia e para, dentro do próprio Job), `cooperative_external` (o serviço para sozinho e o Core nunca mata), `external_observed` (só observar; é o caso do ai-memory) e `inventory_only`.
3. **HAS:** inventário com fingerprint de dispositivo e homologação vinculada a driver, runtime e modelo; dimensão VRAM **cooperativa** no governor (declaração, limites do framework e conformidade medida por PDH); disjuntor de TDR; e alocação consultiva que registra alternativas e motivos.
4. **Conclusão do HAS para este host hoje: nenhuma GPU é escalonável.** A GTX 750 Ti usa o driver 566.36, abaixo da linha de base de segurança (o release de segurança R580 mais recente; 582.28 e 582.78 já saíram), não tem runtime verificado e é a GPU do monitor. O HD 530 está desabilitado no Windows (código 22) e tem driver em fim de vida. Toda alocação hoje vai para CPU ou remoto, e essa é a resposta correta.
5. **Valor esperado da GPU depois de homologada:** com cerca de 1,0 GiB de folga de VRAM `[EST]`, cabem rerankers e modelos de embedding pequenos. Modelos de texto ficam no limite: o qwen3 0.6B Q4 só cabe com KV cache q8_0 e contexto de ~3k; o Llama 3.2 1B só cabe se o overhead medido em F4 for ≤ ~210 MiB (seção 5.6). O primeiro consumidor proposto são as rotas `triage` e `extract`, em **modo sombra**, só com unidades de entrada reduzida (seção 5.8). Modelos de 1,7B e 3B não cabem.
6. **Governança do desenvolvimento:** classes de atividade, prioridades 0/1/2, fila ordenada por `(priority, first_seen_seq)`, janelas exclusivas (`cpu:heavy`, `disk:D`, `gpu:<id>`) e teto de 1 atividade pesada neste host de 4 núcleos. O Core impõe isso no que ele mesmo lança (`exec` e sondas internas). No harness, a imposição é cooperativa, e isso é declarado explicitamente.
7. **Fundação F0:** classes de lease com orçamento próprio absorvem o 64/16 (já implementado para `launch` em `348e6ae`); clientes interativos saem do teto global, mas ficam num orçamento agregado de CPU e numa admissão sensível à faixa; o limite de 12 aquisições por 60 s continua valendo para a máquina inteira; fencing monotônico; reserva entre os dois bancos com reconciliação só depois de provada a morte do detentor; `request_cancel` deixa de liberar o lease antes de o processo sair; o PID do worker passa a ser anexado ao lease. Operações que ampliam capacidade ou removem proteção exigem prova humana (DEC-27).
8. **Confiança assimétrica:** evidência negativa de qualquer proveniência pode negar ou adiar. Evidência positiva só concede se for medida, fresca e remedida pelo processo que decide. Desconhecido é indisponível (I7).
9. **Nada aqui fecha nem contorna** `B3-01/02/03/04/07/08/09/15`, `P8/P9/P10`, G0–G3, Verify 9/9, `cargo test --locked`, homologação nativa ou revisão independente. A fase F3 é **candidata** a implementar partes de `B3-08`; o fechamento depende da revisão própria de `B3-08`.

---

## 2. Base de evidências

### 2.1 MEDIDO no código (`daa3b82`)

#### 2.1.1 O que existe

| Mecanismo | Onde | Observação relevante para esta especificação |
|---|---|---|
| Faixas `normal`/`elevated`/`restricted`/`critical`/`emergency` com histerese | `governor.py:65-70`, `:247-274` | Teto de concorrência por faixa: `emergency` 0; `restricted` e `critical` 1; `elevated` base//2 (`:277-287`) |
| Teto de CPU do worker por faixa | `governor.py:290-300` | `critical` 25%, `restricted` 50%, `elevated` 65% |
| `GovernorConfig` | `governor.py:95-107` | `max_global_concurrent=4`, profundidade 3, 12 aquisições por 60 s, TTL 300 s, `worker_max_subprocesses=16`, `worker_cpu_cap_pct=75` |
| Banco do governor para toda a máquina | `governor.py:316-332` | `ProgramData\ai-coordinator\global_governor`, com `Users\Public` como alternativa; override só sob pytest (`:306-314`) |
| Tabela de leases | `governor.py:415-432` | `profile`, `activity_weight`, pid e create_time de dono e worker, `delegation_depth`, `parent_lease_id`. Sem fencing e sem classe |
| Reclaim | `governor.py:513-544` | Só libera quando dono **e** worker morreram; processo vivo renova (`:530-531`) |
| Ordem de negação | `governor.py:672-714` | `cascade_depth_exceeded` → `rate_limit_exceeded` → `saturation_emergency` → `heavy_activity_blocked` (`restricted`/`critical`) → `concurrency_limit` → `ram_reservation_limit` |
| Limite de taxa | `governor.py:678-689` | Conta eventos `acquired` de **todas** as aquisições, inclusive `launch` |
| Sonda L2 antes do `BEGIN IMMEDIATE` | `governor.py:607-608`, `:365-387` | Consultiva; nunca nega; falha vira `unknown` |
| Rebalanceamento de CPU | `governor.py:789-821` | Teto da faixa dividido pelo número de **todos** os leases ativos, mínimo 5%; grava `last_band` a cada chamada |
| `launch` | `cli.py:720-779` | Lease de perfil `client`, peso `medium`; orçamento de processos vem do lease (`:771-779`, `:792-795`) |
| `_run_under_lease` | `cli.py:782-837` | Só aperta o orçamento (`:794`). Sequência fail-closed: suspenso → atribui ao Job → confirma nascimento → `attach_worker` → retoma (`:807-819`) |
| `governed_exec` | `cli.py:846-903` | Peso `heavy`, perfil `dev-exec`; corrida com backoff de 2 s, ×1,5, até 15 s (`:878-897`) |
| `run_worker` | `cli.py:162-459` | Faixa lida do `last_band` armazenado (`:231-232`); `max_processes` = `worker_max_subprocesses` (`:236`) |
| Job Object | `process.py:394-445` | Memória, ActiveProcessLimit, tempo de CPU, prioridade; taxa de CPU fail-closed (`:441-444`). Sem afinidade, sem I/O, sem GPU |
| `ProcessSupervisor.spawn` | `process.py:1403-1487` | Cria Job só para `role=="worker"` (`:1479`) |
| Health | `availability.py:25-186`, `:474-491` | Aprende só depois da falha: "fora do ar" → 600 s; cota → 1800 s; sucesso vale 600 s (`:254`) |
| Roteamento heterogêneo | `heterogeneous.py` | Consultivo; `_hardware_satisfies` rejeita capacidade desconhecida (`:141-160`); `probe_local_hardware` lê só `memory.total` via nvidia-smi (`:378-394`); nenhum módulo do Core o importa (busca em `src/ai_coordinator/*.py`) |
| Migração implícita do `Store` | `storage.py:1129-1147` | `ALTER TABLE runs ADD COLUMN` em toda abertura do `Store`; qualquer coluna nova em `runs` migraria o `coordination.sqlite` compartilhado sem comando explícito |
| Tabela de eventos do governor | `governor.py:439-448` | `band`, `cpu_used_pct`, `ram_used_pct` e `active_leases` são `NOT NULL`; não há coluna de `lease_id` nem de classe (o `acquired` grava só `lease=<id>` em `detail`) |
| Telemetria de GPU do Desktop | `desktop/ipc/collector.py:495-512` | GPU% é o máximo entre **todos** os adaptadores; sem contador de VRAM |
| Mediação loopback | `tool_broker.py:11` | Docstring: "loopback mediation for sandboxed workers" |
| Adaptadores de embedding e rerank | `openrouter/adapters.py:360`, `:432` (classes) | Servem só ao runner OpenRouter 4C.1. A chamada `self.transport.dispatch(modality, payload)` fica em `:322`, depois da validação de catálogo e payload pelo CostGuard (`:264-270`) |
| Proveniência de métricas | `telemetry.py:31-43` | `MetricProvenance` aceita só `measured`, `estimated` e `unknown`; `validate()` recusa qualquer outro valor; usada por `baseline_runner.py` |
| Autenticação humana existente | `human_workspace.py:279`, `:295` | `issue_session_token` exige a chave do supervisor e recusa `AI_COORDINATOR_ROLE=worker`; `verify_principal` confere o principal humano e o token de sessão |

#### 2.1.2 O que não existe nesta branch

- `resource_fingerprint.py` e os tipos ATB `HARDWARE_SWITCH`, `SERVICE_REUSE`, `QUOTA_PAUSE` e `RESOURCE_PAUSE`. Eles estão em `df47a50`, que não foi integrado; aqui os tipos ATB param em `COMPROMISED_CONTEXT` `[COD atb.py:18-26]`.
- A decisão de 01/12 (64/16): em `daa3b82`, nenhuma linha de código a implementa (`lab/4d53-coordinator-budget` aponta para `daa3b82`, e o worktree dela está limpo). Depois da leitura, `348e6ae` implementou a parte de `launch` (ver a nota do cabeçalho); classes de lease, orçamento por classe e a divisão de CPU continuam inexistentes.
- Registro de serviços, dimensão GPU, fila, fencing e os recursos `exclusive_window`, `agent_slot` e `quota_budget` `[COD resource_ledger.py:65-71]`.
- As operações G0 `resources.status` e `quota.status` `[COD gateway.py:30-75]`.

#### 2.1.3 Defeitos encontrados na verificação

| ID | Defeito | Evidência | Efeito | Correção (seção 7.1.6) |
|---|---|---|---|---|
| DF-1 | Reserva não atômica entre os dois bancos | O governor abre conexão própria quando o caminho difere de `coordination.sqlite` (`governor.py:350-359`) e faz commit do próprio `BEGIN IMMEDIATE` (`:609-625`). `Store.reserve` adquire o lease dentro da transação de coordenação (`storage.py:1455`, `:1478-1485`) e depois faz `mkdir`, `write_text` e `INSERT runs` (`:1490-1507`) | Se um desses passos falhar, a coordenação desfaz e o lease fica. Como o dono está vivo, o reclaim renova o lease. A vaga vaza até o processo sair. Contradiz "atômica na mesma transação" (`phase4d5-0-architecture.md:161`) | C0 |
| DF-2 | `request_cancel` libera cedo | `storage.py:1644` libera antes de checar estado terminal e antes da saída do processo; o commit é na conexão própria do governor (`governor.py:786-787`) | Um cancelamento recusado (run terminal) ainda libera a vaga. Contradiz `governor.py:530-531` e a política 6.2 | C1 |
| DF-3 | PID do worker nunca é anexado | `attach_worker` só é chamado em `cli.py:817` | A vivacidade do worker depende só do processo dono | C2 |
| DF-4 | Leases de worker indistinguíveis | `Store.reserve` não passa perfil, e o lease fica `default` (`governor.py:598`) | Sem classe e sem atribuição | C3 |
| DF-5 | Divisão de CPU conta todos os leases | `governor.py:798-808`; clientes interativos rodam sob o teto de worker (`cli.py:796-806`) | Uma sessão de coordenador ociosa reduz à metade o teto de CPU de todos os workers | C5 |
| DF-6 | Banco do governor menos durável que a política | `synchronous=NORMAL` (`governor.py:357`), contra `FULL` para commits críticos (política 6.4) | Concessão perdida em queda de energia ou do SO | C6 |
| DF-7 | Escrita por segundo no banco da máquina | `rebalance_active_job` grava `last_band` a cada 1 s por job (`governor.py:794-797`; `cli.py:821-827`); contenção resolvida por `busy_timeout` de 20 s (`:358`) | Qualquer telemetria nova nesse banco precisa de limite de escrita | C5 |
| DF-8 | Worker admitido com dados velhos | Faixa armazenada em vez de medida (`cli.py:231-232`); reserva com peso fixo `medium` e sem RAM (`storage.py:1450`, `:1478-1485`) | A admissão do worker não reflete a carga atual | C4 |

### 2.2 MEDIDO no host (01/12/2026, somente leitura, sem administrador)

| Item | Valor medido | Fonte |
|---|---|---|
| CPU | Intel Core i5-6400, 4 núcleos / 4 threads (sem SMT), 2,7 GHz, L3 6 MiB | `Win32_Processor`. AVX2 vem da especificação da Intel `[PESQ P-16]`, não do CIM (o `Win32_Processor` não tem esse campo) |
| RAM | 2 × 16 GiB DDR4-2133; 31,9 GiB visíveis; 15,3 GiB livres no instante; paginação com 26.630 MB usados e 10.900 MB disponíveis | `Win32_PhysicalMemory`, `Win32_OperatingSystem`, dxdiag |
| SO | Windows 11 Pro 21H2, build 22000; sem hipervisor | `Win32_OperatingSystem`, `Win32_ComputerSystem`. "Sessão sem administrador" vem da nota de pesquisa da sessão, não do CIM |
| Discos | C: 32,8 GB livres; D: 1.203,6 GB livres, HDD compartilhado com os benchmarks do AI Memory (`phase4d5-0-impeditive-policies.md:93`) | sonda; documentação |
| GTX 750 Ti | Maxwell, CC 5.0, PCIe Gen3 x16; 2048 MiB, dos quais 49 MiB reservados pelo driver (dxdiag: 1999 MB dedicados) | `nvidia-smi -q`, dxdiag |
| Papel da 750 Ti | É a GPU do monitor (`Display Active: Enabled`), com 14 processos C+G da área de trabalho. Leituras de memória em ociosidade, por fonte: nvidia-smi `memory.used` 604, 629 e 679 MiB em amostras distintas; PDH `GPU Adapter Memory` dedicada 684,6 MiB (com 8–9% de utilização) | nvidia-smi, PDH |
| Driver NVIDIA | 566.36 (Windows 32.0.15.6636, de 03/12/2024), WDDM 3.0; "CUDA Version 12.7" é o máximo que o driver suporta; `nvcuda.dll` e `nvml.dll` presentes | nvidia-smi, `Win32_VideoController`, `Test-Path` |
| Energia e temperatura | Limite 38,5 W; P8 ocioso a 1,1–1,3 W; 35 °C; alvo 80 °C, desaceleração 96 °C, desligamento 101 °C | `nvidia-smi -q` |
| Escalonamento e TDR | HAGS desligado (driver "AlwaysOff"); sem overrides de TDR; **preempção de gráficos e de compute na granularidade DMA** na 750 Ti (`Graphics/Compute Preemption: DMA`): um dispatch de compute em execução não é preemptado, e a composição da área de trabalho espera por ele | dxdiag; registro sem `HwSchMode` |
| Vulkan | Instância 1.3.290; só a 750 Ti enumera (API 1.3.289, driver 566.36) | `vulkaninfo --summary` |
| OpenCL | ICDs NVIDIA e Intel registrados nas chaves de classe de vídeo; clinfo ausente; nada enumerado | registro |
| HD 530 | **Desabilitado** (`ConfigManagerErrorCode 22`, `CM_PROB_DISABLED`); driver 31.0.101.2111 de 19/07/2022. O segundo monitor aparece pelo adaptador básico só de vídeo da Microsoft (vendor 0x1414) | `Win32_VideoController`, `Get-PnpDevice`, dxdiag |
| Runtimes de inferência | Nenhum: ollama, llama-server, lms, koboldcpp, whisper, nvcc, CUDA Toolkit, OpenVINO, torch, onnxruntime-gpu/directml e pynvml ausentes | `where.exe`, `Test-Path`, `pip list` |
| Python do sistema | 3.14.5 (`D:\Programas\Python314`); onnxruntime 1.32.0 só com CPU (no site do usuário); psutil 7.2.2; pywin32 312. **Medido no Python do sistema, não no runtime do Core** | `pip`, `import` |
| Runtime do Core | O venv `ai-coordinator-runtime-v061` tem pywin32 312 e **não tem psutil**; `pyproject.toml` declara só `cryptography` (MCP opcional), então nem pywin32 nem psutil são dependências declaradas | listagem de `site-packages`; `pyproject.toml` |
| NVML por processo | "Not available in WDDM driver model"; Accounting desligado | `nvidia-smi -q` |
| PDH (sem administrador) | Lidos com amostra: `GPU Engine`, `GPU Adapter Memory`, `GPU Local/Non Local Adapter Memory`. Só listado, sem amostra por processo: `GPU Process Memory` (por PID), pendente de `[V-21]` | `Get-Counter -ListSet`, `Get-Counter` |
| Amostra PDH | LUID `0x00010bb8` = 750 Ti (dedicada 684,6 MiB contra 679 MiB do nvidia-smi; compartilhada 41,7; committed 807,8). LUID `0x00010b41`: 5 motores `3d`, 0 dedicada, provável adaptador básico (não provado) | `Get-Counter` |
| ai-memory | Sem listener em `127.0.0.1:49374`; última execução em 27/11/2026 11:40:40 com resultado `0xC000013A`; nenhum componente do Core notou | `Get-ScheduledTask`, `Get-NetTCPConnection` |
| Pontes web | `ChatGPT-Web2API` sob demanda, última execução em 29/10/2026 (resultado 0); `GeminiWeb` sob demanda, última em 17/11/2026 | `Get-ScheduledTask` |
| Servidor de modelo local | Nenhum listener em 11434 nem 1234 | `Get-NetTCPConnection` |

**Não foi possível medir:** plataformas OpenCL (sem clinfo); capacidade de compute do HD 530 (desabilitado); VRAM por processo via NVML (bloqueada pelo WDDM; o contador PDH por processo existe, mas não foi amostrado por processo); vazão real em CUDA, Vulkan ou inferência (executar kernels e modelos estava fora do escopo); DirectML; voltagem e temperatura de memória da GPU. Todos os números são amostras únicas, não séries temporais.

### 2.3 PESQUISADO (fontes externas consultadas em 01/12/2026)

| # | Fato | Fonte |
|---|---|---|
| P-01 | Drivers Game Ready para Maxwell, Pascal e Volta terminaram em outubro de 2025. R580 é o último ramo. A imprensa cita drivers trimestrais só de segurança até outubro de 2028 (582.28 em jan/2026; 582.78) | https://www.techpowerup.com/345836/nvidia-releases-geforce-security-update-driver-582-28-for-legacy-gpus ; https://www.tweaktown.com/news/113845/nvidia-releases-new-security-driver-for-gtx-750-through-gtx-10-series-gpus/index.html ; https://techspot.com/news/108523-nvidia-drop-driver-support-maxwell-pascal-volta-gpus.html |
| P-02 | R580 é "o ramo final que suporta GPUs anteriores a CC 7.5", LTS por 3 anos; recomendação para essas GPUs: CUDA 12.9 + R580 | https://developer.nvidia.com/blog/navigating-gpu-architecture-support-a-guide-for-nvidia-cuda-developers |
| P-03 | CUDA 12.8 e 12.9 ainda geram sm_5x (depreciado). CUDA 13.0 removeu a compilação offline e as bibliotecas para CC < 7.5 | https://docs.nvidia.com/cuda/archive/12.9.0/cuda-toolkit-release-notes/index.html ; https://docs.nvidia.com/cuda/archive/13.0.0/cuda-toolkit-release-notes/ |
| P-04 | PyTorch 2.14 é a última versão com wheel (cu126) que roda em Maxwell | https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432 ; https://dev-discuss.pytorch.org/t/cuda-toolkit-version-and-architecture-support-update-maxwell-and-pascal-architecture-support-removed-in-cuda-12-8-and-12-9-builds/3128 |
| P-05 | llama.cpp só acrescenta `50-virtual` com CUDA < 13 ("50 == Maxwell, lowest CUDA 12 standard") | https://raw.githubusercontent.com/ggml-org/llama.cpp/master/ggml/src/ggml-cuda/CMakeLists.txt |
| P-06 | Release b12774 (26/11/2026): `win-cuda-12.4-x64`, `win-cuda-13.5-x64`, `win-vulkan-x64`, `win-sycl-x64`, `win-openvino`, `win-cpu`. O job de release Windows não define `CMAKE_CUDA_ARCHITECTURES` e usa `GGML_NATIVE=OFF` | https://github.com/ggml-org/llama.cpp/releases/tag/b12774 ; https://raw.githubusercontent.com/ggml-org/llama.cpp/master/.github/workflows/release.yml |
| P-07 | Cache de JIT do CUDA: 256 MiB nas docs antigas, 1 GiB no guia atual, com despejo quando cheio | https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/environment-variables.html ; https://developer.nvidia.com/blog/parallelforall/cuda-pro-tip-understand-fat-binaries-jit-caching/ |
| P-08 | llama.cpp com CUDA em Maxwell CC 5.2 (Tesla M40: Llama 2 7B Q4_0, pp512 283 / tg128 38 t/s) e com Vulkan em Maxwell (GTX 980: 186/34; M40: 92/39). Não há resultado publicado para CC 5.0 | https://github.com/ggml-org/llama.cpp/discussions/15013 ; https://github.com/ggml-org/llama.cpp/discussions/10879 |
| P-09 | Ollama: CC 5.0–6.2 exigem driver ≥ 570; a GTX 750 Ti está listada; iGPU é instável em sistemas mistos e a correção é `GGML_VK_VISIBLE_DEVICES` | https://docs.ollama.com/gpu |
| P-10 | Ollama: preset `cuda_v12` no Windows tem só PTX para Maxwell; `cuda_v13` começa em 75; Vulkan ligado por padrão desde 0.30; variáveis `OLLAMA_GPU_OVERHEAD`, `OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL`, `OLLAMA_KEEP_ALIVE`, `OLLAMA_CONTEXT_LENGTH`, `OLLAMA_KV_CACHE_TYPE`, `OLLAMA_MAX_QUEUE`, `OLLAMA_HOST` | https://raw.githubusercontent.com/ollama/ollama/main/llama/server/CMakePresets.json ; https://raw.githubusercontent.com/ollama/ollama/main/envconfig/config.go ; https://ollama.com/blog/improved-performance-and-model-support-with-gguf |
| P-11 | Tamanhos de download: llama3.2 1B Q4_K_M 808 MB (Q8_0 1,3 GB), 3B Q4_K_M 2,0 GB; qwen3 0.6B 523 MB (Q8_0 832 MB), 1.7B 1,4 GB, 4B 2,6 GB | https://ollama.com/library/llama3.2/tags ; https://ollama.com/library/qwen3/tags |
| P-12 | Embeddings: all-minilm 22M/33M, embeddinggemma 300M, mxbai-embed-large 335M, bge-m3 567M, qwen3-embedding 0.6B. Reranker bge-reranker-v2-m3 GGUF: Q4_K_M 438 MB, Q8_0 636 MB, F16 1,16 GB, servido por `llama-server --reranking` | https://ollama.com/search?c=embedding ; https://huggingface.co/gpustack/bge-reranker-v2-m3-GGUF ; https://huggingface.co/YorkieOH10/bge-reranker-v2-m3-Q8_0-GGUF |
| P-13 | whisper.cpp em memória: tiny ~273 MB, base ~388 MB, small ~852 MB, medium ~2,1 GB, large ~3,9 GB; backends CUDA e Vulkan, OpenVINO só no encoder | https://github.com/ggml-org/whisper.cpp |
| P-14 | Análogo de GPU: Quadro P1000 (640 núcleos, 82 GB/s), Llama 2 7B Q4_0 pp512 183 / tg128 14 t/s. A 750 Ti tem 86,4 GB/s | https://github.com/ggml-org/llama.cpp/discussions/15013 ; https://www.nvidia.com/en-us/geforce/graphics-cards/geforce-gtx-750-ti/specifications |
| P-15 | Âncora de CPU: i7-8550U com 4 threads, Llama 2 7B Q4_0 pp512 13,4 / tg128 5,6 t/s; a iGPU UHD 620 via OpenCL foi mais lenta que a CPU | https://www.mgroeber.de/benchmarking-llamacpp-on-legacy-hardware-2.html |
| P-16 | i5-6400: banda máxima de memória 34,1 GB/s | https://www.intel.com/content/www/us/en/products/sku/88185/intel-core-i56400-processor-6m-cache-up-to-3-30-ghz/specifications.html |
| P-17 | Gráficos Intel de 6ª geração: suporte legado em 27/07/2022, fim de vida em 30/12/2022; último driver 31.0.101.2115, sem correções de segurança | https://www.intel.com/content/www/us/en/support/articles/000091662/graphics.html ; https://www.intel.com/content/www/us/en/download/762755/intel-6th-10th-gen-processor-graphics-windows.html |
| P-18 | HD 530: Gen9 GT2, 24 EU, ~365 GFLOPS FP32 | https://techpowerup.com/gpu-specs/hd-graphics-530.c2789 |
| P-19 | SYCL do llama.cpp cobre iGPUs de 11ª geração em diante e avisa que menos de 80 EU é "provavelmente lento"; o backend OpenVINO foi validado só em Lunar Lake e Panther Lake | https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/backend/SYCL.md ; https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/backend/OPENVINO.md |
| P-20 | DirectML está em "sustained engineering"; Windows ML exige Windows 11 24H2 (build 26100) | https://learn.microsoft.com/windows/ai/directml/dml ; https://blogs.windows.com/windowsdeveloper/2025/09/23/windows-ml-is-generally-available |
| P-21 | Windows 11 21H2 (Home/Pro) sem serviço desde 10/10/2023; KB5031358 é a última atualização | https://learn.microsoft.com/en-us/lifecycle/announcements/windows-11-21h2-end-of-servicing ; https://support.microsoft.com/kb/5031358 |
| P-22 | NVML: `usedGpuMemory` por processo é N/A sob WDDM ("o KMD do Windows gerencia toda a memória") | https://docs.nvidia.com/deploy/nvml-api/structnvmlProcessInfo__t.html |
| P-23 | `D3DKMTQueryStatistics` é "reservado para uso do sistema; não use" | https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/ns-d3dkmthk-d3dkmt_querystatistics |
| P-24 | `SetVideoMemoryReservation` é só uma dica de memória mínima ao SO e não limita outros processos; `VK_EXT_memory_budget` informa orçamento por heap do processo chamador | https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/nf-dxgi1_4-idxgiadapter3-setvideomemoryreservation ; https://registry.khronos.org/vulkan/specs/1.3-extensions/man/html/VK_EXT_memory_budget.html |
| P-25 | Desde o driver 536.40, alocação CUDA no Windows pode transbordar para a RAM do sistema (lentidão em vez de falta de memória); desligável em "CUDA - Sysmem Fallback Policy" (fontes secundárias) | https://forums.developer.nvidia.com/t/cudamalloc-with-sysmem-fallback/347791 ; https://docs.cognex.com/deep-learning_400/web/EN/deep-learning/Content/Topics/optimization/gpu-disable-shared.htm |
| P-26 | TDR: `TdrDelay` 2 s, `TdrDdiDelay` 5 s, `TdrLimitCount` 5 em `TdrLimitTime` 60 s; acima disso, bugcheck. Usuários e aplicações não devem alterar essas chaves | https://learn.microsoft.com/en-us/windows-hardware/drivers/display/tdr-registry-keys |
| P-27 | Sob WDDM, `cudaErrorLaunchTimeout` costuma indicar TDR (fórum) | https://forums.developer.nvidia.com/t/display-driver-stopped-responding-and-has-recovered-wddm-timeout-detection-and-recovery/15056 |
| P-28 | Build que omite a arquitetura falha com "no device code" | https://github.com/ggml-org/llama.cpp/issues/7055 |

### 2.4 ESTIMATIVAS E HIPÓTESES

Estimativas nunca valem como capacidade nem como disponibilidade (I7, R10). Elas servem só para dimensionar o plano; os valores reais vêm da fase F4.

| Item | Valor | Base |
|---|---|---|
| Folga de VRAM com o monitor na 750 Ti | ~1,0 GiB | `[EST]` 1999 − 685 − 300 MiB (seção 5.6) |
| Ganho de VRAM se o monitor sair da 750 Ti | +~0,6 GiB | `[INF]` uso atual da área de trabalho |
| Contexto CUDA e buffers de compute | 150–300 MiB | `[EST]` |
| KV cache f16 por token | Llama 3.2 1B ~32 KiB (128 MiB a 4k); Qwen2.5 1.5B ~28 KiB (112 MiB a 4k); Qwen3 0.6B, Qwen3 1.7B e Llama 3.2 3B ~112 KiB (448 MiB a 4k; o 0.6B tem as mesmas 28 camadas, 8 cabeças KV e `head_dim` 128 do 1.7B). KV q8_0 ≈ 0,53 × f16 | `[INF]` configurações públicas dos modelos |
| Tokens de uma unidade textual máxima | entrada de 8000 caracteres ≈ 2.000–2.700 tokens; saída de 1600 caracteres ≈ 400–530 tokens; total com o prefixo do worker ≈ 2,5k–3,3k tokens | `[EST]` 3–4 caracteres por token em pt-BR |
| Vazão na 750 Ti | 1B Q4_K_M: pp 400–800, tg 40–60 t/s; 1.5B: tg 25–40; 3B com offload parcial: tg 8–12 | `[EST]` escalonado por banda (P-14) |
| Vazão no i5-6400 | 1B Q4_K_M: pp 50–90, tg 15–22 t/s; 3B: pp 20–30, tg 6–9 | `[EST]` (P-15, P-16) |
| Ganho relativo da GPU | processamento de prompt ~5–10×, geração ~2–3× | `[INF]` |
| Partida do ai-memory após crash | ~24 min (19m27s + 5m20s), medido uma vez | `phase4d-roadmap.md:702` |

As hipóteses de comportamento (permissões, atribuição de LUID, JIT, isolamento dos serviços) estão no registro de verificações do Apêndice A. Nenhuma fase depende de uma hipótese sem que a verificação correspondente seja critério de entrada.

---

## 3. Termos

- **Lease:** linha no banco do governor que concede uma vaga de execução governada. Fica vinculada à identidade de processo (`pid + create_time`) do dono e, quando anexado, do worker.
- **Classe de lease:** categoria do lease (`coordinator_client`, `worker`, `dev_exec`, `terminal`, `service_host`, `legacy`) com orçamento próprio de processos, concorrência, CPU e sublimite de taxa dentro do limite da máquina (seção 7.1.1).
- **Operação de ampliação:** comando que aumenta capacidade ou remove proteção (aumentar orçamento, limpar quarentena, aprovar descritor ou homologação, prioridade 0, `enforce` de chave que concede capacidade, migração). Exige prova humana (seção 7.1.8).
- **Faixa (band):** nível de saturação da máquina por CPU e RAM: `normal`, `elevated`, `restricted`, `critical` ou `emergency`.
- **Banco do governor:** SQLite único da máquina em `ProgramData\ai-coordinator\global_governor`, compartilhado por todos os worktrees e raízes de coordenação.
- **`root_id`:** SHA-256 da raiz de coordenação resolvida; identifica qual `coordination.sqlite` é dono de um lease.
- **Job Object:** contêiner do kernel do Windows que limita número de processos, memória e taxa de CPU. Com `KILL_ON_JOB_CLOSE`, fechar o handle mata a árvore inteira.
- **Token de fencing:** inteiro estritamente crescente emitido a cada concessão. Um detentor vencido que apresenta token velho é recusado no efeito colateral (política 6.1).
- **Ticket:** posição de um pedido na fila justa, ordenada por `(effective_priority, first_seen_seq)`.
- **Janela exclusiva:** recurso de uso exclusivo no escopo do host, como `cpu:heavy`, `disk:D` ou `gpu:<device_id>`.
- **Serviço:** processo local de longa duração de que o Core depende, com endpoint loopback ou stdio.
- **Descritor de serviço:** declaração aprovada pelo operador do que um serviço pode ser (endpoint, identidade, capacidade, partida).
- **Instância:** processo observado que afirma ser o serviço.
- **Empréstimo (borrow):** uso de uma vaga de concorrência de um serviço por um run, filho do lease governado desse run.
- **Pool:** conjunto de instâncias e vagas de um serviço, com política de reuso e de aquecimento.
- **Partida a frio:** tempo entre o pedido de partida e o serviço ficar pronto, sem instância quente.
- **VRAM:** memória da GPU.
- **WDDM:** modelo de driver de vídeo do Windows; nele, o Windows, e não a NVIDIA, gerencia a memória da GPU.
- **TDR (Timeout Detection and Recovery):** o Windows reinicia a GPU cujo trabalho bloqueia por mais de 2 s. Mais de 5 TDRs em 60 s derrubam a máquina (P-26), e os TDRs causados pela própria área de trabalho contam no mesmo limite. Aparece no log System como evento 4101 do provedor `Display`, cuja mensagem cita o `nvlddmkm` `[INF]`, `[V-07]`.
- **Preempção DMA:** granularidade de preempção em que um dispatch de GPU já submetido roda até o fim; na 750 Ti, a área de trabalho espera o dispatch terminar (seção 2.2).
- **HAGS:** escalonamento de GPU acelerado por hardware; desligado e não suportado neste host.
- **NVML:** biblioteca de gerenciamento da NVIDIA (`nvml.dll`), a mesma que o nvidia-smi usa.
- **PDH:** contadores de desempenho do Windows; `GPU Process Memory` dá VRAM por processo.
- **LUID:** identificador local do adaptador usado nas instâncias PDH; vale dentro de um boot.
- **CC (compute capability):** geração de arquitetura CUDA; a 750 Ti é 5.0 (Maxwell).
- **PTX e JIT:** código de GPU distribuído em forma portátil e compilado pelo driver no primeiro uso.
- **KV cache:** memória de atenção por token de um LLM; cresce com o contexto.
- **pp / tg:** velocidade de processamento de prompt e de geração de tokens, em tokens por segundo.
- **Sysmem fallback:** o driver transborda alocações da GPU para a RAM do sistema, trocando falta de memória por lentidão.
- **Fingerprint de dispositivo:** hash de `(device_id, driver_version, compute_capability, vram_total_mib)`. Qualquer mudança invalida a homologação.
- **Homologação de dispositivo:** registro aprovado pelo operador que vincula fingerprint, hash do runtime, hash do modelo e perfil de execução a medições (VRAM de pico, latência, ganho contra CPU).
- **Modo sombra:** o trabalho roda depois do resultado da rota primária, em prioridade 2, e sua saída é só registrada e comparada, nunca consumida.
- **Admissível:** o que cabe agora, medido agora; nunca o total nominal.

---

## 4. Service Registry & Pool (SR&P)

### 4.1 Propósito

1. **Responder antes do despacho, e não depois da falha,** para cada serviço: se existe, quem é o dono, onde escuta (só loopback), se o processo que escuta é mesmo o serviço, em que estado está, quanto custa iniciar e quantos usuários simultâneos aceita. Hoje a saúde só é aprendida depois da falha, por casamento de texto ("fora do ar", `availability.py:100-106`), e a queda do ai-memory desde 27/11 passou despercebida `[MED]`.
2. **Tirar a partida a frio de dentro do timeout do worker.** A ponte do ChatGPT pode gastar 60 s de um orçamento de 140 s iniciando o serviço, ou seja, 43% `[COD CO\chatgpt_web_bridge.py:23-25]`.
3. **Dar visibilidade a serviços que hoje estão fora da autoridade do governor**: o snapshot é `governed_processes_only` (`governor.py:88`), e a partida por `schtasks /run` acontece sob o svchost, fora de qualquer Job (`CO\chatgpt_web_bridge.py:74`).
4. **Dar a serviços de vaga única um empréstimo ordenado e atribuído**, em vez de "503 busy → cooldown do cliente".
5. **Produzir as entradas `service_identity_verified` e `service_lease_verified`** que o gate ATB `SERVICE_REUSE` espera (`df47a50:atb.py:115-118`).
6. **Ser o produtor da liberação de serviços ociosos** (K.3.4, `phase4d-roadmap.md:834`).

### 4.2 Não objetivos específicos

- Não é um gerenciador geral de processos, nem serviço Windows, nem daemon permanente. Assim como o ATB, é um protocolo, e não um daemon (`docs/atb-specification.md:10`).
- Não assume a propriedade de serviços externos. O ai-memory pertence à Frente C (tarefa `52e09fb9b0f24a91`). As pontes web mantêm a própria lógica de partida e parada. O Core nunca conecta na porta CDP 19222.
- Nunca usa um endpoint de completion como sonda.
- Não altera a ordem das rotas (`B3-07` continua separado).

### 4.3 Classes de propriedade

| Classe | O Core pode iniciar? | O Core pode parar? | Contenção | Lease | Membros |
|---|---|---|---|---|---|
| `core_owned` | Sim, depois de admitido | Sim, só o próprio Job | Job Object com `KILL_ON_JOB_CLOSE` | Lease `service_host` (processos, RAM, VRAM) | Proposto: `localinfer-nv0` (fase F5) |
| `cooperative_external` | Só pelo caminho sob demanda que o próprio serviço já oferece (a tarefa agendada que as pontes já disparam), e só se DEC-09 aprovar | Não. O serviço para sozinho por ociosidade; o Chrome do Gemini só fecha por `Browser.close` | Nenhuma (pai é o svchost) | Nenhum; RSS só observado | `chatgptweb`, `geminiweb` |
| `external_observed` | Não (DEC-08) | Não | Nenhuma | Nenhum | `ai-memory` |
| `inventory_only` | Não se aplica | Não se aplica | Não se aplica | Nenhum | MCPs stdio (`ai-coordinator-mcp`, G0), host IPC do Desktop, serviço do OpenCode (desabilitado desde 20/10) |

### 4.4 Entidades e onde os dados vivem

| Entidade | O que é | Onde vive |
|---|---|---|
| `ServiceDescriptor` | O que o serviço **pode** ser. É política: decide quais endpoints recebem prompts e tokens Bearer | `CO\services.json`, ao lado de `routes.json`, com ACL restrita ao usuário (como os `config.json` dos serviços) |
| Cache do descritor | `definition_rev`, `definition_sha256` aprovado, quem aprovou e quando | Banco do governor (`srp_descriptor_cache`) |
| `ServiceInstance` | Processo observado que afirma ser o serviço | Banco do governor (`srp_instance`) |
| `ServiceObservation` | Resultado de sonda com data, fonte e proveniência | Banco do governor (`srp_observation`) |
| Estado do serviço | Derivado de observações frescas. O banco guarda só um cache para exibição; a admissão sempre re-deriva | Calculado |
| `ServiceBorrow` | Empréstimo de uma vaga, filho do lease governado do run | Banco do governor (`srp_borrow`) |

**Por que o descritor não fica no banco do governor.** O banco da máquina fica em `ProgramData` e pode ser gravável por outras contas locais `[V-02]`. Um endpoint adulterado redirecionaria prompts e tokens. Por isso o descritor fica no arquivo do operador com ACL do usuário, e o banco guarda só o hash aprovado. Se o hash do arquivo e o do cache divergirem, todos os serviços do arquivo viram `unapproved` até o operador reaprovar. Depois de `B3-04`, a alternativa é guardar o descritor no banco com envelope de aprovação humana autenticada (DEC-05).

**Limite da ACL.** `CO\` é gravado o tempo todo por agentes que rodam sob a mesma conta do usuário, inclusive os harnesses dentro dos Jobs `coordinator_client`. A ACL do usuário protege contra outras contas, não contra esses agentes. Por isso a proteção real é o hash aprovado, e **aprovar ou reaprovar um descritor é operação de ampliação**: exige prova humana pelo mecanismo existente `human_workspace.verify_principal` (`human_workspace.py:295`) e é recusada para chamador dentro de Job governado ou com lease (seção 7.1.1, "Operações que ampliam", DEC-27). Um agente pode editar `services.json`, mas a edição só deixa os serviços `unapproved`.

**Por que o estado de runtime fica no banco do governor.** A admissão de vagas de serviço, VRAM e orçamento de classe precisa ser atômica com o lease (mesmo `BEGIN IMMEDIATE`), e portas e dispositivos são da máquina inteira. Nada disso vai para `coordination.sqlite` (P8, `phase4d5-0-architecture.md:62`). A arquitetura descreve essa atomicidade no `ResourceLedger` (`phase4d5-0-architecture.md:156-161`); pôr os recursos de escopo do host no banco do governor é o desvio proposto em DEC-10 e DEC-26.

### 4.5 Descritor de serviço (`services.json`)

```text
ServiceDescriptor {
  service_id: slug                          # ex.: "geminiweb"
  definition_rev: int (monotônico)          # sha256 do JSON canônico vai para srp_descriptor_cache
  status: draft | approved | retired
  ownership: core_owned | cooperative_external | external_observed | inventory_only
  kind: mcp_http | web_bridge_http | inference_http | stdio_mcp | desktop_ipc
  owner_ref, doc_ref                        # tarefa ou projeto dono; LEIA-ME:linha
  endpoint: {host: "127.0.0.1" | "::1" (literal), port: 1024..65535 | null (efêmera, por instância), path}
  sensitive_ports: [{port, rule: never_probe | must_not_listen_when_idle}]
  start: {method: none | scheduled_task:<nome> | pool_host, may_core_start: bool = false}
  stop:  {method: none | self_idle | job_close, force_kill_forbidden: bool}
  health: {kind: tcp_listen | http_get, path, expect_status, timeout_ms (<= 2000),
           active_probe_allowed: bool = false}
  identity: {exe_path_glob, process_name, same_user: true, image_sha256?}   # hash obrigatório em core_owned
  artifacts: {model_path?, model_sha256?}                                   # obrigatório em inferência core_owned
  auth: {mode: none | bearer_file, secret_ref: caminho (nunca o valor), secret_never_in_argv: true}
  capacity: {max_instances: 1, min_warm: 0, max_concurrency,
             isolation: per_request_stateless | per_conversation | shared_state,
             side_effect_free: bool,
             rate_policy: {min_interval_s, jitter_model, daily_cap, pause_on[], provenance: declared_by_doc}}
  lifecycle: {startup_declared: {p95_s, max_s, provenance}, jit_first_start_budget_s,
              idle_ttl_s, self_managed_stop: bool}
  resources_declared: {ram_mib, vram_mib, device_class, cpu_threads, homologation_ref?}
  consumers: {clients[], routes[], explicit_only: bool}
  data: {personal_account: bool, no_secrets_in_prompts: bool}
  trust: {can_write_files: false, tools: false, egress: none | provider_via_browser}
}
```

**Validação na carga (recusa com motivo):**
- `endpoint.host` diferente dos literais `127.0.0.1` ou `::1` (nomes de host, endereços de LAN e `0.0.0.0` são recusados).
- Porta fora de 1024–65535, ou porta sensível igual à porta do endpoint.
- Qualquer campo com valor que pareça segredo em vez de caminho (`secret_ref` precisa ser caminho de arquivo existente com ACL do usuário; nenhum outro campo aceita valores com padrão de token).
- `core_owned` sem `identity.image_sha256` ou, em inferência, sem `artifacts.model_sha256`.
- `may_core_start=true` em classe diferente de `core_owned`, a menos que DEC-08/DEC-09 tenham aprovado aquele serviço.

### 4.6 Tabelas de runtime (banco do governor)

**`srp_descriptor_cache`**: `service_id` (PK), `definition_rev`, `definition_sha256`, `status`, `approved_by`, `approved_at`, `loaded_at`.

**`srp_instance`**

| Coluna | Tipo ou valores |
|---|---|
| `instance_id` | PK |
| `service_id`, `definition_rev` | |
| `boot_id` | derivado de `LastBootUpTime`; linhas de outro boot são inválidas |
| `pid`, `create_time_ns` | INTEGER |
| `exe_path`, `image_sha256_observed` | hash anulável (obrigatório em `core_owned`) |
| `listener_addr`, `listener_port`, `listener_pid` | |
| `identity_state`, `identity_method`, `identity_verified_at` | `verified` / `mismatch` / `unverifiable` |
| `lease_id`, `fencing_token` | só `core_owned` |
| `auth_epoch` | hash do identificador da chave da instância, nunca a chave |
| `state_cache`, `state_since`, `state_reason` | cache de exibição; a admissão re-deriva |
| `exposure_flag` | `none` / `sensitive_port_open` / `non_loopback_bind` |
| `start_requested_at`, `ready_at`, `last_probe_at`, `last_ok_at`, `last_probe_ms` | |
| `consecutive_failures`, `quarantine_reason`, `paused_until` | |
| `in_flight`, `last_borrow_at` | |
| `measured_ram_mib`, `measured_vram_mib`, `measured_at` | sempre com proveniência |
| `first_seen`, `last_seen`, `ended_at` | |

**`srp_observation`**

| Coluna | Tipo ou valores |
|---|---|
| `id` | PK |
| `service_id`, `instance_id` | |
| `source` | `passive_socket_table` / `scheduled_task_com` / `http_health` / `bridge_outcome` / `availability_classify` / `desktop_collector` / `pool_host` |
| `observed_at`, `max_age_s` | |
| `provenance` | `measured` / `reported` / `derived` |
| `verdict` | `listening` / `not_listening` / `healthy` / `starting` / `paused` / `busy` / `needs_input` / `unhealthy` / `error` / `exposed_port` / `identity_mismatch` |
| `latency_ms` | |
| `detail` | sanitizado, no máximo 512 caracteres, sem prompts nem segredos |
| `observer_pid`, `observer_create_time_ns` | |

**`srp_borrow`**

| Coluna | Tipo ou valores |
|---|---|
| `borrow_id` | PK |
| `service_id`, `instance_id` | |
| `fencing_token` | token da concessão |
| `borrower_run_id`, `borrower_lease_id`, `borrower_pid`, `borrower_create_time_ns` | |
| `priority`, `ticket_seq` | ordem FIFO por serviço |
| `idempotency_key` | `run_id` + tentativa |
| `state` | `waiting` / `granted` / `released` / `expired` / `revoked` / `rejected_stale` |
| `outcome` | `ok` / `ambiguous` / `failed` / `cancelled` |
| `requested_at`, `granted_at`, `released_at` | |

**`srp_startup_sample`**: `service_id`, `instance_id`, `cold` (bool), `jit` (bool), `start_to_ready_s`, `observed_at`. Com n ≥ 5, o p50/p95 medido substitui o valor declarado.

**`srp_usage_counter`**: `service_id`, `day`, `granted`, `ambiguous`. É um limite inferior, porque outros usuários do serviço podem passar ao largo do Core. **Nunca prova cota disponível.**

**Eventos:** os tipos novos **não** reutilizam `resource_governor_events`. Essa tabela tem `band`, `cpu_used_pct`, `ram_used_pct` e `active_leases` como `NOT NULL` e nenhuma coluna de lease ou classe (`governor.py:439-448`); gravar nela eventos de serviço ou de dispositivo obrigaria a inventar valores de CPU e RAM que pareceriam medidos (R10).
- **`rg_event`** (tabela nova): `id`, `event_type`, `lease_id` (anulável), `lease_class` (anulável), `fencing_token` (anulável), `identity_json` (tupla I.1.4 da S-13, sanitizada), `band` e medidas **anuláveis** com proveniência, `detail` (≤ 512 caracteres), `created_at`. Recebe `service_state`, `service_probe_fail`, `service_identity_mismatch`, `service_exposed`, `borrow_granted`, `borrow_released`, `device_state`, `lease_invalidated`, `fence_violation`, `provisional_reconciled`, `decision`, `class_rate_limit`.
- **`rg_event_ext`** (tabela lateral): `event_id` (FK para `resource_governor_events.id`), `lease_id`, `lease_class`, `fencing_token`. Todo `acquired` continua gravado em `resource_governor_events`, como hoje, para que binários antigos sigam contando a taxa global, e ganha uma linha em `rg_event_ext` na mesma transação.
- **Consultas de taxa:** a global continua a de hoje, `COUNT(*)` de `event_type='acquired'` na janela, sem filtro de classe (`governor.py:678-689`). O sublimite de classe (seção 7.1.1) faz `JOIN rg_event_ext ON event_id = id` e filtra por `lease_class`, sem interpretar o texto de `detail`. Um `acquired` sem linha lateral (gravado por binário antigo) conta como `legacy`.

Os tipos novos não consomem a cota de aquisições. Observações só são gravadas quando o veredito muda ou quando a última tem mais da metade de `max_age_s` (DF-7). A retenção é limitada (DEC-06).

### 4.7 Máquina de estados do serviço

| Estado | Evidência exigida (fresca, salvo indicação) | Concede empréstimo? |
|---|---|---|
| `unknown` | Observação obrigatória mais velha que `max_age_s`, erro de sonda ou nenhuma observação | Não (I7). Nunca vira `ready` com dado velho (`phase4d-roadmap.md:704`) |
| `unapproved` | Descritor em `draft` ou hash diferente do aprovado | Não |
| `stopped` | Sem listener (medido), tarefa agendada fora de execução (medido) **e** descritor com parada própria declarada (`self_managed_stop=true` ou `stop.method` ∈ {`self_idle`, `job_close`}), com último resultado da tarefa igual a 0. Só nesse caso é o estado esperado depois de uma parada por ociosidade, e não um erro | Não |
| `starting` | Partida pedida ou observada (tarefa em execução, ponte relatou partida, pool host iniciou) sem listener ainda, dentro de `startup_max`. Na primeira partida depois de mudança de driver ou runtime, soma-se `jit_first_start_budget_s`. O ai-memory recebe 30 min `[PROP]` porque já levou ~24 min | Não. Dentro do orçamento nunca é "travado" (R4) |
| `ready` | Listener no endereço e porta declarados (medido) ∧ identidade verificada (seção 4.9) ∧ saúde ok (reportada, ou `tcp_listen` quando a sonda ativa está desligada) ∧ vaga livre | Sim |
| `busy` | `ready` com todas as vagas emprestadas (derivado de `srp_borrow`) | Não; entra na fila |
| `idle` | `ready` sem empréstimo há 60 s `[PROP]` | Sim; volta a `ready` |
| `draining` | `idle_ttl` atingido, faixa `restricted` ou pior, pressão de VRAM ou ordem do operador. Aceita zero empréstimos novos | Não |
| `stopping` | Só `core_owned`: `in_flight = 0` e o pool host fechando o Job | Não |
| `paused` | O serviço reportou pausa (429 com `Retry-After` do Gemini, captcha, limite diário; 6 h por limite, 1 h por logout) até `paused_until` | Não. Pausa só nega |
| `needs_input` | O serviço precisa de login manual (janela de login do ChatGPT; a API espera até 300 s) | Não. Nunca repetido automaticamente; vira pedido de intervenção (H-Core) |
| `degraded` | Sonda ok, mas latência acima do p95 declarado, erros recentes nos resultados reportados pela ponte, ou recursos medidos acima do declarado mais a margem | Só com aviso; a partir de F3, o alocador prefere alternativa |
| `unreachable` | Sem listener depois do orçamento de partida, sonda falhou, ou "fora do ar" fresco reportado. Também: sem listener, fora de um orçamento de partida, em serviço **sem** parada própria (`self_managed_stop=false` ou `stop.method=none`, como o ai-memory). Último resultado da tarefa diferente de 0 (por exemplo, `0xC000013A`) entra como evidência negativa | Não |
| `unresponsive` | Processo vivo (pid e create_time conferem), mas as sondas falham | Não. Nunca há takeover enquanto o processo vive (política 6.2) |
| `identity_mismatch` | O dono do listener não confere com a identidade do descritor, ou a porta registrada está ligada a endereço que não é loopback | Não. Evento de segurança; nenhuma chamada com segredo |
| `quarantined` | Ordem do operador, ou `core_owned` com 3 falhas seguidas em 60 s `[PROP]` | Não. Só o operador limpa |
| `retired` | Descritor aposentado | Não |

`exposure_flag` é um aviso ortogonal ao estado: uma porta sensível escutando fora de sessão (por exemplo, CDP 19222 com o ChatGPT-Web2API parado ou ocioso, `D:\Programas\ChatGPT-Web2API-local\LEIA-ME.md:36`) gera `service_exposed` sem mudar a elegibilidade dos demais serviços.

**Transições (validador por tabela; transição ilegal é recusada e registrada):**
1. `stopped → starting`: só por ator permitido pela classe de propriedade (seção 4.3). Em `core_owned`, exige também lease `service_host` concedido.
2. `starting → ready`: prontidão ∧ identidade verificada. Grava uma amostra em `srp_startup_sample`.
3. `starting → stopped` (falha de partida): passou de `startup_max`, que é o máximo declarado ou 2 × o p95 medido `[PROP]`, mais a folga de JIT quando aplicável.
4. `ready ↔ busy`: pela relação entre `in_flight` e `max_concurrency`.
5. `ready → idle → draining → stopping → stopped` em `core_owned`. Em `cooperative_external`, `idle → stopped` quando o próprio serviço para (15 min no ChatGPT-Web2API, 10 min no Chrome do Gemini).
6. Qualquer estado vivo → `paused`, `needs_input`, `degraded`, `unreachable`, `unresponsive` ou `identity_mismatch`, conforme a evidência.
7. `unresponsive` em `core_owned`:
   - **Em F5 e enquanto DEC-23 não for decidida:** a instância vai para `quarantined` com alerta. O pool host não reinicia nada; só o operador reinicia. Matar o servidor com empréstimos em andamento seria cancelamento automático fora do contrato não interativo, proibido no Nível 4 (`phase4d5-0-impeditive-policies.md:37`).
   - **Em F6, com DEC-23:** o detentor pode encerrar a própria árvore do Job, confirmar a morte, rotacionar a chave e reiniciar com novo `instance_id` e novo token **só** com `in_flight = 0`, ou com cada empréstimo em andamento já classificado pelo contrato de timeout não interativo da 4D.5.7. Nunca reinicia com o dispositivo em quarentena (seção 5.3).
   - Em serviço externo: só alerta.
8. `quarantined → stopped`: só por ordem do operador, com prova humana (operação de ampliação, DEC-27).
9. Qualquer estado → `unknown` quando a evidência envelhece.

### 4.8 Observação e sondas

- **Passiva primeiro.**
  - Tabela de sockets dentro do processo, com `GetExtendedTcpTable` e `QueryFullProcessImageNameW` via ctypes como base, sem dependência nova: dono (PID) e endereço local, sem enviar pacotes `[V-03]`. O psutil 7.2.2 foi medido só no Python do sistema, não no runtime do Core (seção 2.2); usá-lo exige declarar a dependência com versão fixada e revisão de cadeia de suprimentos.
  - Estado da tarefa agendada por COM dentro do processo. O pywin32 312 está no venv do Core, mas não é dependência declarada (`pyproject.toml` declara só `cryptography`); usar COM por ele exige declará-lo com versão fixada e revisão. Até essa decisão, a sonda de tarefa fica desligada e o estado da tarefa é `unknown`. Nunca `schtasks /run` para observar, e nenhum PowerShell por sonda.
- **Sonda HTTP ativa desligada por padrão.**
  - Permitida só onde `active_probe_allowed=true` e o endpoint foi comprovado sem efeito colateral `[V-04]`.
  - **Proibida no ChatGPT-Web2API e no GeminiWeb.** Uma sonda poderia acordar o Chrome, contar no limite de 80 perguntas por dia ou reiniciar o relógio de ociosidade. Reiniciar esse relógio deixaria o CDP 19222 aberto por mais tempo, o que é uma regressão de segurança.
  - Permitida em `core_owned` (`/health` do `llama-server`) depois de `[V-18]`.
  - Regras de toda sonda HTTP: timeout ≤ 2 s; só loopback literal; redirecionamentos recusados, reutilizando `StrictNoRedirectHandler` (`openrouter/transport.py:73`).
- **Nunca** conectar em porta sensível, e **nunca** usar endpoint de completion como sonda (o ChatGPT-Web2API cria uma conversa por chamada, `LEIA-ME.md:41`).
- **Evidência negativa reportada entra como observação:** resultados das pontes e classificações de `availability.classify` (`availability.py:25-186`), com proveniência `reported`.
- **Cadência preguiçosa, sem daemon:**
  - Sondas disparadas por chamadas do Core: `governor status`, `route_plan`, `acquire_lease`, `borrow`.
  - Limite por fonte: tabela de sockets no máximo a cada 30 s; estado de tarefa no máximo a cada 120 s `[PROP]`.
  - Nenhuma thread de fundo e nenhuma tarefa agendada. Só o pool host de um serviço `core_owned` amostra a 1 Hz, e só enquanto vive.
  - Com o Desktop aberto, o coletor pode acrescentar observações de proveniência `desktop_collector`.
- **Custo:** sondas dentro do processo ≤ 50 ms p95 por chamada do Core `[PROP]`. Qualquer sonda que crie subprocesso roda na classe `core_probe`, num Job com limites **por comando** (seção 7.3).

### 4.9 Identidade (`service_identity_verified`)

Uma instância só conta como verificada quando **todas** as condições valem:
1. O listener está no endereço loopback literal e na porta do descritor.
2. O PID dono está vivo e seu `create_time` foi capturado.
3. O caminho do executável, resolvido até o caminho final e com caixa normalizada, casa com `identity.exe_path_glob`.
4. `image_sha256` confere quando fixado (obrigatório em `core_owned`).
5. O processo roda sob o mesmo usuário `[V-03]`.
6. Em `core_owned`, o PID é membro do Job do pool host.

**No momento do uso:** o processo que vai enviar a requisição remede a identidade se a verificação em cache tiver mais de 5 s `[PROP]` ou se o PID mudou (confiança assimétrica). Nas pontes web, a identidade se refere ao processo do servidor da API, e não ao Chrome, que roda de propósito fora da árvore do servidor (`D:\Programas\GeminiWeb-local\LEIA-ME.md:15-17`).

**Ameaça tratada: ocupação de porta.** Com o GeminiWeb parado, qualquer processo local pode escutar em `127.0.0.1:18081` e receber o token Bearer. Regra: chamada que carrega segredo só depois de identidade verificada. Como as pontes ficam em `CO\`, fora do repositório, a imposição lá é uma mudança de contrato das pontes que exige aprovação do operador (DEC-24) na fase F3. Antes disso, a verificação é só consultiva.

### 4.10 Pool, empréstimo e fencing (`service_lease_verified`)

**Estrutura**
- O empréstimo é filho do lease governado do run (`borrower_lease_id`). Não consome concorrência global nem orçamento de processos, porque o serviço não é processo do run.
- Herda a vida do lease pai: quando o pai é liberado, expira ou é reclamado, o empréstimo é revogado.

**Concessão.** `borrow(service_id, run_id, priority)` roda dentro do `BEGIN IMMEDIATE` e exige:
- instância `ready` ou `idle`;
- identidade verificada com amostra fresca;
- `in_flight < max_concurrency`;
- política de taxa permitindo (intervalo mínimo + jitter; limite inferior da cota diária);
- consumidor permitido por `consumers`, respeitando `explicit_only`;
- lease do run ativo, confirmado (seção 7.1.5) e com token vigente;
- nenhum ticket anterior esperando pelo mesmo serviço (FIFO por `(priority, ticket_seq)`), regra que só tem efeito quando a espera for permitida (abaixo).

Retorna `{borrow_id, instance_id, fencing_token, endpoint, auth_ref}`.

**Quem chama `borrow()`.** Só o processo pai `run_worker`, que não roda em sandbox, adquire o empréstimo, **antes** do spawn da ponte, e entrega à ponte um token opaco (o `borrow_id` com o token de fencing) pelo canal de entrada que ela já usa. A ponte e qualquer processo em AppContainer **nunca** recebem acesso ao banco do governor em `ProgramData`: dar esse acesso a código em sandbox seria privilégio novo, e esse código poderia forjar concessões. A liberação também é feita pelo pai, depois da saída da ponte.

**Sem espera no caminho de despacho até `P10` e `B3-05`.** Em F3 o empréstimo falha rápido: se `borrow()` negar (`service_busy`, `service_paused`, identidade não verificada), a rota é pulada sem consumir tentativa e sem cooldown do cliente, e nada espera. Ticket em espera para empréstimo de worker (`state=waiting` em `srp_borrow`) só existe depois de `P10` e `B3-05` fechados, no mínimo em F6 (seção 6.4, E3).

**`service_lease_verified`** é verdadeiro só quando: o empréstimo está concedido; o token é igual ao token vigente da instância; o lease pai está ativo; a identidade está verificada e fresca; o consumidor é permitido; e, em `core_owned`, `auth_epoch` é o vigente.

**Vagas:** GeminiWeb 1 (uma pergunta por vez, `LEIA-ME.md:22`); ChatGPT-Web2API 1 `[V-13]`. O ai-memory não é consumido por workers, porque o MCP está desligado neles (`cli.py:121`, `:126`; `B3-16`).

**Reuso por isolamento:**
- `per_request_stateless`: qualquer consumidor permitido pode reusar. O ChatGPT-Web2API provavelmente se encaixa, já que cada chamada abre uma conversa nova `[INF]`.
- `per_conversation`: reuso só dentro do mesmo run.
- `shared_state`: exclusivo de um run. O GeminiWeb fica assim até `[V-13]`.

**Fencing até o efeito colateral (política 6.1):**
- `core_owned`: a chave da instância (arquivo com ACL do usuário) é a capability. Reiniciar rotaciona a chave, e um tomador vencido recebe 401 do próprio servidor, sem precisar de proxy.
- Serviço externo: o fence termina na fronteira do Core, e essa limitação fica documentada. A identidade é remedida imediatamente antes da chamada. Como os efeitos desses serviços (conversa criada, cota diária gasta) não se desfazem, o critério 4D.5.3(a) não pode ser demonstrado para eles: serviços externos **não** entram em despacho paralelo nem fora de ordem em F6 (serializados, vaga única, sem repetição automática; seção 10, A6.1).

**Resultado ambíguo** (timeout depois do envio):
- Registrado como `ambiguous` e contado na cota diária.
- **Sem repetição automática** em serviço externo ou em qualquer serviço com `side_effect_free=false`. O próximo uso exige a ação ATB `reconcile_service_identity_lease_and_scope`. Isso segue a regra do supervisor limitado de `7b98db9` ("despacho ambíguo nunca é repetido").
- Exceção: serviço `core_owned` com `side_effect_free=true` e `per_request_stateless` (embeddings, rerank) pode repetir, desde que o empréstimo anterior seja expirado antes e a nova tentativa use a mesma `idempotency_key` (políticas 6.2 e 6.3).

### 4.11 Custo de partida, aquecimento e liberação ociosa

**Regra de partida a frio, decidida e registrada a cada despacho:**
- C = limite superior declarado da partida (`startup_declared.max_s`, marcado como declarado) até existirem n ≥ 5 amostras medidas; depois, o p95 medido. T = timeout da unidade.
- Se C > 0,25·T `[PROP]`, a unidade não pode iniciar o serviço a frio dentro do próprio timeout. O alocador insere um passo `prepare_service` fora desse timeout ou escolhe outro candidato, com motivo `cold_start_exceeds_budget`.
- Manter quente enquanto houve pelo menos um empréstimo dentro de `idle_ttl`; senão, deixar drenar por ociosidade.
- Iniciar por tarefa só é permitido com C ≤ 0,25·T e sem VRAM residente. Aplicando a regra com `max_s` aos serviços deste host:
  - `chatgptweb`: `max_s` = 60 s (espera da ponte) > 0,25 × 150 s = 37,5 s. Não se encaixa, o que é coerente com DEC-09. Pelo p95 declarado (~30 s) se encaixaria, e por isso a regra usa `max_s`.
  - `geminiweb`: se o descritor declarar `max_s` = 30 s (`start_wait` da ponte), 30 s ≤ 0,25 × 315 s ≈ 79 s (orçamento da ponte, `CO\gemini_web_bridge.py:14-24`). Encaixa-se, e isso corresponde ao comportamento atual da ponte, que já inicia o serviço dentro do próprio timeout.
  - `ai-memory` (orçamento de 30 min) e `localinfer-nv0` (VRAM residente): não se encaixam.

**Quem pode iniciar, por fase:**
- F1–F2: ninguém novo. O Core só observa; as pontes mantêm a partida sob demanda atual (`CO\chatgpt_web_bridge.py:62-79`), e cada tentativa delas vira observação.
- F3: `prepare_service` para serviço cooperativo só se DEC-09 aprovar, pelo caminho que a ponte já usa (dispara a tarefa e espera `/health`), sem nenhuma completion, só para rota já selecionada de run aprovado, nunca especulativo, e nunca para rota `explicit_only` (como `argon`) que não foi pedida explicitamente.
- F5: pool host `core_owned` iniciado só pelo operador. Partida autônoma pelo despachante só em F6, com DEC-23.

**Liberação ociosa (K.3.4):** em `core_owned`, pelas transições `idle → draining → stopped`. Em serviço cooperativo, o registro anota a parada por conta própria como `stopped` esperado, não como falha. O Core nunca força a parada de serviço externo. A liberação no fim do run alimenta o produtor K.3.4 sem depender de heartbeat (`P10`).

### 4.12 Pool host de serviço `core_owned`

Comando proposto: `ai-coordinator services host <service_id>` (fase F5).

1. Adquirir lease da classe `service_host`, com reserva de GPU quando declarada (seção 5.6).
2. Conferir SHA-256 da imagem e do modelo. Divergência recusa a partida.
3. Criar o Job: `KILL_ON_JOB_CLOSE`; ActiveProcessLimit 4 `[PROP]`; `JOB_MEMORY` = RAM declarada + 25% `[PROP]`; taxa de CPU dentro do orçamento agregado da classe (seção 7.1.1); prioridade `BelowNormal`; afinidade opcional (seção 5.10). Limite que não puder ser aplicado fecha o Job (fail-closed, `process.py:438-444`).
4. **Contenção de rede e de arquivos, obrigatória.** O Job limita processos, memória e CPU, mas não restringe arquivos nem rede (`process.py:394-445`). Um binário de terceiros baixado teria acesso a todos os arquivos do usuário e saída livre para a internet, o que contraria `B3-03` regra 1 (`phase4d5-0-impeditive-policies.md:54`) e a S-02. Por isso o servidor roda num AppContainer sem `internetClient`, `internetClientServer` nem `privateNetworkClientServer`, ou em integridade baixa, com acesso de leitura só ao executável e ao modelo fixados, e escrita só no diretório de cache governado. Um teste prova que conexões de saída falham `[V-20]`. Se nenhuma contenção sem administrador conseguir negar saída e ainda servir loopback, a partida fica bloqueada até uma exceção formal a `B3-03`, aprovada pelo operador e por revisão independente (seção 8.1, S-02).
5. Criar o processo suspenso, atribuir ao Job, confirmar o horário de nascimento e chamar `attach_worker`.
6. Gravar a chave da instância em arquivo com ACL do usuário e passar só o caminho, nunca o valor `[V-18]`.
7. Retomar. É a mesma sequência fail-closed de `_run_under_lease` (`cli.py:807-819`).
8. Laço de 1 Hz: rebalancear CPU (gravando só quando muda), sondar saúde, amostrar VRAM por PID (PDH, em memória; seção 5.2), conferir eventos de TDR e quarentena do dispositivo pelo menos a cada 2 s, aplicar `idle_ttl` e drenar sob pressão. Quarentena do dispositivo fecha o Job do inquilino imediatamente (seção 5.3, DEC-25).

Antes de qualquer partida, o pool host confere se o dispositivo está em quarentena; com quarentena, a partida é recusada.

Se o pool host morrer, o Job fecha e mata o servidor; não há órfão. O lease só é reclamado quando dono e worker estão mortos (regra atual). O pool host vive exatamente o tempo da instância e não é daemon da máquina. `ProcessSupervisor.spawn` ganha o papel `service`, com a mesma sanitização de ambiente dos workers (`process.py:1459-1470`); o único valor ligado a segredo no ambiente é o caminho do arquivo da chave.

### 4.13 Inventário inicial (descritores em rascunho, para aprovação)

| `service_id` | Classe | Tipo e endpoint | Partida | Vagas | Custo de partida (proveniência) | Ociosidade | Sonda | Portas sensíveis | Notas |
|---|---|---|---|---|---|---|---|---|---|
| `ai-memory` | `external_observed` | `mcp_http` `127.0.0.1:49374/mcp` | Tarefa de logon `ai-memory-local` (IgnoreNew, sem limite de execução) `[MED]` | Não se aplica a workers (MCP desligado) | ~24 min após crash (`phase4d-roadmap.md:702`, medido uma vez); orçamento 30 min `[PROP]` | Nenhuma | Passiva (socket + tarefa); ativa só com endpoint sem efeito colateral `[V-17]`, DEC-07 | — | Dono: Frente C (`52e09fb9b0f24a91`). Fora do ar desde 27/11 `[MED]`. Sem parada própria (`stop.method=none`, `self_managed_stop=false`): sem listener fora de um orçamento de partida deriva `unreachable`, nunca `stopped`. I9: nunca bloqueia. Consumidor: plugin do OpenCode |
| `chatgptweb` | `cooperative_external` | `web_bridge_http` `127.0.0.1:18080` | Tarefa sob demanda `ChatGPT-Web2API` | 1 `[V-13]` | ~30 s a frio (`LEIA-ME.md:22`); a ponte espera até 60 s num orçamento de 140 s (`chatgpt_web_bridge.py:23-25`); login até 300 s → `needs_input` | Para sozinho após 15 min | Só passiva | 19222 (CDP): `never_probe`, `must_not_listen_when_idle` (`LEIA-ME.md:36`) | `per_request_stateless` `[INF]`; risco de ToS e de conta (`LEIA-ME.md:43`) |
| `geminiweb` | `cooperative_external` | `web_bridge_http` `127.0.0.1:18081`, Bearer com `secret_ref` = `config.json` do serviço (ACL do usuário) | Tarefa sob demanda `GeminiWeb` | 1 (`LEIA-ME.md:22`) | `start_wait` da ponte 30 s (`CO\gemini_web_bridge.py:14-24`); prazos 300/315/330 s | Chrome fecha após 10 min | Só passiva | Porta de depuração do Chrome, se houver `[V-13]` | `force_kill_forbidden`; `explicit_only` (rota `argon`); conta pessoal, sem segredos nos prompts (`COORDINATOR.md:56`); `rate_policy`: 20 s + log-normal com mediana 45 s, 80 por dia, pausa de 6 h (limite/captcha) ou 1 h (logout) |
| `opencode-serve` | `inventory_only` | `127.0.0.1:45278` | Desabilitado desde 20/10 (nota fora do repositório) | — | — | — | Passiva: se houver listener, aviso "listener inesperado" | — | `retired`; workers usam `run --standalone` (`cli.py:128-129`) |
| `core-mcp` | `inventory_only` | stdio, por sessão | Por sessão | — | — | — | Não sondado | — | 8 ferramentas sem suíte dedicada (`P9`); sem rede |
| `desktop-ipc` | `inventory_only` | IPC do Desktop | Desktop aberto | — | — | — | — | — | Só fonte de observação. Mescla GPU% entre adaptadores (`collector.py:495-512`); não é evidência de admissão |
| `localinfer-nv0` | `core_owned` (proposto, F5) | `inference_http` `127.0.0.1:<efêmera>` | `pool_host` | 1 | Partida e JIT medidos em F4 | `idle_ttl` 10 min `[PROP]` | Ativa (`/health`) depois de `[V-18]` | — | `llama-server` fixado por hash; um modelo residente; chave por instância; AppContainer sem rede de saída ou integridade baixa, obrigatório `[V-20]`; listener TCP loopback justificado contra `phase4d5-0-architecture.md:317` e I3 na revisão de F5 |

---

## 5. Hardware-Aware Scheduler (HAS)

### 5.1 Propósito e não objetivos

**Propósito**
1. Alocar cada unidade admissível num dispositivo concreto (dGPU NVIDIA, CPU, rota remota) ou adiá-la. Primeiro aplicam-se as restrições rígidas, vindas do estado medido do dispositivo e das necessidades declaradas; depois, a pontuação.
2. Impor a alocação pela admissão atômica do governor, com uma dimensão VRAM cooperativa.
3. Levar consciência de hardware também para o lado da CPU, no Job (afinidade e prioridade por classe, `B3-08` §5.2.1–2).
4. Registrar cada decisão com alternativas e motivo (critério 4D.5.2, `phase4d5-0-architecture.md:492`).
5. Extrair valor real da 750 Ti, começando pelas cargas que mais ganham com ela e menos podem causar dano.

**Não objetivos**
- Limite rígido de VRAM: não existe em GPU de consumo sob WDDM, e Job Objects não têm campo de GPU `[INF]`.
- Offload parcial CPU+GPU como padrão: um modelo de 3B em 2 GB ganha pouco `[INF]`.
- Mudar chaves de TDR, configurações do driver, HAGS, BIOS ou registro.
- Compute no iGPU.
- Alocar remotamente uma unidade marcada `local_only`.
- Qualquer afirmação de desempenho sem referência sequencial (J.2, `phase4d-roadmap.md:745`).

### 5.2 Modelo de dispositivo e fingerprint

**`has_device`**

| Campo | Tipo ou valores (exemplo deste host) |
|---|---|
| `device_id` | PK: `nv:<UUID NVML>` (aqui `nv:GPU-4738…`), `pci:<VEN/DEV/instância>` ou `cpu:0` |
| `kind` | `cpu` / `dgpu` / `igpu` / `display_only_basic` |
| `vendor`, `name`, `pci_bus_id`, `pnp_instance_id` | |
| `pnp_status`, `problem_code` | `ok` / `disabled` / `error`; código CM (HD 530: 22) |
| `display_active` | bool (750 Ti: verdadeiro) |
| `luid`, `boot_id` | o LUID é tratado como volátil por boot `[V-06]` e usado só para juntar instâncias PDH |
| `driver_version`, `driver_version_os`, `driver_date`, `driver_model` | `566.36` / `32.0.15.6636` / 2024-12-03 / WDDM |
| `compute_capability` | `5.0` |
| `vram_total_mib`, `vram_driver_reserved_mib` | 2048, 49 |
| `power_limit_w`, `temp_target_c`, `temp_slowdown_c`, `temp_shutdown_c` | 38,5; 80; 96; 101 |
| `api_status` (JSON) | Cada valor com proveniência: `cuda {driver_max: "12.7", runtime_verified: null}`, `vulkan {api: "1.3.289", enumerated: true}`, `opencl {icd_registered: true, enumerated: null}`, `directml {available: false, reason}` |
| `security_status`, `security_basis` | `supported` / `security_only_branch` / `behind_security_baseline` / `eol_no_security_fixes` / `unknown`, com referências da seção 2.3 |
| `fingerprint_sha256` | SHA-256 de `(device_id, driver_version, compute_capability, vram_total_mib)`. A topologia de vídeo fica fora: afeta a folga, não a compatibilidade |
| `lifecycle_state`, `state_since`, `quarantine_reason` | seção 5.3 |
| `first_seen`, `last_seen`, `provenance` | |

**Amostras de dispositivo.** As amostras de 1 Hz ficam **na memória** do processo que amostra (pool host, `exec` de GPU ou etapa de observação prévia, seção 5.6), ou num arquivo próprio do pool host; nunca vão para o banco da máquina a 1 Hz, o que repetiria o problema DF-7 (`governor.py:358`, `busy_timeout` de 20 s). O banco da máquina recebe só **`has_device_sample`**: agregados por minuto (máximo, mínimo e média de cada campo abaixo, com o número de amostras e a cobertura) e linhas extras quando o `gpu_band` ou o estado do dispositivo muda; anel de 1440 linhas por dispositivo (24 h) `[PROP]`, DEC-06. Campos de cada amostra:

| Campo | Observação |
|---|---|
| `observed_at`, `source`, `probe_ms` | `source`: `nvml` / `pdh` / `nvidia_smi` |
| `vram_used_mib`, `vram_free_mib`, `util_gpu_pct`, `util_engines` (JSON por motor do LUID) | |
| `temp_c`, `power_w`, `pstate`, `throttle_reasons` | bitmask `clocks_event_reasons` do NVML |
| `governed_vram_mib` | soma da dedicada PDH dos PIDs de inquilinos governados (e suas árvores) |
| `governed_shared_mib` | detector de transbordo para a RAM |
| `foreign_vram_mib` | `vram_used_mib − governed_vram_mib` (área de trabalho, Chrome etc.) |
| `attribution_quality` | `verified` / `derived_weak` / `none` |

**`has_homologation`**

| Campo | Observação |
|---|---|
| `homologation_id`, `device_id`, `fingerprint_sha256` | |
| `runtime` | `{name, version, backend: cuda12 / vulkan, sha256}` |
| `model` | `{path, sha256, quant}` |
| `profile` | `{ngl, ctx, ubatch, kv_type, parallel, threads, device_pin}` |
| `measured` | `{peak_vram_mib, declared_vram_mib = pico + 10%, max_batch_ms, max_dispatch_ms, first_start_ms (JIT), p50_gpu, p50_cpu, speedup}` |
| `soak` | `{duration_s, tdr_events, display_recovery_events, spill_events, max_temp_c, throttle_samples, throttle_persistent, desktop_frame_latency_p99_ms}` |
| `state`, `approved_by`, `approved_at`, `revoked_reason` | `proposed` / `approved` / `revoked` |

A homologação vale para a combinação exata `(fingerprint, hash do runtime, hash do modelo, perfil)`. Qualquer mudança deixa a combinação nova como não homologada.

### 5.3 Estados do dispositivo e faixa de GPU

**Ciclo de vida:** `discovered → unhomologated → homologated → available ↔ leased_exclusive`, mais `disabled` e `quarantined`.
- `homologated`: existe ao menos um `has_homologation` aprovado para o fingerprint atual.
- `available`: `homologated` ∧ habilitado ∧ linha de base de segurança atendida (DEC-14) ∧ fora de quarentena.
- `disabled`: problema PnP. Nunca conta como capacidade. Se o operador reabilitar o iGPU, ele aparece como dispositivo novo `unhomologated` e continua excluído (DEC-16).
- Mudança de fingerprint (por exemplo, atualização de driver) volta o dispositivo a `unhomologated` e revoga todas as homologações. A próxima partida recebe a folga de JIT.

**Quarentena (disjuntor).** Entra em `quarantined` com qualquer um destes:
- um TDR (evento 4101 do provedor `Display` no log System, cuja mensagem cita o `nvlddmkm`; legível sem administrador `[V-07]`);
- relato do inquilino de `cudaErrorLaunchTimeout` ou `VK_ERROR_DEVICE_LOST` (P-27);
- queda do inquilino com erro de GPU;
- terceiro degrau da escada de violações (abaixo): nova violação depois de re-homologar o mesmo modelo.

**Escada única de violações** (vale em 5.3, 5.6, seção 9 e A5.x):
1. Primeira violação de VRAM (dedicada acima de reservado + margem) ou primeiro transbordo: instância `degraded` + evento.
2. Segunda violação ou segundo transbordo da mesma combinação homologada: drenagem da instância + revogação da homologação daquele modelo.
3. Violação ou transbordo depois de re-homologar: dispositivo em `quarantined`.

À parte da escada, o transbordo detectado põe o `gpu_band` em `critical` enquanto a evidência persistir: é uma faixa derivada e transitória que nega leases novos, não uma quarentena.

**Efeitos da quarentena:**
- Nenhum lease novo de GPU.
- **O Job do inquilino criado pelo Core é fechado imediatamente** (contenção de falha). Isso é uma exceção explícita à regra de não preempção (`phase4d5-0-architecture.md:163`) e exige aprovação do operador (DEC-25). Processos que o Core não criou nunca são tocados.
- Nenhuma partida ou reinício de pool host no dispositivo.
- Só o operador tira o dispositivo da quarentena, com prova humana (DEC-27).

**Latência de detecção:** enquanto houver qualquer lease de GPU ativo, inclusive de inquilino lançado por `exec` em F4, o processo pai governado (o laço de 1 s de `_run_under_lease`, `cli.py:821-827`, ou o pool host) confere o log System e os relatos do inquilino pelo menos a cada 2 s `[PROP]`. O perfil homologado exige que o runtime aborte ao perder o dispositivo, sem laço de nova tentativa.

**Alcance da garantia:** o Core causa no máximo um TDR por liberação do operador **desde que** o inquilino seja encerrado em até X s depois do TDR (X = 2 s de detecção + tempo de fechamento do Job, medido em A4.4) `[PROP]`. TDRs causados pela própria área de trabalho contam no mesmo limite de 5 em 60 s que provoca bugcheck (P-26), e o Core não os controla. Enquanto o teste nativo ao vivo de A4.4 não passar, F4 fica limitada a execuções únicas e com duração limitada (seção 10).

**Faixa de GPU (`gpu_band`)**, derivada a cada amostra e nunca guardada como autoridade. A faixa da GPU não alimenta a faixa de CPU/RAM, que mantém o significado atual (`governor.py:247-274`).

| `gpu_band` | Gatilho `[PROP]` | Efeito |
|---|---|---|
| `normal` | — | Admite leases de GPU |
| `restricted` | Temperatura ≥ 80 °C (alvo da placa), ou bits de desaceleração térmica/potência em ≥ 3 das últimas 5 amostras | Nenhum lease novo de GPU; os existentes continuam (sem preempção). Sai após 60 s limpo |
| `critical` | Temperatura ≥ 90 °C, bit de desaceleração por hardware, ou transbordo detectado | Nega; drena inquilino ocioso; recomenda CPU |
| `unknown` | Amostra com mais de 5 s ou erro de sonda | Nega leases novos de GPU. CPU e remoto não são afetados |

### 5.4 Elegibilidade e classificação atual do host

Um dispositivo é escalonável para GPU só quando **todas** as condições valem. Isso é derivado na hora da decisão e nunca guardado como verdade:
1. `pnp_status=ok` e `kind` diferente de `display_only_basic` e de `igpu` (iGPU fora da 4D.5).
2. `security_status` na linha de base ou acima (DEC-14).
3. `lifecycle_state=available`, com homologação aprovada para o fingerprint, o runtime e o modelo exatos.
4. Fora de quarentena.
5. Atribuição de LUID verificada (`attribution_quality=verified`).
6. `gpu_band=normal`.
7. Amostra com no máximo 5 s, remedida pelo processo que decide.

| Dispositivo | Estado | Motivo `[MED]` + `[PESQ]` |
|---|---|---|
| `nv:GPU-4738…` GTX 750 Ti | `unhomologated` | Não escalonável: driver 566.36 abaixo da linha de base de segurança (release de segurança R580 mais recente; 582.28 e 582.78 já publicados; P-01, P-02, DEC-14); nenhum runtime verificado |
| `pci:VEN_8086&DEV_1912` HD 530 | `disabled` | Desabilitado (código 22); driver em fim de vida sem correções de segurança (P-17); não enumera no Vulkan |
| LUID `0x00010b41` | sem atribuição | Provável adaptador básico só de vídeo, não provado; nunca capacidade |
| `cpu:0` i5-6400 | `available` | 4 núcleos / 4 threads, AVX2 |

**Resultado:** toda alocação hoje vai para CPU ou remoto.

**Atualização do inventário:** na primeira chamada do Core após um boot (mudança de `boot_id`) ou após mudança de `driver_version`. Fora isso, usa o cache. Hoje `probe_local_hardware` criaria um nvidia-smi por chamada (`heterogeneous.py:384`) se estivesse ligado; como nenhum módulo do Core importa `heterogeneous.py`, isso não acontece hoje, e a regra evita que aconteça quando ele for ligado.

### 5.5 Telemetria e atribuição

| Necessidade | Fonte | Observação |
|---|---|---|
| VRAM por processo | PDH `\GPU Process Memory(*)\Dedicated Usage` e `Shared Usage` | Fonte suportada no Windows. NVML por processo é N/A sob WDDM `[MED]`, P-22. Nunca usar `D3DKMTQueryStatistics` (P-23) |
| VRAM do adaptador | PDH `\GPU Adapter Memory(*)\Dedicated Usage` e `Shared Usage`; NVML `memory.used` | Concordância esperada `[V-01]` |
| Saúde do dispositivo | NVML dentro do processo, via ctypes sobre o `nvml.dll` do driver (presente `[MED]`): temperatura, potência, `clocks_event_reasons`, pstate, memória, `display_active` | nvidia-smi só como alternativa governada (`core_probe`), no máximo a cada 30 s `[V-16]` |
| Uso por motor | PDH `\GPU Engine(*)\Utilization Percentage` | Exige duas amostras com ≥ 1 s de intervalo `[INF]` |
| LUID → dispositivo | DXGI `AdapterLuid` `[INF]` | Hoje, `0x00010bb8` ↔ 750 Ti se apoia numa única igualdade (684,6 contra 679 MiB): evidência fraca. Sem atribuição verificada, `attribution_quality=derived_weak` e a admissão de VRAM fica desligada `[V-01]`, `[V-06]` |

- O coletor do Desktop mescla adaptadores e não tem VRAM; por isso nunca serve como evidência de admissão. Separar por adaptador é item posterior do Desktop.
- **Custo:** sem amostrador de fundo enquanto não há lease ou instância de GPU. Antes de cada admissão de GPU, o solicitante faz uma amostra imediata (antes do `BEGIN IMMEDIATE`, como a sonda L2, `governor.py:607-608`) e, se a janela de `F_peak` não tiver cobertura suficiente, a etapa de observação prévia da seção 5.6. 1 Hz só dentro de um pool host, de um `exec` de GPU ou durante verificação de conformidade, sempre em memória. p95 da sonda ≤ 500 ms `[PROP]`.

### 5.6 Dimensão GPU/VRAM no governor (cooperativa)

**`rg_gpu_reservation`**: `lease_id` (PK/FK), `device_id`, `reserved_vram_mib` (CHECK > 0), `exclusive` (padrão 1), `tenant_pid`, `tenant_create_time_ns`, `fencing_token`, `declared_from` (`homologation_id`), `measured_peak_mib`, `conformance_state` (`pending` / `ok` / `breach`), `drift_count`, `created_at`.

**Parâmetro:** `acquire_lease(..., device_request={device_id | "gpu_any", vram_mib, exclusive=True})`.

**Folga admissível** (amostrada antes do `BEGIN IMMEDIATE`; idade conferida dentro da transação):
- `U = vram_total − driver_reserved = 2048 − 49 = 1999 MiB` `[MED]` (confere com os 1999 MB do dxdiag).
- `G` = soma da dedicada PDH dos PIDs de inquilinos governados.
- `F_peak` = máximo, nos últimos 10 min `[PROP]`, de `(uso do adaptador − G)`: o uso alheio (área de trabalho, Chrome etc.). **Cobertura mínima** `[PROP]`: pelo menos 60 amostras espalhadas pelos 10 min (ou agregados por minuto de `has_device_sample` cobrindo ≥ 9 dos 10 minutos) **e** uma amostra com ≤ 5 s. Sem amostrador de fundo, a primeira admissão depois de um período ocioso não tem essa cobertura; nesse caso, o solicitante escolhe:
  - **observação prévia limitada:** amostrar em memória a 0,1 Hz por 10 min antes de pedir o lease (cabe em trabalho de prioridade 2, como benchmark ou partida de pool host); ou
  - **substituto conservador:** `F_worst` = máximo entre o maior uso alheio dos agregados das últimas 24 h e a amostra atual, mais 128 MiB de margem extra `[PROP]`. Sem agregados nem amostra fresca, o valor é desconhecido e a admissão é negada.
- `R` = soma de `max(reservado, observado)` das reservas de GPU ativas. Elas ficam cobradas até a saída, como a RAM (`governor.py:586-590`).
- `S = max(256 MiB, 15% de U) = 300 MiB` `[PROP]`, DEC-20.
- `H = U − F_peak − R − S`.
- **Admite se e somente se** `vram_mib ≤ H` ∧ (se exclusivo, nenhum outro lease de GPU ativo no dispositivo) ∧ dispositivo elegível (seção 5.4).

**Sem atribuição verificada**, vale a fórmula conservadora com contagem dupla (como a RAM, `governor.py:588`): `H = U − dedicada_do_adaptador_inteira − Σ reservado − S`. Ela é permitida só em F4, para benchmark iniciado pelo operador e com lease exclusivo. Serviço nunca é admitido sem atribuição verificada.

**Exemplo com os números de hoje `[EST]`:** `F_peak ≈ 685`, `R = 0`, `S = 300`, logo `H ≈ 1999 − 685 − 300 ≈ 1014 MiB` (~1,0 GiB). Esse valor é recalculado a cada decisão, porque o uso da área de trabalho varia.

**O que cabe em `H ≈ 1014 MiB`** `[INF]`/`[EST]` (tamanhos da seção 2.3, KV da seção 2.4, overhead de 150–300 MiB; valores reais vêm de F4):
- **Cabe:** reranker bge-reranker-v2-m3 Q4_K_M (438 MB ≈ 418 MiB) com 150–300 MiB de overhead (o Q8_0 de 636 MB ≈ 607 MiB fica justo: 757–907 MiB sem contar buffers de lote); embeddings até ~300M parâmetros (all-minilm, embeddinggemma); whisper base.
- **Só com restrições:** qwen3 0.6B Q4 (523 MB ≈ 499 MiB), com KV de ~112 KiB por token:
  - KV f16 a 4k: 499 + 448 + 150–300 = 1.097–1.247 MiB. **Não cabe.**
  - KV f16 a 2k: 499 + 224 + 150–300 = 873–1.023 MiB. Só cabe com overhead ≤ ~290 MiB.
  - KV q8_0 a ~3k: 499 + ~179 + 150–300 = 828–978 MiB. **Cabe.**
  - KV q8_0 a 4k: 499 + ~238 + 150–300 = 887–1.037 MiB. Só cabe com overhead ≤ ~275 MiB.
- **Não cabe, salvo overhead medido baixo:** llama3.2 1B Q4_K_M (808 MB ≈ 770 MiB), com KV de ~32 KiB por token. Com KV q8_0 a 2k: 770 + ~34 + 150–300 = 954–1.104 MiB; só cabe se o overhead medido em F4 for ≤ ~210 MiB (≤ ~180 MiB com KV f16 a 2k). Também cabe se o monitor sair da 750 Ti (DEC-16).
- **Não cabe:** qwen3 1.7B Q4 (1,4 GB), llama3.2 3B Q4_K_M (2,0 GB), whisper medium e large.

**Imposição = declaração + limites do framework + conformidade depois da partida:**
- **Limites no perfil homologado:** llama.cpp `-ngl`, `-c`, `-ub`, tipo de KV cache, `--parallel 1`, `--threads`; fixação do dispositivo por `--device` ou `GGML_VK_VISIBLE_DEVICES` (P-09). Variáveis do Ollama (`OLLAMA_GPU_OVERHEAD`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_CONTEXT_LENGTH`, `OLLAMA_KEEP_ALIVE`) só se DEC-17 o aprovar.
- **Conformidade:** a partir de 10 s depois de `ready`, a cada 1 s no pool host (a cada 5 s fora dele):
  - a dedicada por PID deve ficar ≤ reservado + 64 MiB `[PROP]`; violação = 3 amostras seguidas;
  - crescimento da compartilhada por PID acima de 64 MiB `[PROP]` com a dedicada no teto = `sysmem_spill` (P-25).
- **Resposta:** a escada única da seção 5.3 (1ª violação ou transbordo: `degraded` + evento; 2ª: drenagem + revogação da homologação do modelo; nova violação depois de re-homologar: quarentena). O transbordo também põe o `gpu_band` em `critical` enquanto persistir. Encerrar por Job só vale para inquilinos que o Core criou.
- **Crescimento alheio** (`H < 0`, o usuário abriu aplicativos pesados em GPU): nenhuma admissão nova; o inquilino ocioso é drenado, devolvendo VRAM ao usuário; empréstimo em andamento termina. É a regra de folga para o usuário de `B3-08` (`phase4d5-0-impeditive-policies.md:97-117`) aplicada à VRAM.
- **Exclusividade:** por padrão, um inquilino de GPU por dispositivo. Compartilhar exige decisão.

**Motivos de negação:** estruturais (não repetem): `device_unknown`, `device_not_eligible` (subcódigos `driver_below_baseline`, `runtime_unverified`, `not_homologated`, `disabled`), `device_quarantined`. Repetíveis (entram na fila): `device_telemetry_stale`, `device_band`, `device_exclusive_busy`, `vram_reservation_limit`.

### 5.7 Segurança da GPU

- **TDR:** nunca tocar nas chaves (exigem administrador e a Microsoft desaconselha, P-26). O disjuntor da seção 5.3 isola o dispositivo no primeiro evento. Na 750 Ti, um TDR também reinicia o estado de GPU da área de trabalho `[INF]`.
- **Lotes curtos e dispatches curtos:** a homologação exige latência máxima de lote único < 500 ms `[PROP]`, que é 25% do `TdrDelay` de 2 s, com o `-ub` escolhido. Isso não basta: com preempção DMA na 750 Ti (seção 2.2), um dispatch em execução não é interrompido, e a área de trabalho congela pelo tempo do dispatch mesmo bem abaixo do TDR; o risco de TDR depende da duração de um único kernel, não do tempo total do lote. Por isso a homologação também exige tempo máximo por dispatch ≤ 50 ms `[PROP]` (`max_dispatch_ms`, método de medição sem administrador em `[V-23]`). O HAS registra os valores declarados; além da conformidade, só a declaração é imponível.
- **JIT:** binários com só PTX para sm_50 compilam na primeira partida e de novo após cada atualização de driver `[INF]`, `[V-09]`. O descritor declara `jit_first_start_budget_s`, e `starting` dentro dessa folga não é travamento (R4). O perfil define `CUDA_CACHE_MAXSIZE` = 1 GiB e `CUDA_CACHE_PATH` num diretório governado no C: `[PROP]` (P-07). Mudança de driver invalida a homologação.
- **Linha de base do driver:** nenhum lease de GPU enquanto `security_status` estiver abaixo da linha de base (DEC-14: o release de segurança R580 mais recente disponível na entrada de F4, reconferido a cada trimestre, seção 7.6; qualquer 582.xx mais antigo, como o 582.28 diante do 582.78, fica `behind_security_baseline`; não há ramo mais novo que o R580 para Maxwell, P-02). O operador instala (exige administrador); o Core nunca instala.
- **Limite do gate:** DEC-14 e a admissão de GPU só alcançam uso **declarado** (`device_request`). Uso de GPU não declarado por `exec` ou pelo harness não é impedido pelo Core, que não tem como ver nem bloquear chamadas de GPU de processos arbitrários. Por isso, toda classe de atividade do `exec` que usa GPU (`benchmark_gpu` e qualquer comando que carregue OpenCL, CUDA ou Vulkan) precisa declarar o dispositivo, e a regra entra na instrução canônica do projeto (seção 6.4, E4).
- **Sysmem fallback:** o operador define "Prefer No Sysmem Fallback" para o executável fixado (DEC-15, `[V-19]`). A detecção de transbordo por PDH continua independente disso.
- **Plataforma:** o SO está sem serviço desde 2023 (P-21). É risco residual registrado em toda aprovação de F4 em diante; o Core não tem como corrigi-lo.

### 5.8 Plano de valor da GPU

**Fatos que orientam o plano**
1. O maior ganho relativo da GPU está no processamento de prompt (~5–10×), e não na geração (~2–3×) `[INF]`. Embedding e rerank, dominados por processamento de prompt, são o melhor encaixe técnico.
2. Com o monitor na 750 Ti, a folga é de ~1,0 GiB (seção 5.6).
3. Nada no caminho de despacho do Core consome embeddings ou rerank hoje. Os adaptadores existentes servem só ao runner OpenRouter 4C.1 (`openrouter/adapters.py:360`, `:432`).
4. Por isso, o primeiro valor com consumidor real são as rotas textuais `triage` e `extract`, começando em modo sombra. Os limites de entrada (8000 caracteres) e saída (1600) são **globais** de todo worker, e não específicos dessas rotas: ficam em `limits` no topo de `routes.json` e `routes.example.json`, e `cli.py:168` impõe `input_chars` a todo run. Uma unidade máxima ocupa ~2,5k–3,3k tokens (seção 2.4), mais do que o contexto que cabe na GPU para os modelos de 1B.

| # | Carga | Primário | Cadeia de alternativas | Primeira fase | Situação |
|---|---|---|---|---|---|
| W1 | Triagem e extração locais: qwen3 0.6B Q4 com KV q8_0 e contexto ~3k (Llama 3.2 1B só se o overhead medido permitir, seção 5.6). O candidato local só aceita unidades com entrada ≤ 4.000 caracteres `[PROP]`, para que entrada, saída e prefixo caibam no contexto; unidades maiores seguem a cadeia | 750 Ti | CPU com o mesmo modelo (`-t 2`) → candidatos remotos existentes, só com `data_scope=remote_ok` | F5 em sombra; F6 para promoção | Qualidade `[V-11]` |
| W2 | Reranker (bge-reranker-v2-m3 Q4_K_M/Q8_0) e embeddings (all-minilm, embeddinggemma 300M) | 750 Ti | Só CPU com o **mesmo** modelo (vetores de modelos diferentes não são comparáveis `[INF]`); senão, falha visível | F5, depois de aprovado um consumidor (DEC-19) | Sem consumidor hoje |
| W3 | Transcrição (whisper base ~388 MB; small ~852 MB é marginal) | 750 Ti | CPU | Adiada | Sem consumidor evidenciado |
| W4 | `summarize`, `code`, `analysis`, `expert`, multimodal, classe P | Remoto, sem mudança | Como hoje | — | Fora de escopo `[INF]` |
| W5 | Classe D (testes, builds, SQL) | CPU sob `dev_exec` (seção 6) | — | F0/F3 | `exec` governado |
| W6 | Homologação e benchmarks de GPU | 750 Ti, exclusivo | — | F4 | Prioridade 2 |
| — | HD 530 | Sem papel de compute | — | — | DEC-16 |

**HD 530:** o único valor possível é como adaptador do monitor, o que liberaria ~0,6 GiB na 750 Ti e isolaria TDRs da área de trabalho. Isso exigiria habilitar um driver em fim de vida sem correções de segurança. Recomendação: não habilitar, a menos que a evidência de W1/W2 mostre que a VRAM extra é necessária.

**Runtime recomendado** (hipótese validada em F4, DEC-17):
- **Passo 0, sem instalar runtime:** o benchmark OpenCL de `df47a50` (`scripts/benchmark_opencl_windows.py`, ctypes sobre `OpenCL.dll`, repetições pareadas em ordem alternada) como verificação de sanidade, se DEC-22 integrar ou reaplicar o script. Ele executa kernels na GPU do monitor, então **só roda dentro de F4, depois de DEC-14 atendida**, como classe `benchmark_gpu`, com a janela `gpu:<device_id>` e `device_request` exclusivo, sob admissão de GPU e quarentena. Nunca roda no driver 566.36 nem por `exec` sem declarar o dispositivo.
- **`llama-server` do llama.cpp, fixado num build exato**, com dois backends candidatos: `win-vulkan-x64` e `win-cuda-12.4-x64` (P-06).
  - Cada pin é registrado com SHA-256 e tem pelo menos 14 dias de publicação `[PROP]`. O build b12774 (26/11/2026) **ainda não** atende essa regra em 01/12/2026; o pin é escolhido na hora de F4.
  - O build CUDA 12.4 exige driver R550 ou mais novo e deve rodar no 566.36 `[INF]`. Ele traz só PTX para compute_50, então o driver compila por JIT na primeira partida e após cada atualização `[INF]`, `[V-09]`.
  - CUDA 13 não serve: não gera sm_50 (P-03, P-05).
  - Um modelo por processo, mapeado 1:1 para instância e lease. Limites explícitos (`-ngl`, `-c`, `-ub`, tipo de KV, `--parallel 1`, `--threads`), `--host 127.0.0.1`, chave por arquivo e nunca em argv, modos de embedding e rerank `[V-18]`. O Core nunca passa URL de modelo nem `-hf`.
  - O primário (Vulkan ou CUDA) é escolhido pelos dados de F4; o outro fica como secundário testado, cobrindo o risco de a linha CUDA 12 deixar de ser publicada.
  - Vulkan fixa o dispositivo (`GGML_VK_VISIBLE_DEVICES` ou `--device`), mesmo que hoje só a NVIDIA enumere.
- **Ollama:** só alternativa depois da linha de base de DEC-14 (release de segurança R580), porque CC 5.0–6.2 exigem driver ≥ 570 (P-09). Exigiria também downloads desligados e versões fixadas.

### 5.9 Algoritmo de alocação (consultivo até F6)

**Entrada: `PlacementRequest`**, que estende `TaskRequirement` e `HardwareProfile` (`heterogeneous.py:48-74`):

```text
PlacementRequest {
  request_id, node_ref, activity_class, priority
  logical_capability: P | E | D | S | H | V
  device_class: gpu_cuda | gpu_vulkan | gpu_any | cpu | remote | any
  gpu_vendor?, min_compute_capability?, api_any_of[]
  vram_mib          # da homologação: pico medido + 10%
  ram_mib, cpu_threads
  exclusive_device: bool = true (GPU)
  max_batch_latency_ms
  data_scope: local_only | remote_ok
  model_ref: {path, sha256}
  startup_tolerance_s
  critical_path_rank    # limite inferior, não ETA (df47a50:resource_fingerprint.py:282)
  fingerprint_ref?      # perfil de recursos medido, quando DEC-22 integrar df47a50
}
```

**Candidatos:** vínculos remotos das rotas, executor local em CPU, vínculo de serviço local em GPU, ou adiar.

**Passos**
1. **Restrições eliminatórias**, sempre antes de qualquer otimização de custo (`docs/atb-specification.md:47-58`):
   - invariantes I1–I12 e permissões do estágio/gate;
   - consumidor permitido;
   - elegibilidade do dispositivo (seção 5.4), inclusive linha de base de segurança;
   - telemetria medida e fresca;
   - VRAM cabendo em `H` **agora**, pela folga admissível e não pela total (a sonda atual usa a total de 2048 MiB, cerca de 2× a folga admissível `H ≈ 1014 MiB` de hoje, `heterogeneous.py:378-394`);
   - em CPU, a faixa permite o peso;
   - em remoto, `data_scope=remote_ok` ∧ `Health.eligible`;
   - proveniência de cota: `stale` ou `estimated` nunca conta como disponível (I7);
   - política de rede `B3-03`;
   - capacidade desconhecida rejeita, como `_hardware_satisfies` já faz (`heterogeneous.py:141-160`).
2. **Viabilidade:** encaixe do fingerprint de recursos (cobertura < 1 = desconhecido = inviável, `df47a50:resource_fingerprint.py:223-233`), quando disponível.
3. **Pontuação (consultiva):** término esperado = espera na fila + preparação (partida a frio, carga ou troca de modelo, JIT; é o custo de preparação do ATB, `docs/atb-specification.md:93`) + tempo de serviço (p50 medido na homologação ou no histórico, nunca `[EST]`). Somam-se o custo de troca de hardware (`HARDWARE_SWITCH`), a preferência por reusar instância quente com o mesmo modelo (`SERVICE_REUSE`), a folga de CPU reservada ao usuário, o custo de cota e penalidades de risco (histórico de TDR, estado térmico).
4. **Regra da referência sequencial:** um candidato de GPU só supera a CPU se um registro de homologação **medido** mostrar ganho de p50 ≥ 1,5× `[PROP]` (DEC-20) para a mesma classe de carga, neste host, driver e runtime, com o tempo de preparação incluído. Sem isso, o motivo é `slower_or_unproven`.
5. **Admissão** (seção 7.1): negação repetível gera ticket (seção 6.2); negação estrutural passa ao próximo da cadeia.

**Cadeia de alternativas:** GPU NVIDIA → CPU (mesmo artefato) → remoto (só com `remote_ok`) → adiar na fila → falhar com motivo registrado. Cada passo é uma decisão registrada. Seguindo R12, a cadeia nunca termina num fallback que aborta: se a CPU não for admissível, a unidade espera até o prazo em vez de ser abortada. O iGPU não está na cadeia.

**Registro de decisão: `rg_decision`**

| Coluna | Observação |
|---|---|
| `decision_id` | PK |
| `kind` | `placement` / `admission` / `queue_grant` / `service_grant` |
| `request_digest`, `inputs_digest`, `policy_version` | |
| `chosen` | |
| `alternatives_json` | limitado a 4 KiB |
| `reason_codes` | enumeração fechada (abaixo) |
| `provenance_summary` | proveniência e idade de cada entrada |
| `advisory_only` | verdadeiro até F6 |
| `decided_by` | `coordinator` / `harness` / `human` |
| `root_id`, `run_id`, `node_id`, `created_at` | |

Sem prompts e sem segredos (I10). Esse registro alimenta o `ExecutionDecisionRecord` da 4E (`phase4d5-0-architecture.md` §4.1).

**Códigos de motivo (enumeração fechada):**
- telemetria e capacidade: `stale_telemetry`, `unknown_capacity`;
- dispositivo: `device_not_eligible`, `driver_below_baseline`, `runtime_unverified`, `not_homologated`, `device_quarantined`, `device_band`, `device_exclusive_busy`, `vram_insufficient`;
- serviço: `service_unreachable`, `service_paused`, `service_needs_input`, `identity_mismatch`, `cold_start_exceeds_budget`;
- política: `consumer_not_allowed`, `network_policy`, `data_scope_local_only`, `quota_unproven`;
- fila e capacidade: `heavy_ceiling`, `window_busy`, `queued_behind`, `class_budget_exceeded`;
- desempenho: `slower_or_unproven`.

### 5.10 Consciência de hardware no lado da CPU (`B3-08` §5.2.1–2)

- `ResourceLimits` (`process.py:214-229`) ganha `affinity_mask` opcional, aplicado por `JOB_OBJECT_LIMIT_AFFINITY` `[INF]`; o comportamento com Jobs aninhados precisa ser verificado `[V-08]`. Afinidade que não puder ser aplicada fecha o Job, como já acontece com a taxa de CPU (`process.py:441-444`).
- **Prioridade de I/O:** não há forma documentada de defini-la num processo filho. `PROCESS_MODE_BACKGROUND_BEGIN` afeta só o processo que chama `[INF]`. A lacuna fica registrada, sem simulação.
- **Taxa de I/O por Job:** a API `SetIoRateControlInformationJobObject` (`jobapi2.h`) limita IOPS e banda por Job `[INF]`, o que atacaria diretamente a disputa do HDD `D:` por trás de `B3-08` e da janela `disk:D`. Se funciona sem administrador neste host e para o `D:` é desconhecido `[V-24]`. Se funcionar, entra como limite opcional que só aperta para `benchmark_disk` e `dev_test_full`, com falha fechada como a taxa de CPU; se não funcionar, a lacuna continua registrada.

| Classe | Afinidade | Prioridade | Taxa de CPU |
|---|---|---|---|
| `dev_exec` pesado | `0xC` (núcleos 2–3) `[PROP]` | `BelowNormal` | ≤ 50% |
| `worker` | nenhuma | `BelowNormal` fora da faixa `normal` (como hoje, `cli.py:238`) | parte das classes contadas no teto da faixa, dividida por peso (seção 7.1.1) |
| `coordinator_client` | nenhuma | `Normal` | fração agregada da classe sobre o teto da faixa, dividida entre os clientes ativos (seção 7.1.1, DEC-01) |
| `terminal` | nenhuma | `Normal` | fração agregada da classe (seção 7.1.1) |
| `service_host` | `0xC` em modo CPU `[PROP]` | `BelowNormal` | fração agregada da classe (seção 7.1.1) |

### 5.11 Integração com o ATB (exige DEC-22)

- **`HARDWARE_SWITCH`** (GPU ↔ CPU com o **mesmo** artefato): `hardware_compatible` = mesmo SHA-256 de modelo ∧ dispositivo alvo homologado ∧ necessidade de VRAM cabendo. Ação ATB: `validate_artifact_format_and_target_capacity`. Artefato diferente é nova seleção, não troca.
- **`SERVICE_REUSE`:** exige `service_identity_verified` (seção 4.9) ∧ `service_lease_verified` (seção 4.10). Ação: `reconcile_service_identity_lease_and_scope`.
- **`RESOURCE_PAUSE`:** pausa por VRAM ou pela janela pesada. A ação `release_idle_services_cooperatively` corresponde à drenagem da seção 4.11; a retomada exige admissão nova (`require_fresh_admission_before_resume`).
- **`QUOTA_PAUSE`:** `paused_until` ou cota diária do Gemini.
- As esperas mapeiam para os estados de fingerprint `resource_wait` e `quota_wait` (`df47a50:resource_fingerprint.py:22-31`).
- Até `df47a50` ser integrado, o HAS emite essas flags só dentro de `rg_decision`.

---

## 6. Governança das atividades de desenvolvimento

Princípio: **as atividades de desenvolvimento não têm atalho.** Isso inclui os próprios subprocessos do Core (atualização de catálogo, sondas de hardware). Toda atividade pesada passa pela mesma admissão, com classe, prioridade, fila e janela.

### 6.1 Taxonomia de atividades

| `activity_class` | Exemplos | Peso | Prioridade (`B3-08`) | Janelas padrão | Observação |
|---|---|---|---|---|---|
| `security_verify` | Correção de segurança, validação de contenção | medium | 0 (só com prova humana, DEC-27) | — | Prioridade 0 não pode ser autodeclarada; uma flag de linha de comando não é prova (`B3-04` regra 1, `phase4d5-0-impeditive-policies.md:72`) |
| `homologation` | Suíte V-Core, preparação de release, caminho crítico | por comando | 1 | por comando | |
| `dev_test_unit` | pytest de um módulo | light | 1 ou 2 | — | |
| `dev_test_full` | pytest completo | heavy | 1 ou 2 | `cpu:heavy` | Sem xdist (`phase4d5-0-impeditive-policies.md:93`) |
| `dev_build_rust` | `cargo build`, `cargo test --locked` | heavy | 1 ou 2 | `cpu:heavy` | `-j 2` |
| `dev_build_js` | `npm run build`, `npm test` | heavy | 1 ou 2 | `cpu:heavy` | |
| `benchmark_disk` | Benchmarks do AI Memory no D: | heavy | 2 | `disk:D` (exclusiva) | D: é HDD compartilhado (`phase4d5-0-architecture.md:505`) |
| `benchmark_gpu` | Benchmark OpenCL, homologação F4 | heavy | 2 | `gpu:<device_id>` | Exige lease exclusivo do dispositivo |
| `agent_worker` | Run de worker textual | medium | conforme o nó | — | Em F0–F3 continua falhando rápido (seção 6.4, E3) |
| `core_probe` | nvidia-smi, atualização de catálogo (`runtime.py:261`) | light | — | — | Subprocesso limitado por Job, com limites por comando (seção 7.3), sem lease, para não consumir a taxa de aquisições |
| `harness_agent` | Subagentes de orquestradores externos | — | — | — | Só cooperativo (E4) |

### 6.2 Fila justa (`rg_queue`)

| Coluna | Observação |
|---|---|
| `ticket_id` | PK |
| `first_seen_seq` | sequência monotônica (UNIQUE) |
| `activity_class`, `lease_class` | |
| `base_priority`, `effective_priority`, `promotions`, `promoted_at` | |
| `weight`, `pools_json`, `windows_json`, `device_json` | o que o pedido disputa |
| `requester_pid`, `requester_create_time_ns`, `root_id`, `task_id`, `run_id` | |
| `enqueued_at`, `renewed_at`, `wait_ttl_s`, `deadline_at` | |
| `state` | `waiting` / `granted` / `withdrawn` / `expired` |
| `granted_lease_id` | |

**Algoritmo de concessão.** Roda dentro do `BEGIN IMMEDIATE` em toda aquisição, liberação e consulta do solicitante ao **próprio** ticket. Não há daemon. Nenhuma chamada de status concede ou expira tickets nem reconcilia provisórios. `governor status` mantém só o reclaim de leases com detentor morto que já faz hoje (`governor.py:546-552`); `governor status --services`, `--devices` e o `resources.status` do G0 são **leitura pura**, sem `BEGIN IMMEDIATE` e sem nenhuma escrita (o G0 usa uma visão separada, só de leitura).
1. Expirar tickets cujo solicitante morreu (`pid + create_time`) ou não renovou dentro de `wait_ttl_s`; tickets com `deadline_at` vencido expiram com motivo. Trabalho em execução nunca é cancelado.
2. Ordenar os tickets em espera por `(effective_priority, first_seen_seq)`, **por pool**. Os pools são: `global`, `heavy`, `device:<id>`, `window:<chave>`, `class:<classe>` e `service:<id>`.
3. Conceder ao primeiro se ele for admissível.
4. **Ultrapassagem conservadora:** um ticket posterior só passa à frente se não disputar nenhum pool com o primeiro e couber na capacidade restante sem atrasá-lo `[PROP]`, provado por teste de propriedade. Isso impede, por exemplo, que trabalho de CPU fique preso atrás de uma espera de GPU.
5. **Anti-starvation:** depois de esperar mais que W (15 min `[PROP]`, DEC-20), `effective_priority` melhora um nível. Nunca chega a 0, que é reservada a segurança, e nunca passa por cima de exclusividade (`phase4d5-0-impeditive-policies.md:110`).
6. **Sem reaquisição à frente:** a liberação nunca concede ao próprio liberador, e todo pedido novo recebe `first_seen_seq` novo. Isso elimina o caso das 12:28:45 (`phase4d5-0-impeditive-policies.md:115-117`).

**Espera:**
- O solicitante consulta o próprio ticket a cada 1–2 s, com espera limitada, e imprime status em JSON, como o `governed_exec` já faz (`cli.py:894-901`).
- Esperar consome zero chamadas de LLM e zero spawns de worker (critério 4D.5.7, `phase4d5-0-architecture.md:497`).

**Prioridades:** 0 = segurança e contenção; 1 = homologação e caminho crítico; 2 = benchmarks, lotes e trabalho em sombra (`phase4d5-0-impeditive-policies.md:105-110`).

### 6.3 Janelas exclusivas (`rg_window`, `rg_window_grant`)

- Chaves: `cpu:heavy`, `disk:D`, `disk:C`, `gpu:<device_id>`, `port:<n>`.
- Cada concessão carrega o lease detentor e o token de fencing.
- A janela só é liberada pelo detentor com token correspondente, ou pelo reclaim depois de provada a morte do detentor.
- **Onde ficam os recursos** (DEC-10): janelas de escopo do host ficam no banco do governor, porque precisam ser atômicas com o lease e valem para a máquina inteira. Recursos de escopo de missão (`agent_slot`, `quota_budget` e exclusividade de `allowed_paths`, `phase4d5-0-architecture.md:156-159`, `:167`) ficam no `ResourceLedger` e referenciam o id e o token da concessão do governor.
- **Isso diverge das normas.** A arquitetura põe `exclusive_window` como `ResourceType` novo do `resource_ledger.py`, reservado na mesma transação SQLite do `reserve` (`phase4d5-0-architecture.md:156-161`), e a política `B3-08` §5.2.6 o põe no `ResourceLedger` (`phase4d5-0-impeditive-policies.md:116`). Uma decisão registrada dentro desta especificação não emenda documentos normativos. Por isso DEC-10 é uma **proposta de emenda** a `phase4d5-0-architecture.md` §2.4 e a `phase4d5-0-impeditive-policies.md` §5.2.6, com revisão e aprovação próprias. Enquanto não for aprovada, a F3 **não** é candidata ao item 6 de `B3-08`.

### 6.4 Pontos de imposição (com honestidade sobre a autoridade)

- **E1. `ai-coordinator exec`** (`cli.py:846-903`): espera num ticket da fila em vez da corrida com backoff (`cli.py:878-897`), ainda limitada por `--wait-seconds`. Flags novas: `--activity-class`, `--priority` e `--device` (obrigatória nas classes que usam GPU, seção 5.7); `--priority 0` exige prova humana (DEC-27), e uma flag sozinha é recusada. As janelas são inferidas da classe.
- **E2. Subprocessos internos do Core:** atualização de catálogo (`runtime.py:261`) e sondas de hardware rodam limitadas por Job como `core_probe`, com limites por comando (seção 7.3) e o timeout atual de 20 s. O nvidia-smi por chamada é substituído por NVML dentro do processo (seção 5.5). As partidas por `schtasks` acontecem dentro das pontes, fora do repositório, e por isso viram item do contrato das pontes (DEC-24); até lá, são só registradas como eventos de serviço.
- **E3. Workers:** `Store.reserve` continua falhando rápido diante de negação nas fases F0–F3. Nenhuma semântica nova de espera entra no caminho de despacho enquanto `P10` e `B3-05` estiverem abertos; isso vale também para empréstimos de serviço em F3, que falham rápido e pulam a rota (seção 4.10). Os workers são contados e ordenados só por orçamento de classe e peso.
- **E4. Sessões de harness** (Claude Code, Codex, OpenCode rodando pytest ou cargo diretamente; subagentes de workflow): **o Core não tem autoridade sobre essas árvores de processo** e, sem administrador, não pode impor nada nelas. Opções (DEC-11):
  - (a) regra na instrução canônica do projeto e no `COORDINATOR.md`: testes e builds rodam como `ai-coordinator exec --activity-class <classe> --wait-seconds N -- <comando>`;
  - (b) hook `PreToolUse` do harness que **avisa** quando um comando pesado roda fora do `exec`;
  - (c) hook que **bloqueia**.
  - Recomendação: (a) + (b) em F3; (c) só depois de medir a taxa de falsos positivos. Mudar configuração de harness é ação do operador.
  - **O que limita o harness no meio-tempo:** quando o harness roda dentro de um Job `coordinator_client` lançado por `launch`, pytest e cargo rodados diretamente escapam do teto pesado (DEC-03) e da janela `cpu:heavy`, mas **não** escapam do orçamento agregado de CPU da classe (seção 7.1.1) nem do orçamento de processos. A folga de `B3-08` §5.2.1 para o SO e o usuário é mantida no agregado por esse orçamento, não pela regra cooperativa.
- **E5. Terminais do Desktop** (`574a8d7`, quando integrado): classe `terminal`.

### 6.5 Contenção de armazenamento

- Benchmarks nunca se sobrepõem aos benchmarks do AI Memory no D: (HDD compartilhado): ambos exigem `disk:D`.
- Modelos e cache de JIT ficam no C: `[PROP]` (DEC-18). O C: tem 32,8 GB livres; se é SSD ainda não foi verificado `[V-14]`.

---

## 7. Integração com o Core existente

### 7.1 Resource Governor

#### 7.1.1 Classes de lease e orçamentos por classe (implementa a decisão de 01/12)

**`rg_class_budget`**: `lease_class` (PK), `max_active`, `max_active_restricted` (faixas `restricted` e `critical`), `max_subprocesses` (1–256, DEC-02), `counts_toward_global` (0/1), `rate_sublimit_per_window`, `cpu_class_share` (só classes fora do teto global), `cpu_weight`, `updated_at`, `updated_by`.

| Classe | Quem adquire | `max_subprocesses` | `max_active` (`restricted`/`critical`) | Conta no teto global de 4? | Sublimite de taxa por 60 s, dentro dos 12 da máquina | CPU |
|---|---|---|---|---|---|---|
| `coordinator_client` | `launch` (`cli.py:771-777`) | **64** (decisão de 01/12; já em `348e6ae`) | 3 `[PROP]` (1) | Não (DEC-01) | 6 `[PROP]` | fração agregada 0,5 do teto da faixa `[PROP]`, dividida igualmente entre os clientes ativos |
| `worker` | `Store.reserve` / `run_worker` | **16** (decisão de 01/12) | teto global | Sim | nenhum além do limite da máquina | parte das classes contadas, por `cpu_weight` |
| `dev_exec` | `governed_exec` | 16; `--max-processes` só reduz | teto global | Sim, mais o teto pesado | 12 (igual ao limite da máquina) | parte das classes contadas, por `cpu_weight` |
| `terminal` | Terminais do Desktop (`574a8d7`, não integrado) | 16; 64 só se DEC-02 aprovar essa ampliação | 4 `[PROP]` (0 novos) | Não | 6 `[PROP]` | fração agregada 0,25 `[PROP]` |
| `service_host` | Pool host `core_owned` (F5) | 4 `[PROP]` | 1 por dispositivo `[PROP]` (0 novos) | Não | 4 `[PROP]` | fração agregada 0,25 `[PROP]` |
| `legacy` | Linhas sem `rg_lease_ext` (código antigo) | 16 | como hoje | Como hoje | nenhum além do limite da máquina | parte das classes contadas |

- **Limite de aquisições da máquina (Cascade Guard), sem afrouxamento:** a janela atual de 12 aquisições por 60 s continua contando **todo** `acquired`, de toda classe, inclusive `launch` e `exec` (`governor.py:678-689`), e continua sendo o teto da máquina inteira (DEC-28). Os sublimites de classe só subdividem esse teto: são conferidos depois dele e só apertam. A soma das aquisições de todas as classes nunca passa de 12 por 60 s. Um teto maior exige DEC própria com teste de aceite.
- **Faixa `emergency`:** continua negando leases novos de **todas** as classes.
- **Admissão sensível à faixa para as classes fora do teto global:** em `restricted` e `critical`, `coordinator_client` admite no máximo 1 lease ativo (um segundo é negado com `class_budget_exceeded`), e `terminal` e `service_host` não admitem leases novos. Leases já ativos continuam (sem preempção), mas, enquanto passarem do limite da faixa, nenhum novo da classe é admitido.
- **Orçamento de CPU (C5).** Seja B o teto de CPU da faixa (`effective_worker_cpu_cap`: 75, 65, 50 ou 25%, `governor.py:290-300`) e n o número de Jobs governados ativos, de todas as classes:
  - **Invariante (o de hoje, mantido):** a soma das taxas aplicadas a todos os Jobs fica ≤ B sempre que 5% × n ≤ B.
  - **Alocação:** primeiro o piso de 5% por Job (`governor.py:808`); depois, o restante (B − 5% × n) é repartido assim: cada classe fora do teto global com pelo menos um Job ativo recebe `cpu_class_share` desse restante, dividido igualmente entre os seus Jobs; a soma das frações das classes fora do teto ativas é limitada a 0,75 (reduzidas na proporção, se passar); o que sobra vai para as classes contadas, dividido por `cpu_weight`. Sem nenhum Job de classe contada ativo, as frações das classes fora do teto são normalizadas para somar 1, para que um cliente sozinho não perca CPU à toa (o total continua ≤ B); o rebalanceamento de 1 s refaz a divisão quando um worker entra.
  - Se 5% × n > B (leases admitidos numa faixa anterior que continuam vivos, sem preempção), todos ficam no piso e a soma é 5% × n, exatamente como hoje; a admissão por faixa acima impede que n cresça nessa situação.
  - **Efeito:** três clientes de coordenação abertos recebem juntos no máximo metade do restante; além do piso de 5% de cada Job, não reduzem a parte dos workers mais do que um cliente só reduziria. Um cliente ocioso deixa de dividir o teto dos workers por 2, 3 ou 4 (DF-5), mas continua dentro do total.
- **Contrato de retorno:** `acquire_lease` devolve `max_subprocesses` resolvido para a classe. Ele mantém as chaves de compatibilidade `worker_max_subprocesses` e `coordinator_max_subprocesses` (esta já existe desde `348e6ae`, lida por `_lease_process_budget` para o papel `coordinator`), com o valor da classe. A regra de só apertar continua: `--max-processes 8` resulta em 8.
- **Fonte única:** a tabela de classes é a fonte de verdade. `config.worker_max_subprocesses` e `config.coordinator_max_subprocesses` (`348e6ae`) viram aliases que `update_config` grava na mesma transação. O intervalo de `348e6ae` (1–1024) é maior que o 1–256 proposto aqui; a escolha fica em DEC-02.
- **Afrouxamentos da F0 (lista completa):**
  1. orçamento de 64 processos para clientes lançados (decisão do operador de 01/12, implementada em `348e6ae`);
  2. DEC-01: clientes interativos fora do teto global de concorrência e da divisão de CPU por todos os leases, compensado pelo orçamento agregado de CPU e pela admissão por faixa acima. É decisão nova: a de 01/12 tratou só de orçamento de processos. Motivo: hoje uma sessão de coordenador aberta ocupa uma das 4 vagas globais e, nas faixas `restricted` e `critical`, ocupa a **única** vaga (`governor.py:281-284`, `:702-706`), bloqueando todos os workers e todos os `exec`;
  3. qualquer orçamento além do 64/16, como `terminal` com 64 (DEC-02), que exige aprovação própria.

  O limite de aquisições da máquina **não** é afrouxado.
- **Quem muda orçamentos:** reduzir um orçamento é aperto e pode ser feito pelo comando de operador `governor class-budget --set` sem prova humana. Aumentar é ampliação e segue a seção 7.1.8 (DEC-27). O mesmo vale para o `governor config --coordinator-max-subprocesses` que `348e6ae` já expôs, que hoje amplia até 1024 sem prova humana.

#### 7.1.2 Capacidade ponderada e teto pesado (lacuna 3)

- Unidades: `light=1`, `medium=2`, `heavy=4` `[PROP]` (calibrar depois com fingerprints, sem mudar política automaticamente, I12).
- Capacidade ponderada = 2 × teto efetivo de concorrência da faixa: `normal` 8, `elevated` 4, `restricted` 2, `critical` 2, `emergency` 0 `[PROP]`. Pesado continua negado em `restricted` e `critical` (como hoje).
- **Teto pesado:** no máximo 1 lease `heavy` ativo neste host de 4 núcleos `[PROP]`, coerente com "≤ 50% da CPU para trabalho pesado" (`phase4d5-0-impeditive-policies.md:98`), DEC-03.
- **Conjunção:** um lease de classe contada precisa passar pelo teto por contagem atual **e** pela capacidade ponderada **e** pelo teto pesado. As classes fora do teto global passam pelo próprio `max_active` e pela admissão por faixa (seção 7.1.1). Em relação a hoje, isso só aperta, exceto os afrouxamentos listados na seção 7.1.1.

#### 7.1.3 Contrato estendido de `acquire_lease`

Parâmetros novos, todos opcionais; com os padrões, chamadores antigos têm o comportamento de hoje: `lease_class=None`, `activity_class=None`, `priority=2`, `windows=()`, `device_request=None`, `service_id=None`, `ticket_id=None`.

**Ordem de negação.** Os motivos existentes mantêm a ordem relativa atual (`governor.py:672-714`); os novos entram entre eles. O primeiro que falha vence, e toda negação é registrada.

| # | Motivo | Tipo | Origem |
|---|---|---|---|
| 1 | `cascade_depth_exceeded` | estrutural | existente |
| 2 | `rate_limit_exceeded` | repetível | existente; teto da máquina, conta todo `acquired` de toda classe, sem mudança (DEC-28) |
| 3 | `class_rate_limit` | repetível | novo; sublimite de classe, só aperta |
| 4 | `saturation_emergency` | repetível | existente |
| 5 | `heavy_activity_blocked` | repetível | existente (`restricted`/`critical`) |
| 6 | `device_unknown` / `device_not_eligible` / `device_quarantined` | estrutural | novo; só com `device_request` |
| 7 | `queued_behind` | repetível | novo; só com a fila em modo de imposição (F3) |
| 8 | `class_budget_exceeded` | repetível | novo; inclui o `max_active` por faixa das classes fora do teto global |
| 9 | `concurrency_limit` | repetível | existente; conta só classes com `counts_toward_global` |
| 10 | `weighted_capacity` | repetível | novo |
| 11 | `heavy_ceiling` | repetível | novo |
| 12 | `ram_reservation_limit` | repetível | existente |
| 13 | `window_busy` | repetível | novo |
| 14 | `device_telemetry_stale` / `device_band` / `device_exclusive_busy` / `vram_reservation_limit` | repetível | novo |

Com a fila em modo de imposição, chamadores antigos sem ticket também podem receber `queued_behind` quando um ticket anterior disputa o mesmo pool. É um aperto, não um afrouxamento.

**Retorno:** `lease_id`, `fencing_token`, `decision_id`, `lease_class`, `band`, `gpu_band`, `effective_concurrency_cap`, `effective_worker_cpu_cap_pct`, `max_subprocesses` (e a chave de compatibilidade `worker_max_subprocesses`), `affinity_mask`, `priority_class`, `os_pressure` (consultivo).

**Liberação:** `release_lease(lease_id, fencing_token)`. Linhas `legacy` podem ser liberadas sem token.

#### 7.1.4 Token de fencing (lacuna 5; política 6.1)

- **`rg_fence_seq(id=1, last_token INTEGER)`**, incrementado dentro do mesmo `BEGIN IMMEDIATE` de toda concessão: lease, janela, empréstimo, reserva de GPU e partida de instância de serviço.
- O token fica em `rg_lease_ext.fencing_token` (UNIQUE) e em cada tabela de concessão.
- Todo efeito **no banco do governor** ligado a uma concessão leva o token e o confere na cláusula `WHERE`: liberação, `attach_worker`, liberação de janela, liberação de empréstimo e atualização de reserva. Zero linhas afetadas = efeito recusado + evento `fence_violation`.
- **Efeitos no `coordination.sqlite`** (por exemplo, `ResourceLedger.confirm_applied`, `resource_ledger.py:333`, que roda sobre o banco de coordenação, `storage.py:510`): são arquivos WAL separados, então um `WHERE` do lado da coordenação só compararia com uma cópia local do token, que não vê uma invalidação já gravada no governor. Protocolo:
  1. ordem fixa de locks coordenação → governor, a mesma do `Store.reserve` (`storage.py:1453`, `:1478`);
  2. abrir a transação de coordenação; abrir `BEGIN IMMEDIATE` no governor; conferir lease ativo e token vigente;
  3. aplicar o efeito na coordenação e fazer o commit dela;
  4. só então encerrar a transação do governor (sem escrita).

  Como toda invalidação precisa do lock de escrita do governor, ela não intercala entre a conferência e o commit da coordenação. O custo é manter os dois locks durante o efeito.
- **Janela residual, declarada:** efeitos fora do SQLite (spawn, escrita em disco, chamada a serviço) só são conferidos imediatamente antes; entre a conferência e o efeito, uma liberação explícita do próprio lease pode acontecer. O reclaim não abre essa janela, porque só age com detentor morto. Essa janela vale também para A6.1.
- Quando um detentor vencido é reclamado, grava-se `lease_invalidated` com o token antigo. Isso atende o critério 4D.5.3(b) (`phase4d5-0-architecture.md:493`).
- **Desvio normativo, declarado:** a política 6.1 põe a sequência de tokens no `Store` / `ResourceLedger` (`phase4d5-0-impeditive-policies.md:127`), e esta especificação a põe no banco do governor. É uma proposta de emenda (DEC-26), com revisão e aprovação próprias.
- **Limite explícito:** o fence termina na fronteira do Core para serviços externos (seção 4.10); em `core_owned`, a rotação da chave leva o fence até o servidor.

#### 7.1.5 Consistência entre os dois bancos (DF-1)

- `rg_lease_ext` ganha `claim_state` (`provisional` / `confirmed`, padrão `confirmed`), `root_id` e `run_ref`. A identidade do detentor (`owner_pid` + `owner_create_time`) já fica na linha do lease (`governor.py:415-432`) e é a que vale para a reconciliação.
- **O vínculo run ↔ lease fica só no banco do governor** (`rg_lease_ext.root_id` + `run_ref`). Nenhuma coluna nova entra em `runs` no `coordination.sqlite` (seção 7.5).
- **Sequência da reserva, com ordem de commit definida:**
  1. com a transação de coordenação aberta (o `Store.reserve` já faz isso, `storage.py:1453`), adquirir o lease como `provisional`, com `root_id`, `run_ref` e token (o governor faz o commit da própria transação);
  2. `mkdir`, gravar a entrada e `INSERT runs`, sem colunas de lease;
  3. **antes** do commit da coordenação, confirmar o lease no governor: `UPDATE ... SET claim_state='confirmed' WHERE lease_id=? AND fencing_token=? AND claim_state='provisional' AND status='active'`. Zero linhas afetadas = exceção, e a coordenação faz rollback (o run nunca fica visível);
  4. commit da coordenação.

  Qualquer exceção entre 1 e 4 libera o lease pelo token, como compensação. Se o commit da coordenação falhar depois da confirmação e o processo continuar vivo, a mesma compensação libera o lease; se o processo morrer, o reclaim normal libera (dono morto).
- **Antes do spawn:** `run_worker` confere, pelo `rg_lease_ext` (`root_id` + `run_ref`), que o lease está `confirmed`, ativo e com token vigente. Se não estiver, o run falha sem spawn.
- **Reconciliação preguiçosa** dentro de `reclaim_abandoned_leases`: só a raiz dona (`root_id`) reconcilia, só leases `provisional` cujo `run_ref` não existe na tabela de runs dela **e** cujo detentor (`owner_pid` + `owner_create_time`) está comprovadamente morto. Relógio sozinho nunca basta (`phase4d5-0-impeditive-policies.md:134`; `governor.py:530-531`): uma reserva lenta e viva (HDD `D:`, `busy_timeout` de 20 s, `mkdir`/`write_text` em `storage.py:1490-1493`) pode passar de 60 s sem ser abandonada, e o `INSERT runs` só fica visível para outras conexões depois do commit. Cada reconciliação grava `provisional_reconciled`. Outra raiz nunca reconcilia. O próprio processo dono, fora de qualquer reserva em andamento nele, pode reconciliar os próprios provisórios órfãos (mesmo `pid` + `create_time`) na chamada seguinte ao `Store`.
- **Desvio normativo, declarado:** esta sequência é uma compensação (saga) entre dois arquivos, e não a reserva atômica na mesma transação SQLite que `phase4d5-0-architecture.md:161` exige. É proposta de emenda (DEC-26). Enquanto não for aprovada, C0 corrige o vazamento de DF-1, mas **não** conta como evidência para o critério 4D.5.3(a).

#### 7.1.6 Correções de segurança de lease (fase F0)

| ID | Defeito | Correção |
|---|---|---|
| C0 | DF-1 | Sequência provisória/confirmada da seção 7.1.5 |
| C1 | DF-2 | `request_cancel` marca `cancel_requested_at` e **não** libera. O lease só é liberado por `confirm_exit` ou pelo reclaim depois de provada a morte do processo. A liberação antes da checagem de estado terminal é removida |
| C2 | DF-3 | `run_worker` anexa pid e `create_time` depois de atribuir o Job e antes de retomar o processo, espelhando `cli.py:812-819`. Se o `attach` falhar, o filho suspenso é morto e o run falha |
| C3 | DF-4 | `Store.reserve` passa `lease_class='worker'`, `profile=<cliente>:<perfil>`, o peso da categoria ou rota (DEC-02) e, opcionalmente, `reserved_ram_mib` do `UnitDescriptor` |
| C4 | DF-8 | O vínculo do run com `lease_id`, token e faixa da admissão fica em `rg_lease_ext` (`root_id` + `run_ref`), no banco do governor; nenhuma coluna nova em `runs` (seção 7.5). `run_worker` remede a faixa logo antes do spawn e aplica a mais restritiva das duas |
| C5 | DF-5, DF-7 | O rebalanceamento segue o orçamento de CPU da seção 7.1.1: piso de 5% por Job, fração agregada para as classes fora do teto global, restante das classes contadas por `cpu_weight`, e soma ≤ B sempre que 5% × n ≤ B. `last_band` só é gravado quando muda |
| C6 | DF-6 | Commits de concessão e liberação no banco do governor com `synchronous=FULL`; custo no C: medido `[V-14]` |

#### 7.1.7 Comportamento por faixa

- **`normal` e `elevated`:** admissão de GPU como descrito. Fallback de LLM local em CPU recebe `-t 2`, metade dos 4 núcleos, como sugere `B3-08`.
- **`restricted` e `critical`:** no máximo 1 lease ativo de `coordinator_client`; nenhum lease novo de `terminal` nem de `service_host` (seção 7.1.1); serviços ociosos drenam; um inquilino de GPU continua servindo, mas empréstimos novos só com prioridade ≤ 1 `[PROP]`; LLM local em CPU é pesado e por isso é negado.
- **`emergency`:** nenhum lease ou empréstimo novo de nenhuma classe; instâncias ociosas drenam imediatamente; nada é morto.

#### 7.1.8 Operações de operador: apertar contra ampliar (DEC-27)

Todo controle "só do operador" desta especificação é, na prática, um comando de CLI ou uma edição de arquivo sob a conta do usuário. Qualquer agente que rode sob essa conta, inclusive os harnesses dentro dos Jobs `coordinator_client` que esta especificação cria, consegue emitir os mesmos comandos. `B3-04` regra 1 proíbe flags autodeclaradas (`phase4d5-0-impeditive-policies.md:72`). Por isso, até `B3-04` estar fechado:

- **Operações que só apertam** funcionam sem prova humana, registradas com usuário do SO, pid e `create_time`: reduzir orçamento, pôr dispositivo ou serviço em quarentena, revogar homologação, voltar uma chave de recurso para um modo mais restrito (`enforce` → `advise` → `observe` → `off` para recursos que concedem capacidade; o contrário para recursos que só negam), aposentar descritor.
- **Operações que ampliam capacidade ou removem proteção** exigem principal humano verificado pelo mecanismo existente `human_workspace.verify_principal` (`human_workspace.py:295`), com token de sessão emitido por `issue_session_token` (`:279`, que já exige a chave do supervisor e recusa `AI_COORDINATOR_ROLE=worker`):
  - aumentar `max_subprocesses`, `max_active`, `cpu_class_share` ou sublimite de taxa (`governor class-budget --set` para cima; `governor config --coordinator-max-subprocesses` para cima, já exposto por `348e6ae`);
  - tirar dispositivo ou serviço da quarentena (depois de um TDR, limpar a quarentena cedo demais pode levar a bugcheck da máquina inteira);
  - aprovar homologação de dispositivo ou descritor de serviço (inclusive reaprovar hash de `services.json`);
  - prioridade 0 (`--priority 0`, `security_verify`);
  - levar a `enforce` uma chave que concede capacidade (leases de GPU, empréstimos, `prepare_service`, pool host);
  - `governor migrate`.
- **Barreira mínima adicional, sempre:** esses comandos são recusados quando o chamador ou qualquer ancestral (`pid` + `create_time`) é dono ou worker de lease ativo, ou está num Job governado. `IsProcessInJob` entra como sinal registrado; a consulta de lease por ancestralidade é a regra. Essa barreira é contornável por quem escapa da árvore de processos (por exemplo, por tarefa agendada) e por isso não conta para fechar `B3-04`.
- **Custódia da chave do supervisor:** a prova humana só vale se a chave do supervisor não for legível pelos processos de agente sob a mesma conta `[V-22]`. Se `[V-22]` falhar, as operações de ampliação ficam indisponíveis até `B3-04` (falha fechada), e não voltam para o comando simples.

### 7.2 Pressão do SO (L2, `os_pressure.py`)

- **L2 continua consultiva.** Os limiares de contagem continuam sem valor, então a sonda só observa (`os_pressure.py:64-67`; `governor.py:365-387`).
- O HAS usa L2 só como evidência negativa **em conselho**: cada decisão registra a leitura em `rg_decision`, e o conselho pode dizer, por exemplo, "adiar pesado: commit em 92%". **L2 não entra na ordenação da fila em F3:** um ticket adiado pode chegar a `deadline_at` ou `wait_ttl` e expirar (seção 6.2, passo 1), e isso daria a L2 efeito vinculante na admissão, contra DEC-12 e o invariante do código ("it never grants or denies a lease", `governor.py:365-366`). Deixar L2 adiar trabalho é parte da decisão vinculante de DEC-12, com janela de observação e teste de aceite próprios.
- Tornar L2 vinculante é decisão separada (DEC-12), por exemplo "negar pesado com commit ≥ 95%". Exige antes uma janela de observação mostrando que commit e contagem de hosts de console se correlacionam com os incidentes 1816 (`os_pressure.py:1-13`).
- Os sinais de GPU são separados: medidos, viram `gpu_band` e são vinculantes só para leases de GPU (DEC-13). Não se misturam à L2. A amostragem de GPU, como a L2, acontece antes do lock global.
- O incidente 1816 nos serviços `core_owned` é limitado pelo orçamento de processos da classe `service_host` (4).

### 7.3 Job Objects

- Serviço `core_owned` roda num Job com ActiveProcessLimit, `JOB_MEMORY`, taxa de CPU, prioridade `BelowNormal` e `KILL_ON_JOB_CLOSE`. Qualquer limite que não puder ser aplicado faz a partida falhar fechada (`process.py:438-444`).
- `ProcessSupervisor.spawn` cria Job só para `role=="worker"` (`process.py:1479`); acrescenta-se o papel `service` com a mesma sanitização de ambiente (`process.py:1459-1470`).
- `core_probe`: Job com limites **por comando** `[PROP]`:
  - nvidia-smi alternativo: `max_processes=1`, 64 MiB, CPU 10%;
  - atualização de catálogo: o lançador do catálogo hoje é o wrapper Python (`python.exe -I -B worker_profile.py`) que inicia `opencode.exe` ou `agy.exe`, porque `availability.catalog_launchers` não existe no `CO\routes.json` e `launcher_command(catalog=True)` cai em `launchers` (`runtime.py:88-93`, `:247-261`). São pelo menos 2 processos, mais um CLI Bun/Node. Limites: `max_processes=4`, 512 MiB, CPU 25%, mantendo o timeout de 20 s (ou um `catalog_launchers` nativo, sem wrapper, que permite apertar).
  - Um teste nativo prova que a atualização de catálogo termina dentro do Job `core_probe` (seção 10, A1.11).
- Afinidade opcional (seção 5.10). O Job não tem dimensão de GPU, então a VRAM é governada só pela seção 5.6.
- Nenhum processo que o Core não criou é atribuído a Job ou morto (S-06).

### 7.4 Health, `route_plan`, `UnitDescriptor` e `heterogeneous.py`

**Anotação de rotas.** `route_plan` (`runtime.py:282-311`) passa a anotar cada candidato com `service_state`, proveniência e idade do registro e, quando houver, a decisão de alocação.

**Precedência:**
- Para conceder, precisam valer **as duas** condições: `Health.eligible` (`availability.py:474-491`) e registro `ready`. Qualquer uma das duas pode negar.
- Os cooldowns do Health (cota 1800 s, "fora do ar" 600 s, `availability.py:100-116`) sempre vencem um `ready` do registro.
- O registro nunca estende a memória de sucesso de 600 s (`availability.py:254`).
- Leitura com mais de 15 min, não medida ou vencida nunca conta como disponibilidade (`phase4d-roadmap.md:704`).

**Comportamento por fase:**
- F2: `unreachable`, `paused`, `needs_input` ou `identity_mismatch` frescos geram a anotação `would_skip`, sem mudar a rota.
- F3: a rota é pulada **sem consumir tentativa**, espelhando a regra de `B3-07` (`phase4d5-0-impeditive-policies.md:35`), já tratada na `v0.6.1` pelo filtro de contrato headless antes de contar tentativa (`CHANGELOG.md`, seção 0.6.1). Isso muda o roteamento de workers, e por isso a entrada de F3 exige os pré-requisitos do Estágio 3 (seção 10).
- `unknown` mantém o comportamento de hoje (a tentativa é permitida), mas status e previsões nunca o chamam de disponível.

**Mapeamento para `heterogeneous.AvailabilityState`** (`heterogeneous.py:41-45`):

| Estado do registro | `AvailabilityState` |
|---|---|
| `ready`/`idle` (fresco, medido) | `AVAILABLE` |
| `paused`, `busy` | `COOLDOWN` |
| `unreachable`, `needs_input`, `identity_mismatch`, `quarantined`; `stopped` de serviço que o Core não pode iniciar | `UNAVAILABLE` |
| `unknown`, `unapproved` | `UNKNOWN` (rejeitado) |

**`UnitDescriptor`** (`phase4d5-0-architecture.md:137-149`):
- `concurrency_limit` = `max_concurrency` do serviço.
- Novo `service_ref {service_id, ownership, state, age_s, startup_cost{value, provenance}}`.
- Novo `hardware {device_id, placement, vram_mib_declared, homologation_ref}`.
- `latency_estimate` ganha um termo de partida a frio com proveniência.
- `quota_source` do Gemini com `provenance=service_reported` e `observed_at`; inferência local com `quota_source = "none (limitada por capacidade)"`.
- Campos de confiança (`trust`) sem mudança.

**`heterogeneous.py`:** `HardwareProfile` ganha `vendor`, `api`, `compute_capability`, `vram_free_mib` e `device_id`. `probe_local_hardware` passa a ler o amostrador do HAS (NVML + PDH), e nvidia-smi fica só como alternativa governada. Isso fecha o item "nvidia-smi não governado" da lacuna 8 e os itens da lacuna 9.

**Caminho de execução da inferência local** (escolhido depois de `[V-05]`):
- **Opção A (preferida):** adaptador do lado do Core. Um `LocalInferenceTransport` implementa o contrato de transporte `dispatch(modality, payload)` que os adaptadores chamam (`openrouter/adapters.py:322`), aceita só hosts loopback e usa a chave da instância. Os adaptadores de `:360` e `:432` validam catálogo e payload pelo CostGuard antes do transporte (`:264-270`); um transporte local que não passe pelo CostGuard precisa de validação própria (modelo fixado por hash, modalidade declarada, limites de payload). O worker em sandbox **nunca** ganha rede, o que segue o modelo de mediação do broker (`tool_broker.py:11`) e `B3-03`.
- **Opção B:** subprocesso de ponte, como o `chatgptweb` (`cli.py:123-124`). Só se `[V-05]` provar que o acesso loopback atual das pontes cumpre `B3-03`.

**Regra de resultado de `[V-05]`** (vale para F3 e F5): o resultado passa se o caminho atual pelo qual as pontes alcançam `127.0.0.1:18080/18081` cumpre `B3-03`, isto é, negação por padrão, com qualquer exceção (ponte fora do AppContainer, isenção de loopback, capability concedida) documentada e aprovada pelo operador. Se passar, os itens de ponte de F3 (empréstimo, contrato de identidade) seguem, e o resultado fica como evidência na aprovação de F3. Se falhar, esses itens ficam bloqueados até existir o proxy loopback autenticado por run (`phase4d5-0-impeditive-policies.md:56-58`); a Opção B fica excluída, e a F5 só segue pela Opção A.

**Ready wave (`df47a50`):** fornece prioridade 1 para caminho crítico quando DEC-22 for decidido. Continua consultiva.

### 7.5 Esquema, migração e versões mistas (R1, P8)

- **Só aditivo:** `CREATE TABLE IF NOT EXISTS` de tabelas novas e tabelas laterais indexadas por `lease_id`. **Nenhum `ALTER`, `DROP` ou `RENAME`** de tabela existente; binários antigos ignoram tabelas que não conhecem.
- **Exceção já existente no banco do governor:** `348e6ae` acrescenta `resource_governor_config.coordinator_max_subprocesses` por `ALTER TABLE` implícito em toda abertura. Isso contradiz a regra acima e DEC-04; DEC-04 decide se fica como exceção limitada a essa coluna ou se volta a depender de `governor migrate`.
- **`coordination.sqlite` também fica fora:** esta especificação não acrescenta coluna a `runs` nem a nenhuma tabela do banco de coordenação, que é compartilhado com clientes `v0.6.x` (`phase4d5-0-architecture.md:62`). O laço de `ALTER` implícito do `Store` (`storage.py:1129-1147`) **não** recebe colunas desta especificação. Se um dia for preciso uma tabela lateral do lado da coordenação, ela só nasce sob `--root` separado e com o gate de promoção de P8.
- **Tabelas novas (banco do governor):** `rg_schema`, `rg_features`, `rg_class_budget`, `rg_lease_ext`, `rg_fence_seq`, `rg_event`, `rg_event_ext`, `rg_queue`, `rg_window`, `rg_window_grant`, `rg_gpu_reservation`, `rg_decision`, `srp_descriptor_cache`, `srp_instance`, `srp_observation`, `srp_borrow`, `srp_startup_sample`, `srp_usage_counter`, `has_device`, `has_device_sample`, `has_homologation`.
- **Controle de versão:** `rg_schema(id=1, version, min_writer_version, migrated_at, migrated_by)`. Código novo se recusa a escrever quando o esquema é mais novo que o dele.
- **Chaves de recurso:** em `rg_features(feature, mode: off | observe | advise | enforce, changed_at, changed_by)`, padrão `off`. A linha de configuração atual não é usada para isso.
- **Banco da máquina inteira:** ele é compartilhado por todos os worktrees de laboratório desta máquina (`4d53-governor`, `coordbudget`, fingerprint, `governor.py:316-332`). Por isso, as tabelas novas só são criadas pelo comando explícito do operador `governor migrate` (DEC-04). Código de laboratório nunca migra implicitamente. Sem tabela, o recurso reporta `disabled: schema` e vale o comportamento antigo.
- **Perigo de versões mistas:** um binário antigo que compartilhe o banco contaria leases de serviço e de coordenador no teto global e ignoraria reservas de VRAM. `[V-15]` inventaria todo binário que abre o banco do governor **e** todo binário que abre cada `coordination.sqlite` afetado, e um recurso só é ativado quando todos os escritores estão na versão nova.
- **Ensaio:** só em bancos de pytest, pelo override que vale apenas sob pytest (`governor.py:309-314`). O banco real nunca é migrado antes de `[V-15]`.

### 7.6 Proveniência e frescor

Todo dado carrega `{value, unit, source, observed_at (UTC ISO), probe_ms, provenance}`, com `provenance` em `measured` / `derived` / `reported` / `declared` / `estimated` / `unknown` / `stale`. É um tipo **novo** do HAS e do SR&P (`SignalProvenance`), e não o `MetricProvenance` (`telemetry.py:31-43`), que só aceita `measured`, `estimated` e `unknown` e recusa o resto em `validate()`; estendê-lo mudaria uma classe já usada por `baseline_runner.py` (`:28`, `:305`, `:398`). Onde for preciso converter, a conversão é explícita e conservadora: `measured` → `MEASURED`, `estimated` → `ESTIMATED`, qualquer outro → `UNKNOWN`. No nível de tipo, um campo que exige medida rejeita valor estimado.

**Regras de admissão:** concessão exige evidência `measured` ou `derived` dentro da idade máxima, remedida pelo processo que decide. Evidência `reported` só pode negar. `estimated` ou `stale` nunca contam como disponível.

| Sinal | Fonte | Proveniência | Idade máxima para admissão | Idade máxima para exibição | Ausente ou velho |
|---|---|---|---|---|---|
| Faixa de CPU/RAM | `probe_system_snapshot` | measured | ao vivo, no acquire | — | comportamento atual |
| Pressão L2 | `GetPerformanceInfo` / Toolhelp | measured, só observação | consultiva | 60 s | `unknown` (`governor.py:378-387`) |
| Listener de serviço | tabela de sockets | measured | 30 s para conselho; ≤ 5 s remedido no uso | 5 min | `unknown` |
| Estado da tarefa | Task Scheduler (COM) | measured | 120 s | 10 min | `unknown` |
| Saúde do serviço | endpoint do serviço | reported | só nega; concede só junto com listener e identidade | 5 min; acima de 15 min, `unknown` | `unknown` |
| Resultado de ponte | pontes, `classify` | reported | só nega, pelos cooldowns atuais | — | — |
| Identidade do serviço | pid + `create_time` + exe (+ hash) | measured | 5 s, no uso | — | sem chamada com segredo |
| VRAM do adaptador | PDH / NVML | measured | 5 s, remedida na decisão | 60 s | dimensão GPU desconhecida: nega GPU |
| VRAM por PID | PDH | measured | 5 s | — | contagem dupla conservadora (só F4, operador) |
| Uso alheio de pico (`F_peak`) | derivado | derived | janela de 10 min com cobertura mínima (60 amostras ou agregados em ≥ 9 dos 10 min) e uma amostra ≤ 5 s | — | observação prévia limitada ou `F_worst` + 128 MiB (seção 5.6); sem dados, nega GPU |
| Temperatura e motivos de desaceleração | NVML (nvidia-smi como alternativa) | measured | 5 s com lease de GPU ativo | 5 min | `gpu_band=unknown`: nega GPU |
| Inventário e fingerprint | NVML + CIM + PnP | measured | até reboot ou mudança de driver | — | reinventariar; divergência → `unhomologated` |
| Homologação | `has_homologation` | measured | até mudar fingerprint, runtime ou modelo | — | não elegível |
| Situação de segurança do driver | versão + seção 2.3 | derived | até mudar o driver; revisada a cada trimestre (um release de segurança R580 novo rebaixa o instalado para `behind_security_baseline`) e reconferida na entrada de F4, F5 e F6 | — | `unknown`: não elegível |
| Custo de partida | descritor → amostras | declared (`max_s`) → measured (p95 com n ≥ 5) | — | — | usa o limite superior declarado (`max_s`) |
| Uso diário de serviço | `srp_usage_counter` | derived, limite inferior | nunca prova disponibilidade | — | — |
| Fingerprint de recursos | `df47a50` | measured com cobertura | cobertura precisa ser 1 | — | `unknown` (`df47a50:resource_fingerprint.py:223-233`) |
| Tabelas `[EST]` de vazão | seção 2.4 | estimated | nunca usadas | — | — |

**Relógios:** durações usam relógio monotônico dentro de um processo; comparações entre processos usam `time.time()`, como o governor faz hoje. `boot_id` protege PIDs e LUIDs. Nada é assumido por salto de relógio.

---

## 8. Segurança e gates

### 8.1 Regras de segurança

- **S-01 Só loopback.** Na carga, o host do descritor precisa ser o literal `127.0.0.1` ou `::1`; nomes de host, endereços de LAN e `0.0.0.0` são recusados. Porta registrada observada em endereço não loopback gera `identity_mismatch` e `service_exposed`. O registro nunca abre listener.
- **S-02 Nenhuma capacidade de rede nova (`B3-03`).** O SR&P não concede rede a ninguém. O acesso de workers em sandbox a serviços só acontecerá pelo proxy loopback por run, autenticado e com allowlist, mediado pelo Core (`phase4d5-0-impeditive-policies.md:56-58`), quando `B3-03` existir, ou pela Opção A (adaptador do lado do Core, seção 7.4). `privateNetworkClientServer` e `internetClient` amplo continuam proibidos (`:60`). Como os workers de ponte em sandbox alcançam `127.0.0.1:18080/18081` hoje é desconhecido (lacuna 12, `[V-05]`) e precisa ser respondido antes de F3, com a regra de resultado da seção 7.4.
  - **Servidor de inferência `core_owned` (F5):** é binário de terceiros baixado, e um Job não restringe arquivos nem rede. Ele só roda com contenção que nega saída e restringe arquivos (AppContainer sem capabilities de rede, ou integridade baixa), provada por teste de conexão de saída que falha `[V-20]`. Sem isso, F5 não começa, salvo exceção formal a `B3-03` aprovada pelo operador e por revisão independente.
  - **Listener TCP em loopback:** a arquitetura deixa o acesso em loopback TCP para a 4F (`phase4d5-0-architecture.md:317`), e I3 limita as superfícies do Gateway a stdio, named pipe ou UDS (`:78`). O listener do `llama-server` não é superfície do Gateway e só é chamado pelo transporte do Core com a chave da instância, mas qualquer processo local consegue alcançá-lo. Essa justificativa, ou a exigência de outro transporte, é item obrigatório da revisão de segurança de F5.
- **S-03 Segredos.** O registro guarda só caminhos em `secret_ref` e nunca lê o conteúdo. Segredos nunca aparecem em argv (convenção de `CO\chatgpt_web_bridge.py:7`), eventos, observações, decisões, prompts ou ambiente de worker (I10). Verificado por teste de canário.
- **S-04 Identidade antes do segredo** (seção 4.9).
- **S-05 Portas sensíveis.** A 19222 (CDP) nunca é conectada; encontrá-la escutando fora de sessão gera aviso (`LEIA-ME.md:36`).
- **S-06 Nenhum privilégio novo.** O Core continua sem administrador; não instala serviço, driver nem runtime; não grava registro, TDR, HAGS ou firewall; não cria tarefa agendada; não atribui a Job nem mata processo que não criou. Atualização de driver, política de sysmem e topologia de vídeo são ações do operador.
- **S-07 Evidência de adulteração e autoridade.** Descritores com hash e aprovações registradas. Operações que só apertam funcionam sem prova humana; operações que ampliam capacidade ou removem proteção (aprovar descritor ou homologação, ampliar orçamento, tirar quarentena, prioridade 0, levar a `enforce` uma chave que concede capacidade, `governor migrate`) exigem principal humano verificado por `human_workspace.verify_principal` e são recusadas para chamador dentro de Job governado ou com lease (seção 7.1.8, DEC-27). Quando `B3-04` existir, a prova dele substitui esse mecanismo. Nenhuma flag de linha de comando vale como prova.
- **S-08 Exposição do banco da máquina** `[V-02]`. Observações positivas persistidas nunca concedem sozinhas (confiança assimétrica), e os descritores ficam no arquivo com ACL do usuário.
- **S-09 Cadeia de suprimentos do runtime de GPU** (F4–F5): o operador baixa versões exatas, com pelo menos 14 dias de publicação, fixadas por SHA-256 e guardadas fora do repositório; o hash é conferido antes de toda partida; só formato GGUF, sem formatos baseados em pickle `[INF]`; o runtime roda só dentro de Job criado pelo Core, ligado a `127.0.0.1`, e dentro de contenção que nega saída de rede e restringe arquivos (S-02, `[V-20]`); o Core nunca baixa nada; revisão de segurança independente sem achados altos, com escopo nos hashes exatos de runtime e modelo e no código do pool host, como critério de entrada de F4, F5 e F6.
- **S-10 Registros limitados e sanitizados**, sem prompts (detalhe ≤ 512 caracteres; alternativas ≤ 4 KiB).
- **S-11 Sondas sem efeito colateral.** Sonda ativa desligada nas pontes web `[V-04]`; nunca endpoint de completion.
- **S-12 Saída de modelo local** é texto não confiável e proposta (I1); sem ferramentas, arquivos ou delegação (`cli.py:163-164`; `COORDINATOR.md:64`, `:77`).
- **S-13 Auditoria.** Toda concessão, empréstimo, transição de estado, quarentena e liberação é registrada com a tupla de identidade I.1.4 `(session_id, project, task_id, agent, launcher_profile)` e o token de fencing.

### 8.2 Mapa de fases para estágios, gates e impeditivos

| Fase | Estágio / nível | Gate G0–G3 | Precisa estar fechado antes | Ajuda a fechar (candidata; fecha só com a revisão própria) | Proibido na fase |
|---|---|---|---|---|---|
| **F0** Fundação | Estágios 1–3 (só aperta, exceto os três afrouxamentos listados na seção 7.1.1) | Nenhum gate novo; G0–G3 inalterados | `P8` aplicado ao banco da máquina e ao `coordination.sqlite` (migração só por comando, nenhuma coluna nova em `runs`, `[V-15]`) | `B3-08` §5.2.4 (concorrência por classe, teto pesado); políticas 6.1 e 6.2 (fencing, cancelamento), com C0 fora da evidência de 4D.5.3(a) até DEC-26; `B3-13` (`FULL`) | Qualquer afrouxamento além dos listados na seção 7.1.1; aumentar o limite de 12 aquisições por 60 s; ampliação sem prova humana (seção 7.1.8) |
| **F1** Observar | Estágios 1–2 | G0: `resources.status` somente leitura, só depois de `P9` (DEC-21) | `P9` para expor no G0; nada para a CLI local | Lacuna 11 (saúde proativa); lacuna 9 (observação de GPU) | Iniciar ou parar serviços; sonda ativa nas pontes web; concessão, expiração ou reconciliação disparada por status; qualquer escrita pelo G0 |
| **F2** Aconselhar | Estágio 3, consultivo | G0 | Pré-requisitos do Estágio 3 (`B3-02`/D1, `B3-07` tratado, `B3-15`), entregues na `v0.6.1` e presentes na versão em uso | Critério 4D.5.2 (alternativas registradas) | Mudar rota; negar com base em conselho |
| **F3** Impor (desenvolvimento e vaga única) | Estágio 3, imposição que só aperta, texto | G0; nenhuma mutação de Gateway | Pré-requisitos do Estágio 3 e `B3-01`, publicados na `v0.6.1` e presentes na versão entregue; `[V-05]` com resultado aprovado pela regra da seção 7.4 (senão, os itens de ponte ficam bloqueados); contrato das pontes aprovado (DEC-24) | `B3-08` itens 1 e 3–5; item 6 só se DEC-10 for aprovada como emenda | Despacho com escrita em arquivo; preempção; cancelamento automático; espera no caminho de despacho de workers (empréstimo só falha rápido enquanto `P10` e `B3-05` estiverem abertos); L2 na ordenação da fila |
| **F4** Homologação de GPU | Laboratório, cargas iniciadas pelo operador | Nenhum (fora do Gateway) | DEC-14 atendida e reconferida (release de segurança R580 mais recente); DEC-25; revisão de segurança independente sem achados altos; F0–F3 aceitas | — | Serviço permanente; rota real; mexer em TDR; execuções contínuas antes de A4.4 ao vivo passar |
| **F5** Inferência local em sombra | Estágio 3, sombra, texto | Nenhum; G1 não é exigido porque nada mutável é exposto | Pré-requisitos do Estágio 3; `B3-01` e `B3-02` publicados na `v0.6.1` (tag `v0.6.1` = `678e0f6`) e presentes na versão entregue; Opção A ou `[V-05]` aprovado (`B3-03`); contenção sem saída de rede `[V-20]` ou exceção formal a `B3-03`; listener TCP justificado; DEC-14 reconferida; revisão de segurança independente sem achados altos | K.3.4 (liberação ociosa) | Consumir saídas de sombra; partida ou reinício autônomo do pool host |
| **F6** Promoção | Estágio 5 / Nível 4 | G0 para leitura; G1/G2 só se operações mutáveis forem expostas; **G3 intocado** | `P10`, `B3-05`/`B3-06`, `B3-08` fechado, `B3-09` (paralelismo), `B3-12`, `B3-03` (negação por padrão com o proxy loopback autenticado por run implementado), `B3-04`, `B3-01`/`B3-02` publicados, `B3-15`, I9 sob contenção, testes de fronteira 4D.5.3(a)/(b); DEC-14 reconferida; revisão de segurança independente sem achados altos | Critério 4D.5.3(c) | Executor com arquivos (G3); preempção; `allowed_paths` sobrepostos em paralelo; serviço externo em despacho paralelo ou fora de ordem |

### 8.3 O que permanece intocado

- G0 continua somente leitura; G1, G2 e G3 não mudam. Nada nesta especificação despacha executor que escreve arquivos.
- Verify 9/9, `cargo test --locked`, homologação nativa Windows e revisão de segurança independente continuam exigidos como estão (critério 4D.5.8).
- Regra fail-closed geral: com qualquer impeditivo aplicável aberto, o sistema fica no estágio seguro e recusa promoção silenciosa (`phase4d5-0-impeditive-policies.md:23`).
- **Situação de `B3-01`, `B3-02`, `B3-07` e `B3-15`:** a `v0.6.1` foi publicada (`CHANGELOG.md` seção 0.6.1, de 26/11/2026; tag `v0.6.1` = `678e0f6`, de 27/11/2026, ancestral desta branch, que já está em 0.6.2) e contém a fixação de handles da mailbox no Windows, a identidade de diretório do launcher com `st_ino != 0`, o failover pós-spawn por `begin_worker_attempt` e o filtro de contrato headless antes de contar tentativa. A tabela de `phase4d5-0-architecture.md:452` ("aguarda publicação") é anterior a essa publicação. O que continua exigido é a integração na versão entregue e a revisão final do critério 4D.5.8.
- `B3-07` continua item separado.

---

## 9. Modos de falha e degradação

| # | Falha | Detecção | Degradação | Nunca |
|---|---|---|---|---|
| 1 | Banco do governor ocupado ou travado | `busy_timeout` de 20 s | Aquisição falha fechada com motivo repetível, como hoje; leituras do registro e do HAS mostram `unknown` | Conceder com erro |
| 2 | Tabelas novas não migradas | `rg_schema` | Comportamento antigo; recursos reportam `disabled: schema` | Migrar implicitamente |
| 3 | Escritores de versões mistas | `rg_schema`, `[V-15]` | Ativação do recurso recusada | Ativar com binário antigo escrevendo |
| 4 | `services.json` ausente, inválido ou com hash divergente | Carregador | Todos os serviços `unknown`/`unapproved`; roteamento como hoje (Health por falha) | Bloquear rota por `unknown` em F0–F2 |
| 5 | Tabela de sockets ilegível | Erro de sonda | `unknown` | Inferir `ready` |
| 6 | Ocupação de porta ou ligação fora de loopback | Dono, imagem ou endereço do listener | `identity_mismatch` + evento de segurança; quarentena em `core_owned` | Enviar o Bearer |
| 7 | ai-memory fora do ar (estado atual) | Sem listener + estado da tarefa | `unreachable` exibido; workers não afetados (MCP desligado); alerta | Bloquear (I9) |
| 8 | ai-memory com partida lenta | Tarefa em execução, sem listener | `starting` dentro do orçamento de 30 min | Alarme falso de travamento (R4) |
| 9 | Ponte web em pausa ou captcha | 429 com `Retry-After` ou pausa reportada | `paused` até `paused_until`; adiar; só sondas passivas | Sondar e prolongar a pausa |
| 10 | Login web expirado | O serviço reporta | `needs_input`; pedido de intervenção | Repetir automaticamente |
| 11 | Resultado ambíguo em serviço externo | Timeout depois do envio | `ambiguous`; reconciliação ATB antes do próximo uso | Repetir automaticamente |
| 12 | PDH indisponível ou LUID sem atribuição | Sonda | Dimensão GPU desligada; leases de GPU negados; CPU segue | Supor VRAM livre |
| 13 | NVML ou nvidia-smi ausente ou lento | Sonda | `gpu_band=unknown`; leases novos de GPU negados | — |
| 14 | Atualização de driver | Mudança de fingerprint | `unhomologated`; homologações revogadas; folga de JIT; repetir F4 | Reusar homologação antiga |
| 15 | TDR ou timeout de lançamento | Evento 4101 do provedor `Display` `[V-07]` ou relato do inquilino, conferidos pelo menos a cada 2 s com lease de GPU ativo | Quarentena do dispositivo; Job do inquilino criado pelo Core fechado imediatamente (DEC-25); nenhuma partida de pool host; CPU como alternativa; operador libera com prova humana | Tocar nas chaves de TDR; deixar o inquilino continuar submetendo trabalho |
| 16 | Crescimento de VRAM da área de trabalho | `F_peak` sobe | Para de admitir; drena inquilino ocioso; empréstimo em andamento pode falhar e repetir em CPU | Matar processos da área de trabalho |
| 17 | Transbordo para a RAM do sistema | Compartilhada por PID no PDH | Escada única da seção 5.3 (1º: `degraded`; 2º: drenagem + revogação da homologação; depois de re-homologar: quarentena); `gpu_band=critical` enquanto o transbordo persistir | Ignorar a lentidão |
| 18 | Desaceleração térmica ou de potência | Bits do NVML | `gpu_band=restricted`; preferir CPU | Preempção |
| 19 | Primeira partida longa por JIT | Relógio de partida com folga de JIT | Classificado como partida, não travamento | Abortar dentro da folga |
| 20 | Pool host morre | Fechamento do Job mata o servidor | Lease reclamado depois de ambos mortos; retry pela política 6.2 | Órfão |
| 21 | Servidor travado e vivo | Sondas falham, pid vivo | `unresponsive`. Em F5, e até DEC-23: quarentena da instância + alerta; só o operador reinicia. Em F6, com DEC-23: o detentor reinicia a própria árvore só com `in_flight = 0` ou com os empréstimos em andamento classificados pelo contrato não interativo da 4D.5.7, depois de confirmar a morte; chave nova | Takeover com o processo vivo; reinício autônomo em F5; cancelar empréstimo fora do contrato não interativo |
| 22 | Detentor morre com janela, ticket ou empréstimo | Reclaim + verificação de vivacidade | Liberação depois da morte provada; efeitos atrasados barrados pelo fence | — |
| 23 | Detentor vivo além do TTL | Reclaim | Renova; encaminha para a detecção de estagnação (4D.5.7) | Takeover |
| 24 | Falha parcial entre os bancos (DF-1) | `provisional` + `root_id` + identidade do detentor | Compensação pelo token no próprio processo; reconciliado pela raiz dona só depois de provada a morte do detentor | Reconciliar por outra raiz; reconciliar só por relógio com detentor vivo |
| 25 | Reboot | Mudança de `boot_id` | Reinventário, remapeamento de LUID, reclaim de detentores mortos | Confiar em PID ou LUID do boot anterior |
| 26 | Fila com starvation | Métricas de tempo de espera | Promoção anti-starvation | Promover para prioridade 0 |
| 27 | CPU como alternativa não admissível | Negação | Fica na fila até o prazo (R12) | Abortar |
| 28 | Hash de modelo ou runtime divergente | SHA-256 antes da partida | Partida recusada | Iniciar mesmo assim |
| 29 | iGPU reabilitado | Aparece como dispositivo novo | `unhomologated`, excluído | Contar como capacidade |
| 30 | Abandono do runtime | Conferido a cada troca de pin | Mantém o pin; Vulkan secundário; CPU garantida | Atualizar sem nova homologação |
| 31 | Tabelas de decisão e observação crescendo | Retenção | Anéis e limites (DEC-06) | Crescimento sem limite |

**Escadas de degradação:**
- Trabalho: GPU → CPU → remoto (só com `remote_ok`) → fila → falha com motivo.
- Serviço: `ready` → `degraded` → `draining` → `stopped`.
- Registro ilegível: caminhos sem GPU se comportam exatamente como em `daa3b82`, e a admissão de GPU é negada.

---

## 10. Plano faseado e critérios de aceite

**Regras comuns a todas as fases**
- Nada se promove sozinho. Cada chave de recurso começa em `off`; só um comando do operador, registrado como evento, a muda para `observe`, `advise` ou `enforce`. Levar a `enforce` uma chave que concede capacidade exige prova humana e é recusado para chamador dentro de Job governado ou com lease (seção 7.1.8, DEC-27); voltar para um modo mais restrito, não.
- **Critérios com medida de desempenho:** comandos fixados no relatório, n repetições em pares e em ordem alternada, mediana com intervalo de confiança de 95% (bootstrap) comparada a limiares explícitos. Nenhum critério usa p95 de amostra pequena nem confirmação subjetiva.
- Cada execução de aceite gera um relatório JSON de evidência com SHA do commit, identificação do host (sem dados pessoais) e horários, separando testes automatizados de homologação nativa.
- Reverter é voltar a chave para o modo anterior. As tabelas aditivas ficam e são ignoradas.
- G0–G3, `B3-xx`, `P8`–`P10`, Verify 9/9, `cargo test --locked`, homologação nativa e revisão independente continuam exatamente como especificados.
- Critérios com números marcados `[PROP]` usam os limiares aprovados em DEC-20.

```mermaid
flowchart LR
    F0["F0 Fundação\nclasses 64/16, fencing,\ncorreções de lease"] --> F1["F1 Observar\nregistro + inventário\n(somente leitura)"]
    F1 --> F2["F2 Aconselhar\ndecisões em sombra"]
    F2 --> F3["F3 Impor\nexec, janelas,\nserviços de vaga única"]
    F3 --> F4["F4 Homologar GPU\n(laboratório, operador)"]
    F4 --> F5["F5 Inferência local\nem sombra"]
    F5 --> F6["F6 Promoção\n(Estágio 5)"]
    DRV["DEC-14 release de segurança\nR580 mais recente (operador)"] -.->|"bloqueia"| F4
    REV["revisão de segurança\nindependente por fase"] -.->|"bloqueia"| F4
    REV -.->|"bloqueia"| F5
    REV -.->|"bloqueia"| F6
    V61["v0.6.1 publicada: B3-01/02/07/15\n(tag 678e0f6); falta integrar\nna versão entregue"] -.->|"pré-requisito"| F2
    V05["V-05 aprovado\n(regra da seção 7.4)"] -.->|"bloqueia itens de ponte"| F3
    AC["contenção sem saída de rede\n(V-20) ou exceção B3-03"] -.->|"bloqueia"| F5
    S5["P10, B3-05/06, B3-08, B3-09,\nB3-12, B3-03, B3-04, I9"] -.->|"bloqueia"| F6
```

### F0: Fundação (classes, fencing, correções de lease)

- **Entrada:** aprovação das seções 7.1 e 7.5; DEC-01, DEC-02, DEC-03, DEC-04, DEC-26, DEC-27 e DEC-28 decididas; `[V-15]` concluída (banco do governor e `coordination.sqlite`); `[V-22]` verificada.
- **Conteúdo:** classes e orçamentos (absorvendo o 64/16 de `348e6ae`), orçamento agregado de CPU e admissão por faixa das classes fora do teto global, sublimites de taxa dentro do limite de 12, capacidade ponderada e teto pesado, fencing, consistência entre bancos, correções C0–C6, separação entre apertar e ampliar (seção 7.1.8), esquema aditivo e comando `governor migrate`.
- **Critérios de aceite:**
  - **A0.1 (64/16).** Unidade: lease de `launch` devolve `max_subprocesses=64`; lease de worker devolve 16; as chaves de compatibilidade conferem. Nativo Windows, com um filho que cria N processos dormentes: no Job de cliente lançado, o 17º processo nasce e o **65º é recusado**; nos Jobs de worker e de `dev_exec`, o **17º é recusado** (ActiveProcessLimit); `--max-processes 8` resulta em 8.
  - **A0.2 (DEC-01, admissão).** Os resultados esperados são derivados das fórmulas (`effective_concurrency_cap`, `governor.py:277-287`; teste `active_count >= eff_cap`, `:702-706`; capacidade ponderada da seção 7.1.2), e não escritos à mão. Caso discriminante na faixa `restricted` (teto 1): com 1 lease `coordinator_client` ativo, um lease de worker é admitido com a configuração "separado" e negado com "contado". Na faixa `normal`, com 3 leases `coordinator_client`, o worker é admitido nas duas configurações (3 < 4 e 3×2 + 2 = 8 ≤ 8), e o teste confere isso para provar que a fórmula foi aplicada. Em `restricted` e `critical`, um segundo `coordinator_client` é negado com `class_budget_exceeded`, e `terminal` e `service_host` novos são negados. Na faixa `emergency`, todas as classes são negadas.
  - **A0.3 (C1).** `request_cancel` num worker vivo e anexado mantém o lease ativo; ele só é liberado por `confirm_exit` ou depois da morte provada. Um cancelamento recusado (run terminal) não libera nada.
  - **A0.4 (C2).** Pid e `create_time` são anexados antes de retomar o processo. Com falha injetada no `attach`, o filho é morto, o lease é liberado e o run falha, sem órfão. Dono morto com worker vivo: o lease continua ativo. Ambos mortos: o lease é reclamado.
  - **A0.5 (C0).** Falha injetada entre `acquire_lease` e `INSERT runs` não deixa lease ativo (compensação pelo token, ou reconciliação depois da morte do detentor, com `provisional_reconciled`). Uma segunda raiz não reconcilia o lease da primeira. **Detentor vivo e lento:** um processo real segura a reserva por mais de 60 s (pausa injetada antes do commit da coordenação) e o lease provisório sobrevive a reclaims de outros processos da mesma raiz. Confirmação que afeta 0 linhas faz rollback do run, que nunca fica visível. `run_worker` com lease não confirmado ou token vencido falha sem spawn.
  - **A0.6 (fencing).** Token velho afeta 0 linhas e grava `fence_violation`. Teste de propriedade com 1000 intercalações semeadas de aquisição, liberação, reclaim e morte entre 2 e 3 processos reais: nenhuma vaga liberada com detentor vivo, nenhum efeito com token velho aplicado, tokens estritamente crescentes.
  - **A0.7 (compatibilidade).** Migração idempotente (executada duas vezes). O módulo governor de `daa3b82`, rodando como subprocesso sobre um banco de pytest migrado, adquire, libera e reporta status. As suítes existentes de governor, `os_pressure` e `test_phase4d52_heterogeneous_and_atb.py` passam sem modificação.
  - **A0.8 (sem regressão).** Replay de um conjunto fixo de cenários com sondas fixas produz negações idênticas para chamadores antigos, inclusive `launch` e `exec` nas negações de taxa (o limite de 12 por 60 s não muda), exceto os casos dos afrouxamentos da seção 7.1.1 (DEC-01 e orçamentos), que ficam listados um a um no relatório.
  - **A0.9 (C5).** Com um lease `coordinator_client` já ativo, abrir um segundo e um terceiro não muda a taxa aplicada aos workers além do piso de 5% de cada Job. Com faixa estável por 60 s, o número de escritas de `last_band` é zero.
  - **A0.10 (C6).** `PRAGMA synchronous` = `FULL` nos commits de concessão; custo medido no C: e registrado `[V-14]`.
  - **A0.11 (CPU agregada, nativo Windows).** Em cada faixa (`normal`, `elevated`, `restricted`, `critical`, forçada pela sonda injetável), com 3 clientes de coordenação admitidos antes da mudança de faixa, mais workers, mais um `terminal` e um `service_host` falsos: a soma das taxas de CPU efetivamente aplicadas aos Jobs (lidas de volta com `QueryInformationJobObject`) fica ≤ B sempre que 5% × n ≤ B, e a parte agregada de cada classe fora do teto fica ≤ `cpu_class_share` do restante.
  - **A0.12 (taxa da máquina).** 12 aquisições de classes misturadas (`launch`, `exec`, worker) em 60 s: a 13ª é negada com `rate_limit_exceeded`, qualquer que seja a classe; o sublimite de classe nega antes, quando menor; `acquired` gravado por binário antigo conta como `legacy`.
  - **A0.13 (apertar contra ampliar, adversarial).** Um processo de agente dentro de um Job `coordinator_client` (e um descendente dele) tenta cada operação de ampliação da seção 7.1.8 (aumentar orçamento por `class-budget` e por `governor config --coordinator-max-subprocesses`, limpar quarentena, aprovar descritor e homologação, `--priority 0`, `enforce` de chave que concede capacidade, `governor migrate`) e é recusado em todas, com evento. Sem principal humano válido, a mesma operação fora do Job também é recusada. As operações de aperto passam.

### F1: Observar (registro e inventário somente leitura)

- **Entrada:** F0 aceita; DEC-05, DEC-06, DEC-07, DEC-08 e DEC-29 decididas; `[V-02]` e `[V-03]` verificadas.
- **Conteúdo:** `governor status --services` e `--devices`; inventário, fingerprint e telemetria de dispositivo; substituição de `probe_local_hardware`; `resources.status` no G0 só depois de `P9` (DEC-21).
- **Critérios de aceite:**
  - **A1.1 Derivação de estados.** Serviços falsos em portas loopback efêmeras: subir e descer produz `stopped`, `ready` e `unreachable` na primeira chamada do Core depois do intervalo. Com relógio injetado, observação velha produz `unknown` e nunca `ready`; 15 min + 1 s sem sonda produz `unknown`.
  - **A1.2 Conferência no host**, condicionada ao estado observado do listener na hora do teste (`Get-NetTCPConnection -LocalPort 49374`):
    - listener ausente e tarefa fora de execução (o estado de 01/12): `ai-coordinator governor status --services` mostra o ai-memory **exatamente** como `unreachable` (nunca `stopped`, porque o descritor declara `stop.method=none`), com proveniência `measured`, idade < 60 s e o último resultado da tarefa diferente de 0 citado como evidência negativa;
    - tarefa em execução sem listener, dentro do orçamento de 30 min: `starting`;
    - listener presente com identidade conferida: `ready`.
  - O relatório registra qual dos três casos foi observado.
  - **A1.3 Validação de descritor.** Host não loopback, nome de host, porta fora da faixa ou segredo inline são recusados com motivo; hash divergente produz `unapproved`.
  - **A1.4 Ocupação de porta.** Processo de teste escutando na porta do descritor produz `identity_mismatch`; listener em `0.0.0.0` produz `identity_mismatch` com `exposure_flag=non_loopback_bind`.
  - **A1.5 Canário de segredo.** Uma string canária do arquivo de configuração tem zero ocorrências no banco do governor, eventos, decisões e logs, e em nenhuma linha de comando (varredura de `Win32_Process`).
  - **A1.6 Portas e completions.** A porta 19222 nunca é conectada (espião de `connect`); zero chamadas de completion (espião).
  - **A1.7 Inventário.** Saídas reais sanitizadas, guardadas como fixtures (CSV do nvidia-smi, amostra PDH, CIM; UUID e serial redigidos), reproduzem: 750 Ti com CC 5.0, 2048 MiB, `display_active`, 566.36, `behind_security_baseline`, não elegível; HD 530 `disabled`, não elegível; CPU elegível. Um smoke ao vivo no host confere.
  - **A1.8 Fingerprint.** Estável em 100 sondas. Mudança de `boot_id` remapeia o LUID sem mudar o fingerprint. Mudança simulada de driver gera fingerprint novo, `unhomologated` e evento.
  - **A1.9 Telemetria.** Série de 30 min: `memory.used` do NVML e dedicada do PDH concordam em ±32 MiB `[PROP]` em pelo menos 95% das amostras pareadas, a mesma tolerância de `[V-01]` (a diferença medida hoje foi ~6 MiB). VRAM total nunca é usada como capacidade (teste).
  - **A1.10 Invariância de admissão.** Decisões idênticas com F1 ligada e desligada no conjunto de replay.
  - **A1.11 Custo e pegada.** Sonda dentro do processo ≤ 50 ms p95; nos testes de sonda em processo, `subprocess` é substituído por um dublê que lança exceção; sondas com subprocesso são atribuídas a Job (verificado), e um teste nativo prova que a atualização de catálogo do `opencode` e do `agy`, pelo wrapper atual, termina dentro do Job `core_probe` com os limites por comando da seção 7.3. Antes e depois da execução, nenhuma tarefa agendada, serviço ou listener novo no host (diff de `Get-ScheduledTask` e portas em escuta). Hash do `coordination.sqlite` inalterado.
  - **A1.12 G0 (se DEC-21 e `P9`).** `resources.status` recusa escrita e devolve proveniência e idade (teste de contrato). Chamá-lo 100 vezes não abre `BEGIN IMMEDIATE`, não concede, não expira e não reconcilia nada: o hash do banco de teste do governor (com tickets e provisórios plantados) fica igual antes e depois.

### F2: Aconselhar (sombra)

- **Entrada:** F1 aceita; DEC-22 decidida (F2 roda com ou sem fingerprints); pré-requisitos do Estágio 3 (`B3-02`/D1, `B3-07` tratado, `B3-15`), entregues na `v0.6.1`, presentes na versão em uso.
- **Conteúdo:** alocação consultiva, `rg_decision`, fila em sombra sobre traces reais do `exec`, anotações `would_skip` em `route_plan`.
- **Critérios de aceite:**
  - **A2.1 Registro de decisão.** Toda decisão com ≥ 2 candidatos registra todas as alternativas com códigos de motivo. Candidato `stale`, `estimated` ou `unknown` nunca é escolhido (teste dedicado, espelhando `phase4d5-0-architecture.md:492`).
  - **A2.2 Fila em sombra.** Sobre traces gravados do `exec` e ≥ 1000 sequências aleatórias semeadas, só propriedades de ordem e um limite que de fato vale:
    - ordem `(effective_priority, first_seen_seq)` por pool;
    - nenhuma ultrapassagem, exceto a conservadora do passo 4, e cada ultrapassagem registrada não atrasa a cabeça do pool (verificado contra a simulação sem ela);
    - nenhuma reaquisição à frente de quem espera;
    - promoção anti-starvation acontece em W ± 1 s de espera e nunca chega a 0;
    - com chegadas limitadas na simulação, espera de cada ticket ≤ atraso de promoção + soma dos tempos de posse dos tickets à frente dele no momento da entrada (não "W + maior tempo de posse", que não vale para uma fila FIFO correta);
    - exclusividade nunca violada.
  - **A2.3 Anotação de rota.** `unreachable` fresco gera `would_skip`, e a seleção de rota fica inalterada (diff zero).
  - **A2.4 GPU neste host.** Todo candidato de GPU é rejeitado com `device_not_eligible`/`driver_below_baseline`.
  - **A2.5 Limites.** Registros ≤ 4 KiB; zero ocorrências do canário.
  - **A2.6 Sem efeito.** Nenhuma mudança de comportamento observável no replay.

### F3: Impor nas atividades de desenvolvimento e nos serviços de vaga única (só aperta)

- **Entrada:** resultados de sombra revisados pelo operador; DEC-09, DEC-11 e DEC-24 decididas; pré-requisitos do Estágio 3 (`B3-02`/D1, `B3-07` tratado, `B3-15`) e `B3-01`, publicados na `v0.6.1` e presentes na versão entregue, porque F3 muda o roteamento de workers e o contrato das pontes; `[V-05]` com resultado aprovado pela regra da seção 7.4 (se reprovado, os itens de ponte ficam fora de F3); revisão de `B3-08` agendada (esta fase é candidata aos itens 1 e 3–5, e ao 6 só se DEC-10 for aprovada como emenda; o fechamento vem só dessa revisão).
- **Conteúdo:** fila e janelas em modo de imposição para `exec` e `core_probe`; empréstimos nas pontes, só com falha rápida (contrato aprovado; `borrow()` só no pai `run_worker`, seção 4.10); pulo de rota sem consumir tentativa; identidade antes do segredo; afinidade e prioridade da classe pesada.
- **Critérios de aceite:**
  - **A3.1 Replay do incidente** (`phase4d5-0-impeditive-policies.md:93`). Comandos fixados no relatório: pesado 1 = `pytest -q` completo sem xdist; pesado 2 = `cargo build --locked -j 2` no `desktop/src-tauri`; teste leve = `pytest -q tests/test_resource_governor.py` (ou o módulo fixado na aprovação). Linha de base: o teste leve sozinho, n = 9. Ensaio: os três pedidos juntos em 4 núcleos, n = 9, alternando com a linha de base. Critérios: nunca dois pesados ao mesmo tempo (registro de leases); mediana do teste leve sob carga ≤ 1,5× a mediana da linha de base `[PROP]`, com o limite superior do intervalo de confiança de 95% ≤ 2× (no incidente, foi 5×).
  - **A3.2 Reaquisição no mesmo segundo.** Quando o liberador pede de novo no mesmo segundo, quem esperava vence (determinístico).
  - **A3.3 Espera sem custo.** Zero spawns e zero chamadas de LLM durante esperas (contador).
  - **A3.4 Vivacidade do detentor.** Com o detentor morto, o próximo só recebe depois da morte verificada; detentor vivo além do TTL nunca é assumido (análogo a 4D.5.3(b)).
  - **A3.5 Serviço de vaga única** com GeminiWeb falso: dois runs; o segundo recebe negação imediata do registro (`service_busy`), a rota é pulada sem consumir tentativa e sem cooldown do cliente, e **nada espera** no caminho de despacho; resultado ambíguo não é repetido. O empréstimo é adquirido pelo pai `run_worker` antes do spawn, e a ponte não abre o banco do governor (espião de abertura de arquivo). Teste de propriedade: nunca 2 empréstimos simultâneos, nunca antes de `paused_until`, cota diária respeitada.
  - **A3.6 Identidade antes do segredo.** Com ocupante de porta, a ponte não envia a requisição (teste da ponte).
  - **A3.7 Contenção de CPU.** `0xC` e `BelowNormal` aplicados à classe pesada; Job recusado faz o pedido falhar fechado.
  - **A3.8 Rotas.** Ordem e conjunto de candidatos iguais aos de hoje, exceto pulos registrados com motivo e alternativas; o pulo não consome tentativa.
  - **A3.9 Pré-aquecimento (só se DEC-09 aprovar).** O mecanismo é provado com um serviço falso que imita o `chatgptweb` (partida fixa de 30–60 s): n = 20 pares alternados com e sem `prepare_service`; a partida acontece fora do timeout do worker em todos; a mediana do tempo observado pelo worker cai pelo menos o tempo de partida menos 5 s, com intervalo de confiança de 95% que não cruza zero; zero completions durante o `prepare_service` (espião). Medir no serviço real é opcional, exige aprovação do operador pela exposição de conta e ToS (`LEIA-ME.md:43`), usa no máximo 6 pares e só relata a mediana, sem critério de p95.

### F4: Homologação de GPU (laboratório, cargas iniciadas pelo operador)

- **Entrada:** F0–F3 aceitas; DEC-14 atendida e reconferida na entrada (release de segurança R580 mais recente disponível, instalado pelo operador); DEC-15, DEC-16, DEC-17, DEC-18, DEC-20 e DEC-25 decididas; pins aprovados (hash, ≥ 14 dias); revisão de segurança independente sem achados altos do plano, dos hashes exatos de runtime e modelo e do código da fase; `[V-01]`, `[V-06]`, `[V-07]`, `[V-09]`/`[V-10]`, `[V-16]`, `[V-19]`, `[V-21]` e `[V-23]` verificadas.
- **Conteúdo:** admissão de VRAM, faixa de GPU, disjuntor com fechamento do Job do inquilino, homologação e referência sequencial. Tudo roda via `exec` como `benchmark_gpu`, prioridade 2, com `device_request` e lease exclusivo do dispositivo, e o pai governado confere TDR pelo menos a cada 2 s. **Até A4.4 ao vivo passar, só execuções únicas e com duração limitada** (por exemplo, ≤ 5 min por execução `[PROP]`); o soak de A4.6 vem depois.
- **Critérios de aceite:**
  - **A4.1 Verificação do runtime.** Depois da troca de driver, homologações anteriores revogadas e fingerprint novo; autoteste registrado com tempo da primeira partida (JIT), medido a frio depois de limpar o cache.
  - **A4.2 Admissão de VRAM.** Testes de fixture para as duas fórmulas; fronteira: pedido igual a `H` é admitido e `H + 1` é negado. Ao vivo: um inquilino sintético (benchmark OpenCL ou runtime fixado) declara N MiB, e o pico PDH por PID fica ≤ N + 64 MiB nas 9 repetições pareadas; declaração acima de `H` é negada com `vram_reservation_limit`.
  - **A4.3 Violação.** Superalocação deliberada gera evento em até 3 amostras.
  - **A4.4 Disjuntor de TDR.** Fixture: evento 4101 do provedor `Display` põe o dispositivo em quarentena e nega leases de GPU; o caminho de CPU continua; só comando do operador com prova humana limpa; pool host não parte com o dispositivo em quarentena. **Ao vivo, nativo:** um inquilino sintético continua submetendo trabalho depois de uma perda de dispositivo simulada (relato `VK_ERROR_DEVICE_LOST`/`cudaErrorLaunchTimeout` injetado pelo próprio inquilino de teste, sem provocar TDR real) e é encerrado pelo fechamento do Job em até X s `[PROP]` (2 s de detecção + fechamento), medido e registrado.
  - **A4.5 Térmico.** Fixture térmica leva a `gpu_band=restricted`, e leases novos de GPU são negados.
  - **A4.6 Homologação**, para cada backend (CUDA 12.4, Vulkan) e cada modelo aprovado:
    1. carga: pico de VRAM medido; declarado = pico + 10%;
    2. latência máxima de lote único < 500 ms e tempo máximo por dispatch ≤ 50 ms `[PROP]` com o `-ub` escolhido (método de `[V-23]`);
    3. soak de 30 min sob uma carga de área de trabalho roteirizada e fixada no relatório (por exemplo, reprodução de vídeo e rolagem automatizada de páginas, a mesma em toda homologação): zero TDR, temperatura < 80 °C, zero transbordo e sem desaceleração persistente, definida como bits de desaceleração térmica ou de potência em ≥ 3 de 5 amostras consecutivas `[PROP]` (a mesma regra do `gpu_band=restricted`);
    4. referência sequencial contra o mesmo modelo em CPU (`-t 2`, governado): n ≥ 9 pares em ordem alternada; relatório com `setup_ms`, `first_gpu_ms` e medianas em regime; homologa só com ganho de p50 ≥ 1,5× `[PROP]`; resultados brutos versionados (o script OpenCL de `df47a50` não versionou nenhum).
  - **A4.7 Sem impacto no monitor**, só com sinais medidos: zero eventos de recuperação do driver de vídeo (4101 do provedor `Display`) no log System durante a janela de aceite; e, sob a carga roteirizada de A4.6, a latência de quadro da área de trabalho (método de `[V-23]`) com p99 ≤ 2× o p99 da mesma carga sem inquilino de GPU, em n ≥ 5 janelas alternadas `[PROP]`.
- **Saída:** registros `has_homologation` aprovados pelo operador.

### F5: Pool de inferência local em sombra

- **Entrada:** F4 aceita com ao menos uma homologação aprovada; DEC-19 e DEC-23 decididas (em F5, só o operador inicia ou reinicia o pool host); Opção A ou B decidida por `[V-05]` com a regra da seção 7.4; pré-requisitos do Estágio 3 e `B3-01`/`B3-02` publicados na `v0.6.1` (tag `678e0f6`) e presentes na versão entregue, por ser caminho de despacho; descritor `localinfer-nv0` aprovado com prova humana; `[V-18]` verificada; **contenção que nega saída de rede e restringe arquivos provada (`[V-20]`)**, ou exceção formal a `B3-03` aprovada pelo operador e por revisão independente; listener TCP em loopback justificado contra `phase4d5-0-architecture.md:317` e I3; DEC-14 reconferida na entrada; **revisão de segurança independente sem achados altos**, com escopo nos hashes exatos de runtime e modelo e no código do pool host; 4F continua desligada.
- **Conteúdo:** pool host `core_owned`; W1 em sombra nas rotas `triage`/`extract`; W2 só com consumidor aprovado.
- **Critérios de aceite:**
  - **A5.1 Registro.** Serviço com hash de identidade fixado, escutando só em `127.0.0.1`; o teste de exposição passa; a chave não aparece em nenhuma linha de comando nem evento.
  - **A5.2 Contenção.** Matar o pool host remove o servidor em até 2 s; o lease só é reclamado depois de ambos mortos; um tomador com a chave antiga recebe 401.
  - **A5.3 Crescimento alheio.** Crescimento injetado de VRAM alheia interrompe empréstimos novos e drena instância ociosa; empréstimo em andamento termina.
  - **A5.4 Desvio**, pela escada única da seção 5.3: a 1ª violação (VRAM por PID acima de reservado + 64 MiB por 3 amostras) deixa a instância `degraded`; a 2ª gera drenagem e revogação da homologação do modelo; uma violação depois de re-homologar põe o dispositivo em quarentena. Transbordo injetado segue a mesma escada e põe o `gpu_band` em `critical` enquanto persiste.
  - **A5.5 Quarentena.** TDR injetado põe o dispositivo em quarentena e fecha o Job do inquilino; a próxima unidade vai para CPU com motivo registrado, sem consumir tentativas de worker; o pool host não reinicia; só o operador limpa, com prova humana.
  - **A5.6 Sombra.** W1 roda depois do resultado primário, em prioridade 2. Janelas alternadas com sombra ligada e desligada (n ≥ 10 janelas de cada, mesma carga fixada): a mediana da latência da rota primária com sombra fica dentro de uma tolerância justificada pela variância medida nas janelas sem sombra (por exemplo, a metade da largura do intervalo de confiança de 95% da diferença entre janelas sem sombra), sem p95 de amostra pequena. A concordância é registrada com proveniência; zero saídas de sombra consumidas.
  - **A5.7 Ociosidade.** Depois de `idle_ttl` (±5 s), a instância para e a VRAM volta ao nível alheio em até 10 s; o uso seguinte paga a partida declarada, e a decisão a contabiliza.
  - **A5.8 Contenção de rede e arquivos.** De dentro da contenção do servidor, uma conexão de saída para endereço externo e para outro serviço loopback falha; leitura fora do executável e do modelo fixados e escrita fora do cache governado falham; o transporte do Core alcança o listener loopback.
  - **A5.9 Servidor travado em F5.** Com o servidor vivo e sem responder, a instância vai para `quarantined` com alerta; nada é reiniciado nem morto automaticamente; empréstimos em andamento não são cancelados.

### F6: Promoção (candidato de rota local e paralelismo)

- **Entrada:** aprovação do operador com evidência de sombra; pré-requisitos do Estágio 5: `P10`, `B3-05`/`B3-06`, `B3-08` fechado, `B3-09` (paralelismo), `B3-12`, I9 sob contenção, testes de fronteira; e, pela Classe 2 da arquitetura (`phase4d5-0-architecture.md:457`, "bloqueia 4D.5.3, paralelismo e Gateway G1–G3") e pela regra fail-closed geral (`phase4d5-0-impeditive-policies.md:23`): `B3-03` (negação por padrão com o proxy loopback autenticado por run implementado), `B3-04`, `B3-01`/`B3-02` publicados e integrados, `B3-15`; DEC-14 reconferida; revisão de segurança independente sem achados altos; DEC-23 para partida autônoma do pool host; DEC-25 e DEC-26 aprovadas.
- **Critérios de aceite** (critérios 4D.5.3 de `phase4d5-0-architecture.md:493`, estendidos):
  - **A6.1 (a)** Cenários de fronteira com leases de dispositivo e com serviços `core_owned` e recursos do governor: fencing verificado até o efeito colateral, com a janela residual da seção 7.1.4 declarada; N processos disputando 1 lease de GPU, e exatamente um vence; retry pós-spawn com reconciliação; zero efeitos duplicados; testes de propriedade em DAGs aleatórios com alocações em GPU, CPU e remoto. **Serviços externos (`chatgptweb`, `geminiweb`) ficam fora**: o fence deles termina na fronteira do Core e os efeitos não se desfazem, então 4D.5.3(a) não pode ser demonstrado para eles; em F6 eles continuam serializados, com vaga única e sem repetição automática, e nunca entram em despacho paralelo ou fora de ordem (o teste confirma isso).
  - **A6.2 (b)** Lease abandonado só é assumido depois de a árvore do detentor estar morta, com o token antigo registrado e invalidado.
  - **A6.3 (c)** Uma missão de referência com ramos independentes (triagem local + análise remota, ou embeddings/rerank locais) termina mais rápido que a referência sequencial equivalente, sem aumento de retrabalho, com custos e limites declarados.
  - **A6.4 Cadeia de alternativas.** Com a GPU em quarentena, o trabalho vai para CPU, depois para remoto quando `remote_ok`, ou é adiado quando `local_only`; nunca é abortado.

**Fases opcionais** (cada uma com aprovação própria): W2 quando houver consumidor; W3; Ollama; mover o monitor para o iGPU.

---

## 11. Plano de testes

- **Local:** arquivos novos `tests/test_phase4d53_*`. Fixtures reais sanitizadas em `tests/fixtures/hw/` (UUID e serial redigidos).
- **Isolamento:**
  - todo teste de governor usa o override que só vale sob pytest (`governor.py:309-314`) com banco temporário; o banco de `ProgramData` nunca é tocado;
  - serviços falsos em portas loopback efêmeras;
  - nenhuma ponte web real e nenhuma carga de GPU no CI; testes dependentes de GPU ficam desligados por padrão e marcados como laboratório.
- **Unidade:**
  - esquema e migração (idempotência, `min_writer_version`);
  - resolução de classe, orçamentos, contrato de retorno e chave de compatibilidade;
  - capacidade ponderada e teto pesado;
  - ordem de negação (tabela 7.1.3), inclusive compatibilidade com a ordem antiga;
  - fórmula de VRAM nas duas variantes, com fronteira `H` / `H + 1`;
  - máquinas de estado de serviço e de dispositivo por tabela, cobrindo todos os pares de transição legais e ilegais;
  - enumeração fechada de códigos de motivo;
  - frescor com relógio injetado;
  - hash de fingerprint;
  - tipagem de proveniência: `[EST]` recusado onde se exige medida.
- **Propriedade (semeados, ≥ 1000 casos cada):**
  1. nunca dois leases exclusivos no mesmo dispositivo;
  2. soma das reservas ≤ `U − F_peak − S` em toda concessão;
  3. nunca liberar vaga com detentor vivo;
  4. tokens de fencing estritamente crescentes;
  5. FIFO por pool, ultrapassagem só conservadora (sem atrasar a cabeça) e promoção anti-starvation em W ± tolerância;
  6. exclusividade de janela;
  7. `unknown` nunca disponível;
  8. soma das taxas de CPU aplicadas ≤ B sempre que 5% × n ≤ B, em qualquer mistura de classes (seção 7.1.1);
  9. aquisições de todas as classes ≤ 12 em qualquer janela de 60 s;
  10. lease provisório com detentor vivo nunca é reconciliado.
- **Integração com vários processos:** 2 a 3 processos Python reais disputando com `BEGIN IMMEDIATE`; falha injetada entre os bancos; falha no `attach`; banco ocupado.
- **Injeção de falha:** funções de sonda injetáveis, no padrão `_probe_fn` do governor, para erro de NVML, contador PDH ausente, TDR, transbordo, pico de VRAM alheia, ocupante de porta e hash divergente.
- **Nativo Windows** (execução de homologação, nunca no CI): limites de Job (inclusive 64/16, com o 65º e o 17º recusados); soma das taxas de CPU aplicadas por faixa (A0.11); afinidade com Jobs aninhados `[V-08]`; atualização de catálogo dentro do Job `core_probe`; leitura de PDH e NVML reais; estado de tarefa por COM; dono de socket; semântica de morte por Job; encerramento do inquilino de GPU na quarentena (A4.4); varredura de linha de comando.
- **Segurança:** validação só loopback; canário de segredo; ocupante de porta; porta sensível nunca conectada; adulteração de descritor (hash); toda operação de ampliação da seção 7.1.8 é recusada sem principal humano válido e sempre que vem de processo dentro de Job governado ou com lease (A0.13; provar só que a flag existe não basta); a ponte nunca abre o banco do governor; nenhuma rede a partir do sandbox do worker; nenhuma saída de rede a partir da contenção do servidor de inferência (A5.8).
- **Compatibilidade:** governor de `daa3b82` contra banco migrado; suítes existentes sem modificação.
- **Smoke no host** (manual, somente leitura): comandos de status comparados com `Get-NetTCPConnection`, nvidia-smi e `Get-Counter`.
- **Benchmarks** (F4–F6, executados pelo operador): referência sequencial com repetições pareadas em ordem alternada, na metodologia do script OpenCL de `df47a50`; sempre sob `disk:D` livre e nunca em paralelo aos benchmarks do AI Memory.
- **Separação de evidência:** testes automatizados não valem como homologação nativa; cada relatório distingue os dois.

---

## 12. Riscos

| ID | Risco | Probabilidade/impacto | Mitigação |
|---|---|---|---|
| RS-01 | Migração do banco da máquina quebra outros worktrees ou clientes (R1) | Média/alto | Só aditivo; `governor migrate` explícito; `[V-15]`; ativação só com todos os escritores novos; ensaio em pytest |
| RS-02 | DEC-01 permite sobrecarga por clientes interativos, inclusive trabalho pesado que o harness roda direto dentro do Job (seção 6.4, E4) | Média/médio | Teto próprio de 3, e de 1 em `restricted`/`critical`; `terminal` e `service_host` sem leases novos nessas faixas; `emergency` nega tudo; orçamento agregado de CPU da classe (fração de B, seção 7.1.1), que mantém a soma de todos os Jobs ≤ B. Um Job sozinho não mantém a folga de `B3-08` §5.2.1 no agregado; é o orçamento agregado que mantém (A0.11) |
| RS-03 | Falso positivo de travamento em partida lenta (R4) | Média/médio | `startup_max` declarado, folga de JIT, 30 min para o ai-memory |
| RS-04 | Estimativa apresentada como medida (R10) | Média/alto | Proveniência tipada; `[EST]` nunca capacidade; tabelas de vazão nunca usadas |
| RS-05 | TDR na GPU do monitor derruba a área de trabalho ou a máquina; inquilino que continua submetendo trabalho depois da perda do dispositivo leva a TDRs repetidos e a bugcheck | Baixa/crítico | Disjuntor no primeiro TDR com fechamento imediato do Job do inquilino (DEC-25) e detecção a cada ≤ 2 s; runtime que aborta ao perder o dispositivo; lotes < 500 ms e dispatches ≤ 50 ms (preempção DMA); F4 só com execuções únicas até A4.4 ao vivo; soak; chaves de TDR intocadas; A4.7 medido |
| RS-06 | Abandono dos runtimes para Maxwell (CUDA 13, PyTorch 2.14, builds CUDA 12 podem sumir) | Alta/médio | Vulkan como secundário; pins com hash; CPU como alternativa garantida |
| RS-07 | Drivers e SO sem correção de segurança (566.36 atrasado, HD 530 em fim de vida, Windows 21H2 sem serviço) | Alta/alto | Gate DEC-14; HD 530 fora; risco residual registrado em toda aprovação de F4 em diante |
| RS-08 | Variação e fragmentação de VRAM pela área de trabalho; transbordo mascara falta de memória | Alta/médio | `F_peak` em 10 min, margem, exclusividade, conjunto fixo de modelos, detecção de transbordo, DEC-15 |
| RS-09 | Ocupação de porta captura Bearer ou prompts | Baixa/alto | Identidade antes do segredo; contrato das pontes em F3 |
| RS-10 | Descritor adulterado redireciona prompts | Baixa/alto | `services.json` com ACL do usuário; hash aprovado; `[V-02]` |
| RS-11 | Sondas reativam pontes web, prolongam a exposição do CDP ou consomem cota diária | Média/médio | Só sondas passivas nas pontes; 19222 nunca conectada |
| RS-12 | Harness ignora o `exec` (imposição só cooperativa) | Alta/médio | Regra na instrução canônica + hook de aviso; medir antes de bloquear (DEC-11) |
| RS-13 | Contenção de escrita no banco da máquina por telemetria nova (DF-7) | Média/médio | Gravar só na mudança; anéis; sem daemon |
| RS-14 | Escalonador apoiado em fallback que aborta (R12) | Média/alto | `B3-02` publicado na `v0.6.1` (failover por `begin_worker_attempt`); F2, F3 e F5 exigem a correção presente na versão entregue; a cadeia nunca aborta; testes com subprocessos reais nos caminhos de falha |
| RS-15 | Qualidade insuficiente de modelo local pequeno | Alta/baixo | Só sombra; nada consumido; promoção só com evidência |
| RS-16 | Conta e ToS das pontes web (pré-aquecimento aumenta uso) | Média/médio | DEC-09; nenhum pré-aquecimento especulativo |
| RS-17 | Previsão de cota errada (R3) | Alta/médio | Contadores de serviço são limite inferior e nunca provam cota |
| RS-18 | `B3-01` (contenção de handles, R11): publicado na `v0.6.1` (tag `678e0f6`, 27/11/2026), mas o risco residual continua até a integração na versão entregue e a revisão final (4D.5.8) | Média/crítico | F3, F5 e F6 exigem a correção presente na versão entregue; F0–F4 não despacham workers novos |
| RS-19 | Agentes sob a mesma conta emitem os comandos "só do operador" (ampliar orçamento, limpar quarentena, aprovar descritor ou homologação, prioridade 0) | Alta/alto | Separação entre apertar e ampliar; ampliação só com principal humano verificado e recusada dentro de Job governado ou com lease (seção 7.1.8, DEC-27); `[V-22]`; A0.13 |
| RS-20 | Servidor de inferência de terceiros com acesso a arquivos do usuário e saída livre para a internet | Média/alto | Contenção obrigatória sem saída de rede e com arquivos restritos (S-02, `[V-20]`, A5.8), ou exceção formal a `B3-03`; revisão independente na entrada de F5 |

---

## 13. Decisões em aberto para o operador

Recomendação primeiro; alternativa depois.

1. **DEC-01 Clientes interativos, concorrência e CPU.** Recomendação: pool separado para `coordinator_client` (teto 3), fora do teto global de 4 e da divisão de CPU por todos os leases, e o mesmo para `terminal` (teto 4) e `service_host` (1 por dispositivo). Em troca, e como parte da mesma decisão:
   - **CPU:** a soma das taxas de todos os Jobs fica ≤ B (teto da faixa) sempre que 5% × n ≤ B; cada classe fora do teto recebe, junta, só uma fração do que sobra de B depois dos pisos (`coordinator_client` 0,5; `terminal` 0,25; `service_host` 0,25; soma limitada a 0,75), dividida entre os seus Jobs. Sem isso, 3 clientes mais um worker na faixa `critical` somariam 100% de CPU, contra 25% hoje.
   - **Faixa:** em `restricted` e `critical`, no máximo 1 `coordinator_client` ativo e nenhum `terminal` ou `service_host` novo; `emergency` nega todas as classes.

   Alternativa: continuar contados, como hoje; nesse caso, uma sessão de coordenador aberta pode bloquear todos os workers (lacuna 2), e nas faixas `restricted` e `critical` ocupa a única vaga.
2. **DEC-02 Orçamentos além do 64/16 já decidido.** Proposto: `dev_exec` 16; `service_host` 4; peso do worker `medium` por padrão, ajustável por categoria. **`terminal` com 64 é ampliação** além da decisão de 01/12 (que cobriu só clientes lançados e workers) e exige aprovação própria; sem ela, o `terminal` fica com 16. Intervalo de `max_subprocesses`: 1–256 (proposto aqui) ou 1–1024 (já implementado em `348e6ae` para `coordinator_max_subprocesses`); recomendação: 256, salvo evidência de uso maior.
3. **DEC-03 Teto pesado igual a 1 neste host**, com trabalho pesado em afinidade `0xC`, `BelowNormal` e ≤ 50% de CPU.
4. **DEC-04 Migração dos bancos compartilhados.** Só por comando explícito `governor migrate` (operação de ampliação, DEC-27), depois do inventário de escritores `[V-15]`, que cobre o banco do governor e cada `coordination.sqlite`; ativação de recurso só com todos os escritores na versão nova; worktrees de laboratório nunca migram implicitamente; ensaio só em banco de pytest; nenhuma coluna nova em `runs` pelo `ALTER` implícito do `Store`. Decidir também o `ALTER` implícito de `348e6ae` em `resource_governor_config.coordinator_max_subprocesses`: aceitar como exceção limitada a essa coluna (já aplicada em toda abertura) ou levá-la para trás do `governor migrate`.
5. **DEC-05 Onde ficam os descritores.** Recomendação: `CO\services.json` com ACL do usuário. Alternativa, depois de `B3-04`: no banco, com envelope de aprovação humana.
6. **DEC-06 Retenção.** Observações: 7 dias ou 200 por fonte; decisões: 30 dias ou 10.000 linhas; `rg_event`: 30 dias ou 20.000 linhas; amostras de dispositivo no banco da máquina: só agregados por minuto, anel de 1440 por dispositivo (as de 1 Hz ficam em memória).
7. **DEC-07 Sondas ativas.** Só passivas nas pontes web; ai-memory com sonda ativa só se um endpoint sem efeito colateral for confirmado `[V-17]`; `core_owned` com sonda ativa.
8. **DEC-08 Autoridade do Core para iniciar serviços externos.** Recomendação: nenhuma na 4D.5. Para o ai-memory, decidir entre só observar ou permitir um comando do operador que rode `schtasks /run ai-memory-local` (a Frente C é a dona).
9. **DEC-09 Pré-aquecimento do `chatgptweb`.** Recomendação: não antes dos dados de F2; depois, só para rota já selecionada de run aprovado. Ele alonga a janela de exposição da sessão Chrome e do CDP e aumenta a exposição de conta e ToS (`LEIA-ME.md:43`).
10. **DEC-10 Local das janelas exclusivas (proposta de emenda).** Recomendação: janelas de escopo do host no banco do governor; recursos de escopo de missão (`agent_slot`, `quota_budget`, `allowed_paths`) no `ResourceLedger`, referenciando id e token da concessão. Isso diverge de `phase4d5-0-architecture.md` §2.4 (`:156-161`) e de `B3-08` §5.2.6 (`phase4d5-0-impeditive-policies.md:116`), que põem `exclusive_window` no `ResourceLedger`. Uma decisão dentro desta especificação não emenda as normas: a emenda precisa de revisão e aprovação próprias. Até lá, a F3 não é candidata ao item 6 de `B3-08`.
11. **DEC-11 Imposição no harness.** Regra na instrução canônica e no `COORDINATOR.md` mais hook de aviso em F3; hook bloqueante só depois de medir falsos positivos.
12. **DEC-12 Pressão L2.** Mantê-la consultiva até haver evidência de correlação com os incidentes 1816. Isso inclui não usá-la para reordenar ou adiar a fila em F3: deixar L2 adiar trabalho é a forma vinculante e faz parte desta mesma decisão, com janela de observação e teste de aceite próprios.
13. **DEC-13 Admissão de GPU vinculante desde o início, só para leases de GPU** (VRAM, `gpu_band`, frescor), com L2 consultiva. Recomendação: sim.
14. **DEC-14 Linha de base de segurança da GPU.** Nenhum lease de GPU antes do release de segurança R580 mais recente disponível na entrada de F4 (o mais recente citado na seção 2.3 é o 582.78; conferir na data da entrada), reconferido a cada trimestre e na entrada de F5 e F6; qualquer 582.xx mais antigo fica `behind_security_baseline`. Não existe ramo mais novo que o R580 para Maxwell. A instalação exige administrador e é feita pelo operador; o Core nunca instala. DEC-14 só alcança uso declarado de GPU; uso não declarado por `exec` ou pelo harness não é impedido (seção 5.7).
15. **DEC-15 Sysmem fallback.** Definir "Prefer No Sysmem Fallback" para o executável fixado. Se isso exige administrador é desconhecido `[V-19]`.
16. **DEC-16 Adaptador do monitor.** Recomendação: manter o monitor na 750 Ti (folga de ~1,0 GiB). Alternativa: habilitar o HD 530 (driver em fim de vida, sem correções de segurança) e mover os monitores para ele (+~0,6 GiB e TDRs isolados da área de trabalho) `[V-12]`. Revisitar com dados de F4.
17. **DEC-17 Runtime.** Recomendação: `llama-server` do llama.cpp fixado por hash, com Vulkan e CUDA 12.4 testados e o primário escolhido pelos dados de F4; passo 0 com o benchmark OpenCL, só dentro de F4 e depois de DEC-14, como `benchmark_gpu` com `device_request`. Ollama excluído até o driver ≥ 570 e, mesmo então, com downloads desligados e versões fixadas.
18. **DEC-18 Modelos e armazenamento.** Proposto: bge-reranker-v2-m3 (Q4_K_M ou Q8_0), embeddinggemma ou all-minilm, qwen3 0.6B Q4_K_M (com KV q8_0 e contexto ~3k, seção 5.6); modelos e cache de JIT no C: `[V-14]`.
19. **DEC-19 Consumidores.** W1 em sombra em `triage`/`extract`; W2 depende de consumidor aprovado (4D.5.4 ou busca do ai-memory da Frente C, decisão entre projetos); W3 adiado.
20. **DEC-20 Limiares** (todos `[PROP]`): margem `S` = max(256 MiB, 15% de `U`); cobertura de `F_peak` (60 amostras ou 9 de 10 min) e margem extra de `F_worst` (128 MiB); violação = reservado + 64 MiB por 3 amostras; transbordo = +64 MiB de compartilhada; temperatura 80 °C (`restricted`) e 90 °C (`critical`); latência de lote < 500 ms; tempo por dispatch ≤ 50 ms; detecção de TDR a cada ≤ 2 s; limite de execução única em F4 (5 min); anti-starvation W = 15 min; ganho mínimo da GPU 1,5× no p50; regra de partida 0,25·T com `max_s`; entrada máxima do candidato local W1 (4.000 caracteres); frações de CPU das classes fora do teto (0,5 / 0,25 / 0,25; soma ≤ 0,75); limites por comando do `core_probe`; tolerância NVML × PDH ±32 MiB; janelas de frescor da seção 7.6; capacidade ponderada 2 × teto; orçamento de partida do ai-memory 30 min; reaproveitamento de identidade 5 s.
21. **DEC-21 `resources.status` no G0** só depois de `P9`. Recomendação: sim.
22. **DEC-22 `df47a50`** (fingerprints e tipos ATB): integrar ou reaplicar depois de revisão própria, antes de F2; ou rodar F2 sem fingerprints.
23. **DEC-23 Partida autônoma de pool host.** Em F6, o despachante pode iniciar um pool host `core_owned` sozinho? `idle_ttl` proposto do serviço de GPU: 10 min.
24. **DEC-24 Contrato das pontes em `CO\`** (fora do repositório): identidade antes do segredo, empréstimo com token opaco recebido do pai `run_worker` (a ponte nunca abre o banco do governor), falha rápida sem espera e registro dos resultados como observações. Exige aprovação própria antes de F3.
25. **DEC-25 Encerramento do inquilino de GPU na quarentena.** Recomendação: quando o dispositivo entra em quarentena (TDR, perda do dispositivo), o Job do inquilino criado pelo Core é fechado imediatamente, como contenção de falha. É uma exceção explícita à regra de não preempção da 4D.5 (`phase4d5-0-architecture.md:163`), limitada a inquilinos de GPU criados pelo Core. Alternativa: só negar leases novos, e então a garantia de "no máximo um TDR causado pelo Core" não vale.
26. **DEC-26 Fencing e reserva entre os dois bancos (proposta de emenda).** (a) A sequência de tokens fica no banco do governor, e não no `Store` / `ResourceLedger` da política 6.1 (`phase4d5-0-impeditive-policies.md:127`), com o protocolo de locks coordenação → governor da seção 7.1.4 para efeitos do lado da coordenação. (b) A reserva usa compensação provisório/confirmado (saga), e não a reserva atômica na mesma transação que `phase4d5-0-architecture.md:161` exige. Revisão e aprovação próprias; até lá, C0 não conta como evidência para 4D.5.3(a).
27. **DEC-27 Autoridade para ampliar antes de `B3-04`.** Recomendação: operações que só apertam ficam com o comando simples; operações que ampliam capacidade ou removem proteção (seção 7.1.8) exigem principal humano verificado por `human_workspace.verify_principal` e são recusadas para chamador dentro de Job governado ou com lease, inclusive o `governor config --coordinator-max-subprocesses` de `348e6ae`. Se `[V-22]` mostrar que a chave do supervisor é legível pelos agentes, essas operações ficam indisponíveis até `B3-04`. Alternativa: só a barreira mínima de ancestralidade, documentada como contornável.
28. **DEC-28 Limite de aquisições da máquina.** Recomendação: manter 12 aquisições por 60 s contando toda classe (Cascade Guard atual), com sublimites de classe que só apertam. Qualquer teto maior é decisão própria com teste de aceite.
29. **DEC-29 Dependências das sondas passivas.** Recomendação: ctypes como base (`GetExtendedTcpTable`, `QueryFullProcessImageNameW`); declarar o pywin32 (já presente no venv, não declarado) com versão fixada e revisão para o estado de tarefa por COM, ou deixar essa sonda desligada. O psutil não entra sem declaração e revisão.

---

## 14. Execução desta especificação e limitações

- **Sem implementação:** só este documento. Nenhum arquivo do repositório foi alterado e nenhum comando git que muda estado foi executado.
- **Leitura estática:** o código foi lido em `daa3b82`; de `348e6ae` (posterior) foram lidos só o diff e a mensagem do commit; a suíte de testes não foi executada para esta especificação.
- **Revisão:** esta versão incorpora a revisão de gates e de viabilidade de 01/12/2026; os achados aceitos estão refletidos no texto e nas DEC-25 a DEC-29.
- **Medições únicas:** os números do host são amostras somente leitura de 01/12/2026, não séries temporais. Uso de RAM, VRAM e GPU varia com o que está aberto.
- **Pesquisa datada:** suporte de driver, runtimes e builds muda a cada release. Os fatos da seção 2.3 precisam ser reconferidos na entrada de F4.
- **Nada foi executado na GPU:** vazão, JIT e compatibilidade real com CC 5.0 são hipóteses até F4.

---

## Apêndice A. Registro de verificações

| ID | Hipótese ou pergunta | Como verificar (somente leitura, salvo indicação) | Bloqueia |
|---|---|---|---|
| V-01 | NVML e PDH concordam em ±32 MiB (a mesma tolerância de A1.9) ao longo do tempo (uma amostra: 684,6 contra 679 MiB); a atribuição de LUID é confiável | Série temporal dos dois; DXGI `AdapterLuid` | F1 (atribuição), F4 |
| V-02 | Outras contas locais conseguem gravar em `C:\ProgramData\ai-coordinator\global_governor` | Leitura de ACL com `icacls` | F1 (S-08) |
| V-03 | Sem administrador, dá para ler PID dono, caminho do executável e usuário de listeners do mesmo usuário, pelo runtime do Core | `GetExtendedTcpTable` + `QueryFullProcessImageNameW` via ctypes, rodando no venv do Core (não no Python do sistema) | F1 |
| V-04 | O `/health` das pontes web não tem efeito colateral e não reinicia o relógio de ociosidade | Ler o código dos serviços | DEC-07 |
| V-05 | Como os workers de ponte em sandbox AppContainer alcançam loopback hoje (lacuna 12). Passa só se o caminho cumpre `B3-03` (negação por padrão; exceção documentada e aprovada); senão, os itens de ponte de F3 e a Opção B ficam bloqueados (seção 7.4) | Ler o código e um trace de laboratório | F3, F5 |
| V-06 | LUIDs do PDH valem por boot; `0x00010b41` é o adaptador básico | Enumeração DXGI | F1 (GPU) |
| V-07 | TDRs aparecem como evento 4101 do provedor `Display` (mensagem citando o `nvlddmkm`) num log System legível sem administrador | Leitura do log de eventos | F4 |
| V-08 | O limite de afinidade do Job funciona com os Jobs aninhados que os clientes usam | Teste nativo Windows | F3 |
| V-09 | O build CUDA 12.4 do llama.cpp traz só PTX compute_50 e compila por JIT na primeira partida, com 566.36 e com 582.xx | Tempo da primeira partida no laboratório | DEC-17, F4 |
| V-10 | Vulkan do llama.cpp funciona na 750 Ti | Execução de laboratório em F4 | DEC-17, F4 |
| V-11 | Vazão e qualidade reais das cargas locais (750 Ti e i5-6400); hoje só há estimativas | Benchmarks e sombra de F4–F5 | A4.6, A5.6 |
| V-12 | O HD 530 pode ser habilitado e acionar um monitor; qual adaptador aciona o segundo monitor hoje | Verificação do operador (Windows/BIOS) | DEC-16 |
| V-13 | Concorrência do ChatGPT-Web2API é 1; isolamento de requisições do GeminiWeb; porta de depuração do Chrome do Gemini | Ler o código dos serviços | F3 (reuso) |
| V-14 | O C: é SSD (custo de `synchronous=FULL`; local dos modelos) | `Get-PhysicalDisk` | C6, DEC-18 |
| V-15 | Todo binário instalado que abre o banco do governor e cada `coordination.sqlite` afetado (inclusive os que já rodam o `ALTER` implícito de `348e6ae`) | Inventário de instalações e worktrees | F0 (DEC-04) |
| V-16 | NVML legível pela conta que rodará o pool host; carregar `nvml.dll` dentro do processo é estável | Teste de leitura no laboratório | F1 (GPU), F4 |
| V-17 | O ai-memory tem endpoint de saúde sem efeito colateral | Documentação e código da Frente C | DEC-07 |
| V-18 | O `llama-server` fixado aceita chave por arquivo ou variável, modos de embedding e rerank, seleção de dispositivo e `/health` | Documentação do build fixado e teste de laboratório | F5 |
| V-19 | A política de sysmem fallback exige administrador | Verificação do operador | DEC-15 |
| V-20 | O `llama-server` roda em AppContainer sem capabilities de rede (ou em integridade baixa) servindo loopback ao transporte do Core, com saída de rede e arquivos fora do permitido negados | Teste de laboratório, inclusive conexão de saída que precisa falhar (A5.8) | **Obrigatória para F5**; se falhar, só exceção formal a `B3-03` |
| V-21 | O contador PDH `GPU Process Memory` por PID funciona por processo neste host (hoje só foi listado, não amostrado por processo) | `Get-Counter` por instância de PID | F1 (conformidade), F4 |
| V-22 | A chave do supervisor de `human_workspace` não é legível pelos processos de agente que rodam sob a mesma conta, e `verify_principal` pode ser chamado pelos comandos de operador da CLI | Leitura de onde a chave fica e de sua ACL; teste com um processo dentro de Job `coordinator_client` | F0 (DEC-27) |
| V-23 | Como medir, sem administrador e sem instalar ferramentas, o tempo de um único dispatch na GPU e a latência de quadro da área de trabalho | Opções do runtime fixado (perfilador, tempo por ubatch), contadores PDH de motor por processo, estatísticas de quadro do DWM | F4 (A4.6, A4.7) |
| V-24 | `SetIoRateControlInformationJobObject` funciona sem administrador neste host e limita I/O no `D:` | Teste nativo com Job de teste e leitura sequencial no `D:` | Opcional (seção 5.10) |

---

## Apêndice B. Rastreabilidade (lacuna → seção → fase)

| Lacuna ou defeito | Seção | Fase |
|---|---|---|
| 1 (64/16 não implementado) | 7.1.1 | F0 |
| 2 (leases sem classe), DF-5 | 7.1.1; 7.1.6 C5 | F0 |
| 3 (peso não é capacidade) | 7.1.2 | F0 |
| 4 (sem FIFO nem prioridade) | 6.2 | F2 sombra, F3 imposição |
| 5 (sem janelas nem fencing) | 7.1.4; 6.3 | F0, F3 |
| 6 (`request_cancel`), DF-2 | 7.1.6 C1 | F0 |
| 7 (caminho do worker), DF-3, DF-4, DF-8 | 7.1.6 C2–C4 | F0 |
| 8 (processos não governados) | 4.8; 6.4 E1–E5 | F1, F3 |
| 9 (GPU fora do governor) | 5.2–5.6 | F1 observar, F4 admitir |
| 10 (sem registro de serviços) | 4 | F1–F3 |
| 11 (saúde só por falha) | 4.7; 7.4 | F1–F3 |
| 12 (tensão com `B3-03`) | 8.1 S-02; 7.4; `[V-05]` | antes de F3 |
| 13 (custo de partida não modelado) | 4.11; 5.7 (JIT) | F2–F3 |
| 14 (liberação ociosa) | 4.11 | F3, F5 |
| 15 (estado compartilhado) | 7.5; DEC-04 | F0 |
| 16 (pressão L2) | 7.2; DEC-12 | — |
| 17 (sem testes nem critérios) | 10; 11 | todas |
| 18 (G0 e `B3-07`) | A1.12; `B3-07` fora de escopo | F1 |
| DF-1 (reserva entre bancos) | 7.1.5 | F0 |
| DF-6 (`synchronous`) | 7.1.6 C6 | F0 |
| DF-7 (escritas do rebalanceamento) | 7.1.6 C5; 4.6; 5.2 (amostras em memória) | F0 |
| Ampliação sem prova humana (comandos "só do operador") | 7.1.8; S-07; DEC-27 | F0 |
| CPU agregada das classes fora do teto global | 7.1.1; DEC-01 | F0 |
| Contenção de rede do servidor de inferência | 4.12; S-02; `[V-20]` | F5 |
| Encerramento do inquilino de GPU na quarentena | 5.3; DEC-25 | F4 |

