# Fase 4D.5.3: telemetria integrada L1–L5 (desenho para aprovação)

> [!NOTE]
> **Status:** desenho para aprovação do operador. É um documento puramente documental: não implementa nada e não altera código, esquema, configuração nem o host. Tudo o que aparece como "proposto", "a construir" ou fase T0–T7 ainda não existe.
> **Autorização:** aprovar este desenho **não** autoriza implementar. Cada fase da seção 12 exige registro de aprovação próprio, e nenhuma fase se promove sozinha (`phase4d5-0-impeditive-policies.md:23`).
> **Referência de código:** branch `lab/4d53-overnight` em `e547a95` (worktree limpo), que contém `lab/4d53-telemetry` (`28a5a28`), `lab/4d53-quota` (`cc9950d`) e `lab/4d53-fingerprint-estimate` (`ecb08f0`: `fingerprint_estimate.py` e `scripts/fingerprint_sample.py`, integrado por fast-forward às 03:44 de 02/12). A primeira leitura foi feita em `cc9950d`; o diff `cc9950d..e547a95` só acrescenta os dois arquivos do fingerprint e mexe em quatro arquivos de teste que este documento não cita, e os dois arquivos do fingerprint são idênticos em `ecb08f0` e `e547a95`. Por isso, todas as citações valem para `e547a95`.
> **Medições do host:** sondas somente leitura por `Get-Counter` e CIM, sem administrador, em 02/12/2026 por volta das 03:08 (hora local). Nenhum código do Core foi executado para este documento.
> **Normas que prevalecem:** invariantes I1–I12 de [`phase4d5-0-architecture.md`](phase4d5-0-architecture.md); políticas `B3-08` e 6.1–6.4 de [`phase4d5-0-impeditive-policies.md`](phase4d5-0-impeditive-policies.md); DEC-04, DEC-06 e DEC-12 de [`phase4d5-3-service-registry-hardware-scheduler.md`](phase4d5-3-service-registry-hardware-scheduler.md) (daqui em diante, "doc do HAS"). Em caso de conflito, prevalecem essas normas e as decisões do operador.
> **Data:** 02/12/2026.

## 0. Escopo, método e convenções

### 0.1 O que este desenho cobre

- Os cinco níveis lógicos de observabilidade pedidos pelo operador: **L1 hardware**, **L2 sistema operacional**, **L3 agentes**, **L4 missões** e **L5 coordenador**.
- Para cada família de métrica: o que já existe no código (`arquivo:linha`), a lacuna e o menor incremento seguinte.
- O contrato de qualidade de métrica, a autotelemetria dos coletores com orçamento de sobrecarga, a persistência e a retenção, a apresentação no Desktop, o plano faseado com critérios de aceite reproduzíveis, os riscos e as decisões em aberto.

### 0.2 Fora de escopo

- Admissão, escalonamento, SR&P e HAS: estão no doc do HAS. Este desenho só fornece sinais a eles e não muda nenhuma regra de admissão.
- Tornar L2 vinculante (DEC-12) e a admissão de GPU (DEC-13).
- Aprendizado automático de política (4E, I12): L5 **mede**, não ajusta.
- Serviço, daemon ou processo novo de telemetria; dependências novas (psutil, pywin32 declarado, NVML por binding de terceiros).
- Qualquer escrita nova no banco do governor da máquina antes das decisões do operador (seção 10).

### 0.3 Método

- Leitura estática de `cc9950d` e de `ecb08f0` (por `git show`), revalidada em `e547a95`, sem alterar arquivos nem executar comandos git que mudam estado.
- Sondas de host somente leitura (seção 2.2 do doc do HAS para GPU; as novas estão marcadas `[MED]` com a data de hoje).
- Nenhum teste foi executado para este documento.

### 0.4 Convenções de evidência

| Marca | Significado |
|---|---|
| `[COD arquivo:linha]` | Verificado no código em `e547a95` |
| `[MED]` | Medido neste host, somente leitura. Linha de base documental, nunca evidência de admissão |
| `[PROP]` | Proposta, limiar ou padrão ajustável; só vale depois de aprovado |
| `[HIP]` | Hipótese ou inferência ainda não medida |
| `[DT-nn]` | Decisão em aberto deste desenho (seção 14). `DEC-nn` continua sendo a numeração do doc do HAS |

Caminhos sem prefixo são relativos a `src/ai_coordinator/`. `desktop/...`, `docs/...`, `tests/...` e `scripts/...` são relativos à raiz do repositório. Única exceção: `collector.py` sem prefixo é `desktop/ipc/collector.py` (o Core não tem `collector.py`).

### 0.5 Nome dos níveis

Os níveis L1–L5 deste desenho são **de observabilidade**. Eles não são a hierarquia de memória L0–L4 da seção 2.6 de `phase4d5-0-architecture.md:172-197`. O módulo `os_pressure.py:1` já usa "observability level L2" no mesmo sentido deste documento. Para evitar a colisão em dados, o envelope usa `obs_level` com valores textuais (`hardware`, `os`, `agent`, `mission`, `coordinator`) `[PROP]` (DT-11).

---

## 1. Resumo executivo

1. **Níveis lógicos, não serviços.** Os cinco níveis são catálogos de famílias de métrica com adaptadores puros sobre sondas que já existem. Nenhum daemon novo; a coleta acontece onde a decisão ou a supervisão já roda (admissão, laço de 1 s do supervisor, CLI sob demanda).
2. **O Core é a fonte operacional; o Desktop apresenta.** O Desktop não calcula faixa, vaga nem "admitindo"; mostra o que o Core devolve, com rótulo de autoridade e de origem (I2).
3. **Base existente é boa em L1/L2 do host e fraca de L3 a L5.** CPU, RAM e disco com fonte rotulada e proveniência derivada `[COD governor.py:112-133, :197-218]`, pressão L2 consultiva `[COD os_pressure.py:215-280]`, contabilidade de Job `[COD process.py:815-952]` e cotas normalizadas `[COD quota_normalize.py:466-481]` já existem. Tempo produtivo × espera, custo por missão, erro de estimativa e custo da coordenação não são medidos em nenhum caminho real.
4. **Contrato de qualidade único** (`MetricSample`): unidade, fonte, método, proveniência (`measured`/`estimated`/`unknown`, `telemetry.py:31-43`), instante, validade, escopo e cobertura. Desconhecido é `None`, nunca 0. `loadavg` é estimativa. Handles do Windows, descrições de arquivo abertas do Linux (sistema inteiro) e descritores POSIX por processo são três famílias diferentes.
5. **Cinco contradições no código** violam esse contrato hoje (seção 3.3), entre elas `LatencyMetrics` padrão "0 ms medido", `ResourceGovernor.status()`, que se diz não mutável mas grava no banco da máquina, e a mais grave: uma sonda de CPU ou RAM que falha devolve 0, e a faixa trata esse 0 como "0% usado" e **concede** lease (fora do escopo, porque muda a admissão; vai para o doc do HAS).
6. **Custo de observar:** já existe meta só para o Desktop (< 1% de CPU em repouso, `phase4d-roadmap.md:274`). Este desenho propõe um orçamento para os coletores do Core (seção 9.3) e aponta um custo estrutural: a sonda de CPU dorme 120 ms **dentro** do `BEGIN IMMEDIATE` global da admissão `[COD governor.py:996, :1089, :514, :271]`.
7. **Persistência sem tocar no banco da máquina:** até DEC-04 e DEC-06, a telemetria nova vai para arquivos JSONL locais do usuário, com rotação e retenção, e o banco do governor só recebe o que já recebe hoje.
8. **Plano em oito fases (T0–T7),** todas consultivas e somente leitura sobre os bancos até T6; T7 (persistência no banco do governor) depende de DEC-04/DEC-06.
9. **Quatorze decisões em aberto** (seção 14), das quais as mais urgentes são o orçamento de sobrecarga (DT-02), o local da persistência (DT-04) e a sonda fora do lock (DT-06).

---

## 2. Princípios e arquitetura lógica

### 2.1 Princípios

| ID | Princípio | Ancoragem |
|---|---|---|
| P1 | Níveis são lógicos. Uma família pertence a um nível, mas a coleta reaproveita a sonda existente onde ela já roda | Achado transversal 1 da arquitetura (`phase4d5-0-architecture.md:60`) |
| P2 | O Core é a fonte operacional; Desktop, CLI e Gateway são fachadas | I2 (`phase4d5-0-architecture.md:77`) |
| P3 | Consultivo por padrão: nada aqui concede ou nega lease. O que já é vinculante (faixas por CPU/RAM) não muda | `os_pressure.py:11-12`; `governor.py:670-675` |
| P4 | Confiança assimétrica: dado estimado, desconhecido ou velho só pode negar ou adiar, nunca conceder | Doc do HAS, resumo item 8; I7 |
| P5 | Desconhecido é `None` com proveniência `unknown`, nunca 0 | `governor.py:177-185`; `os_pressure.py:9-10` |
| P6 | O custo de observar é medido e tem orçamento | Seção 9 |
| P7 | Nenhuma escrita nova no banco da máquina antes de DEC-04/DEC-06 | Doc do HAS §7.5 e DEC-04/DEC-06 |
| P8 | Privacidade: nenhuma linha de comando, argumento, caminho de trabalho, texto de conversa ou segredo é persistido; texto livre passa por `scrub_sensitive_text` | `telemetry.py:63-75`; `scripts/fingerprint_sample.py:27-29` |

### 2.2 Fluxo lógico

```mermaid
flowchart LR
    subgraph F["Sondas existentes (Core)"]
      S1["probe_system_snapshot\n(L1 CPU/RAM/disco)"]
      S2["probe_os_pressure\n(L2)"]
      S3["query_job_*\nJobProcessLimitMonitor"]
      S4["runs, run_events,\nroute_health (mode=ro)"]
      S5["quota_normalize"]
      S6["resource_fingerprint\nInterval / ActivityState"]
      S7["autotempo da admissão"]
    end
    F --> A["Adaptadores puros\n→ MetricSample (T0)"]
    A --> C1["Admissão: só o que\njá é vinculante"]
    A --> C2["Supervisor: linha\n'finished' enriquecida"]
    A --> C3["CLI 'observe --json'\nsomente leitura"]
    A --> C4["IPC telemetry.core_snapshot\n→ Desktop apresenta"]
    A --> P["JSONL local do usuário\n(T4, DT-04)"]
    P -.->|"só após DEC-04/DEC-06 (T7)"| G[("banco do governor")]
```

Os adaptadores são funções puras sem I/O próprio: recebem a saída de uma sonda existente e devolvem `MetricSample`. Assim, a mesma sonda serve à admissão (que continua lendo seus campos atuais) e à telemetria, sem segunda medição `[PROP]`.

---

## 3. Contrato de qualidade de métrica

### 3.1 Envelope `MetricSample` `[PROP]`

```text
MetricSample {
  family:        "l1.cpu.global" | "l2.commit.used" | ...   # lista fixa do Apêndice A
  obs_level:     hardware | os | agent | mission | coordinator
  value:         number | string | null                     # null = desconhecido, nunca 0; string só com unit=state
  unit:          pct_host | pct_core | pct | bytes | bytes_per_s | count | s | ms | celsius | usd | pct_window | state   # pct = % do próprio escopo
  source:        rótulo da API ("GetSystemTimes", "GetPerformanceInfo", "PDH:\Processor(*)\% Processor Time")
  method:        instant_delta | cumulative_total | snapshot | counter_rate | derived | reported | declared
  provenance:    measured | estimated | unknown              # MetricProvenance, telemetry.py:31-43
  observed_at_ms: int (time.time, UTC)     window_ms: int | null     probe_ms: float | null
  valid_for_ms:  int                       # validade para exibição; "stale" é derivado na leitura
  scope:         {kind: host|core|device|volume|interface|thermal_zone|process|tree|job|lease|run|task|mission|provider|coordinator, id}
  coverage:      {measured: int, expected: int} | null
  flags:         [first_sample, sub_tick, non_additive, clamped, platform_specific, biased_high]
  origin:        core | desktop_collector | external_reading | test_fixture   # quem produziu a amostra
  data_origin:   live_os | live_network | offline_cache | test_fixture | null  # DataOrigin original do Desktop
}
```

- **Proveniência fica com três valores.** Frescor (`stale`), origem e método são eixos separados, em vez de um enum de sete valores. O doc do HAS criou `SignalProvenance` com sete valores para HAS/SR&P (doc do HAS §7.6). Quando um sinal do HAS ou do SR&P entra num `MetricSample`, a conversão segue a regra conservadora daquele doc: `measured` → `measured`, `estimated` → `estimated`, qualquer outro (`derived`, `reported`, `declared`, `stale`, `unknown`) → `unknown`. O valor original não se perde: `derived`, `reported` e `declared` vão para `method`, e `stale` é recalculado de `valid_for_ms` (DT-01).
- **Famílias deste desenho:** `method=derived` tem proveniência `unknown`, salvo regra própria da família no Apêndice A. A regra só pode dar `measured` a uma aritmética exata sobre insumos `measured` (diferença só entre valores da mesma leitura, como `l2.commit.headroom_bytes` = limite − uso do mesmo `GetPerformanceInfo`) ou a uma contagem exata de registros (como o número de linhas `denied`). CPU por `loadavg` é sempre `estimated` (R2), embora `os.getloadavg()` seja uma leitura do kernel: o insumo é medido, a CPU instantânea não. `declared` (configuração, reserva pedida) e `reported` (leituras de cota, saúde de serviço) ficam `unknown` e, como no doc do HAS, só podem negar.
- **Única divergência do doc do HAS:** tokens e custo que o provedor informa na saída da própria tentativa são `measured` com `method=reported` (como já faz `normalize_provider_tokens`, cujo padrão é `MEASURED` `[COD telemetry.py:192-199]`, e como diz a regra da seção 6), porque são a contabilidade daquela tentativa e não existe medida melhor. Esses valores só alimentam relatórios, nunca admissão (DT-01).
- **`origin` e `data_origin` são eixos separados.** `origin` diz quem produziu a amostra. `data_origin` guarda o `DataOrigin` do Desktop (`desktop/ipc/protocol.py:41-45`), que diz como o dado foi obtido. Mapeamento explícito de um payload do Desktop: `live_os` e `live_network` → `origin=desktop_collector`; `offline_cache` → `origin=desktop_collector`, com `stale` derivado; `test_fixture` → `origin=test_fixture`. O valor original vai sempre em `data_origin`, porque há consumidores que exigem `data_origin == "live_os"`, como `Usage.from_tree_snapshot` `[COD resource_fingerprint.py:59]`. Amostras produzidas pelo Core têm `data_origin=null`.

### 3.2 Regras

| ID | Regra | Onde já vale | Onde falta |
|---|---|---|---|
| R1 | Desconhecido nunca é 0. Coluna legada `NOT NULL` usa sentinela declarada e o JSON leva `null` com o motivo | `UNKNOWN_SAMPLE_PCT = -1.0` e `probe_error` `[COD governor.py:177-185, :1258-1264]`; `os_pressure.py:231-232` | Seção 3.3 |
| R2 | `loadavg` não é CPU instantânea: é `estimated`, `method=derived` | `loadavg_estimate` `[COD governor.py:405-408]`, mapeado por `provenance_of` `[COD governor.py:197-218]` | A faixa ainda é calculada com o valor estimado quando não há fonte nativa (`governor.py:1092`); ver RT-05 |
| R3 | Três famílias distintas, nunca comparáveis entre si: `l2.handles.windows` (objetos de kernel, sistema inteiro; por processo, `l2.handles.windows.process`), `l2.file_descriptions.linux` (descrições de arquivo abertas, sistema inteiro, de `/proc/sys/fs/file-nr`; **não** são descritores) e `l2.fd.posix.process` (descritores por processo, `/proc/<pid>/fd`). Comparar quaisquer duas é erro de tipo | `handles_kind` e docstring, que proíbe comparar a contagem do Linux com fds por processo `[COD os_pressure.py:14-26, :58-60]`; limiar por plataforma `[COD os_pressure.py:83-86]` | Por processo: nada |
| R4 | Taxa exige dois pontos; a primeira leitura é `unknown` com `first_sample` | Contadores de taxa do PDH `[COD desktop/ipc/collector.py:769-772]`; CPU do Desktop `[COD collector.py:1035-1043]` | — |
| R5 | Total acumulado não é valor instantâneo: `method=cumulative_total` com o escopo da vida do Job | `scope="job_lifetime_totals"` `[COD process.py:850-866, :904]` | — |
| R6 | Intervalo menor que o tick do relógio é mantido com confiança `low`, nunca descartado | `[COD resource_fingerprint.py:117-127, :207-212]` | — |
| R7 | Soma de working sets não é memória exclusiva (`non_additive`) | `[COD collector.py:38-41]`; `[COD resource_fingerprint.py:55-57]` | — |
| R8 | Agregado entre dispositivos tem escopo `host`, nunca `device` | — | GPU% do Desktop é o máximo entre todos os adaptadores `[COD collector.py:498-512]` |
| R9 | Duração usa relógio monotônico dentro do processo; comparação entre processos usa `time.time()`. Viés conhecido vai em `flags` | Viés da linha `finished` documentado `[COD cli.py:891-897]` | — |
| R10 | Valor inválido (negativo, NaN, infinito) é contado e descartado, nunca vira 0 | `n_invalid` `[COD fingerprint_estimate.py:45-46]` | `TokenMetrics` e `CostMetrics` (seção 3.3) |
| R11 | Escopo de autoridade explícito: medir a máquina toda não dá autoridade sobre processos alheios | `authority_scope="governed_processes_only"` `[COD governor.py:126]` | — |

### 3.3 Contradições encontradas no código atual

1. `LatencyMetrics` nasce com `total_duration_ms=0.0` e `latency_provenance=MEASURED` `[COD telemetry.py:246, :251]`. Um registro construído sem medição afirma "0 ms medido".
2. `TokenMetrics` e `CostMetrics` convertem negativos em 0 por `max(0, ...)` `[COD telemetry.py:156-159, :308-310]`. Um valor inválido vira um zero com a proveniência declarada.
3. `SystemResourcesMetrics` do Desktop usa 0 como padrão de RAM e armazenamento, com proveniência `unknown` `[COD collector.py:307-309, :312-314]`. O rótulo está certo, mas o número exibível é 0. O adaptador converte para `None`.
4. `ResourceGovernor.status()` se descreve como "non-mutating", mas recupera leases abandonados e faz commit `[COD governor.py:919-925, :886-917]`. Além disso, abrir `ResourceGovernor` cria esquema e aplica `ALTER` aditivo `[COD governor.py:702-765, :767]`. Logo, nenhuma tela de telemetria pode usar o construtor nem `status()` no banco da máquina sem gravar nele (seção 11).
5. **Leitura desconhecida vira "0% usado" no caminho vinculante.** Uma sonda que falha devolve zeros rotulados: CPU `0.0` com `unavailable;...` `[COD governor.py:270, :274, :280]`, RAM `(0, 0, 0.0)` `[COD governor.py:504]` e disco `0.0` `[COD governor.py:531-532]`, como diz a docstring de `SystemSnapshot` `[COD governor.py:128-131]`. `classify_saturation_band` lê `cpu_used_pct` e `ram_used_pct` crus `[COD governor.py:558-579]`. Assim, desconhecido conta como 0% usado, a faixa sai `normal` e `acquire_lease` concede com o teto cheio `[COD governor.py:1092, :1150-1166]`; `status()` também diz `admitting=True` `[COD governor.py:939]`. Com RAM desconhecida, `ram_avail_mb=0` zera a folga e ainda nega pedidos com reserva de RAM (e qualquer pedido quando outro lease já tem reserva) `[COD governor.py:961-964, :1172-1174]`, mas lease sem reserva passa. A sentinela de `governor.py:177-185`, em que P5 e R1 se apoiam, cobre só as colunas de evento gravadas, e o próprio comentário diz que a admissão não as lê. É o caso vinculante de "desconhecido vira 0" e viola P4, porque desconhecido concede. Os zeros do Core são o mesmo defeito da contradição 3, só que no caminho que decide.

Corrigir 1 e 2 muda classes já consumidas por `baseline_runner.py` (`:27`) e é decisão própria (DT-08). Os itens 3 e 4 se resolvem no adaptador e numa visão somente leitura, sem mudar o comportamento atual. O item 5 muda a admissão: fica fora do escopo deste desenho e vai para o doc do HAS sob P4, junto com RT-05. Até lá, os adaptadores de T0 já devolvem `None`/`unknown` para esses zeros (A0.1), mas só na telemetria.

Há também uma meta duplicada para o coletor do Desktop e duas grandezas diferentes de telemetria cognitiva tratadas como uma só nos testes (seção 9.1), assunto de DT-03.

---

## 4. L1: hardware

| Família | O que existe | Lacuna | Menor incremento |
|---|---|---|---|
| CPU global | `GetSystemTimes`/`proc_stat`/`host_processor_info` em janela de 120 ms, com `cpu_source` `[COD governor.py:267-282, :383-410, :511-549]`; Desktop mede por delta entre chamadas IPC `[COD collector.py:1030-1046]` | Duas medições independentes com janelas diferentes; nenhuma registra `window_ms` | Adaptador T0 com `window_ms` real e `method=instant_delta`; Desktop rotulado `origin=desktop_collector` |
| CPU por núcleo | Inexistente no Core e no Desktop. `[MED]` `\Processador(*)\% tempo de processador` responde sem administrador com 4 instâncias mais `_total` | A afinidade `0xC` e o teto pesado (DEC-03 do doc do HAS) não têm sinal por núcleo | PDH com `PdhAddEnglishCounterW` (padrão de `collector.py:688`) em `\Processor(*)\% Processor Time`, sob demanda; nunca pelo nome localizado (seção 13, RT-07) |
| RAM física | `GlobalMemoryStatusEx`, `/proc/meminfo` ou `vm_stat` com `ram_source` `[COD governor.py:420-504]`; Desktop igual `[COD collector.py:1048-1055]` | RAM reservada por leases (`governor.py:961-964`) não aparece como métrica | Famílias `l1.ram.available` e `l1.ram.reserved_by_leases`, esta pela visão somente leitura da seção 11 |
| GPU por dispositivo (inventário) | `probe_local_hardware` lê só `memory.total` por nvidia-smi e nenhum módulo do Core o importa `[COD heterogeneous.py:378-394]` | Sem inventário, LUID, driver nem estado | Inventário e fingerprint de dispositivo do HAS (doc do HAS §5.2); aqui só a família `l1.gpu.device` que o consome |
| Utilização de GPU | Desktop: máximo de `\GPU Engine(*)\Utilization Percentage` entre todos os adaptadores `[COD collector.py:498-512, :701]`; Linux: máximo de `gpu_busy_percent` entre placas `[COD collector.py:1531-1536]`; Core: nada | Sem separação por dispositivo, embora a regex já extraia o LUID `[COD collector.py:495]` | `aggregate_gpu_engine_values` devolve mapa LUID→pico de motor; a atribuição LUID→dispositivo segue `[V-01]` do doc do HAS |
| VRAM dedicada e compartilhada | Inexistente em código. `[MED 01/12, doc do HAS §2.2]` `GPU Adapter Memory` legível sem administrador | — | `\GPU Adapter Memory(*)\Dedicated Usage` e `Shared Usage` por LUID, somente leitura; admissão de VRAM fica no HAS (DEC-13) |
| Disco: capacidade | `shutil.disk_usage` só no volume do `root` `[COD governor.py:523-533]`; Desktop lista volumes com cache de 10 s `[COD collector.py:992, :1058-1061]` | O Core não vê o volume do trabalho pesado (D:) | Família por volume (`scope.kind=volume`), com o volume alvo vindo do `exec --project` |
| Disco: E/S e latência | Desktop: `PhysicalDisk(_Total)` com `% Disk Time` e bytes/s `[COD collector.py:697-700]`, `% Disk Time` grampeado em 100 `[COD collector.py:781]`; por Job: bytes e operações de leitura/escrita na vida do Job `[COD process.py:888-891]` | `% Disk Time` não é utilização nem latência. `B3-08` pede "fila/latência de disco no volume alvo" `[COD docs/desktop/phase4d5-0-impeditive-policies.md:113]` e nada mede | `\LogicalDisk(<vol>)\Avg. Disk sec/Transfer` e `Current Disk Queue Length` no volume alvo; `% Disk Time` recebe `clamped` |
| Rede | Desktop Linux por `/proc/net/dev` `[COD collector.py:1503-1526]`; Windows devolve `None` `[COD collector.py:1096-1099]`; Core: nada. `[MED]` `\Interface de rede(*)\Total de bytes/s` responde (2 instâncias, uma é loopback) | Windows sem rede | `\Network Interface(*)\Bytes Received/sec` e `Bytes Sent/sec` sem loopback. Rede baixa nunca prova espera de provedor (seção 6) |
| Disponibilidade de dispositivo | Nada em código. `[MED 01/12, doc do HAS §2.2]` HD 530 desabilitado (código 22), 750 Ti ativa | — | Família `l1.device.state` (`ok`/`disabled`/`error`/`unknown`) alimentada pelo inventário PnP do HAS |
| Temperatura | Nada em código. `[MED]` As zonas ACPI pelo PDH (`Informações de Zona Termal`) respondem 301 e 303 K (cerca de 28–30 °C), com `Motivos da Limitação` = 0; `MSAcpi_ThermalZoneTemperature` é negado sem administrador; GPU a 35 °C por nvidia-smi `[MED 01/12, doc do HAS §2.2]` | Zona ACPI não é temperatura de núcleo nem de pacote | `l1.thermal.acpi_zone` (K→°C, `scope.kind=thermal_zone`) e `l1.thermal.throttle_reasons`; temperatura de CPU fica `unknown` (DT-12); GPU só via NVML pelo HAS |

---

## 5. L2: sistema operacional

| Família | O que existe | Lacuna | Menor incremento |
|---|---|---|---|
| Processos (contagem) | `GetPerformanceInfo.ProcessCount` ou `scandir /proc` `[COD os_pressure.py:122-133, :200-204]` | Sem limite publicado; só observação `[COD os_pressure.py:11-12]` | Envelope com `method=snapshot`, escopo `host` |
| Árvores de processos | Desktop: árvore por `(pid, create_time_ns)` com papéis `host/core/webview/terminal/agent/child` `[COD collector.py:36, :1683, :1743]`; `Usage.from_tree_snapshot` exige árvore fresca e identificada `[COD resource_fingerprint.py:52-80]` | O Core não enumera os membros de um Job que ele criou | `JobObjectBasicProcessIdList` sob demanda (linha `finished` e visão somente leitura), sem amostragem contínua |
| Threads | Sistema: `ThreadCount` ou `/proc/loadavg` `[COD os_pressure.py:129, :194-199]` | Por processo: inexistente, embora o laço Toolhelp já leia `cntThreads` e `th32ParentProcessID` e os descarte `[COD os_pressure.py:141, :163-167]` | Guardar `cntThreads` e PPID por PID no mesmo laço (nenhuma chamada nova) e expor os N maiores por escopo |
| Handles × descrições × fds | `handles` com `handles_kind` distinto por plataforma `[COD os_pressure.py:127-128, :205-212]`: handles do Windows ou descrições de arquivo abertas do Linux, ambos do sistema inteiro | Por processo: nada | Windows: `GetProcessHandleCount` (`l2.handles.windows.process`) só para membros de Job governado. POSIX não tem Job (a contenção é `lease_only` `[COD cli.py:1105]`): `/proc/<pid>/fd` (`l2.fd.posix.process`) só para a árvore de processos do lease (a raiz do `exec` e seus descendentes). Três famílias separadas (R3) |
| Memória comprometida e limite | Uso e limite de commit, com `commit_limit_enforced` (Windows sempre; Linux só com `overcommit_memory=2`) `[COD os_pressure.py:124-126, :182-191]`; avaliação consultiva 85/95% `[COD os_pressure.py:88-89, :246-256]`; pico comprometido do Job `[COD process.py:894-900]` | Pico do Job só no fim; sem folga derivada | `l2.commit.headroom_bytes` derivado; nada vinculante (DEC-12) |
| Consoles | `console_hosts` = `conhost.exe` + `OpenConsole.exe` via Toolhelp `[COD os_pressure.py:37-38, :159-169]` | Sem atribuição ao dono do console | Contagem por Job a partir da lista de PIDs do Job |
| Serviços | Nada no Core. O SR&P propõe descritor, instância e estado (doc do HAS §4) | — | Nenhum aqui: L2 consome os estados do SR&P quando a F1 daquele doc existir |
| Jobs e limites efetivos | `query_job_process_info` (limite de processos, flags, ativos; Job próprio com handle NULL) `[COD process.py:815-847]`; `query_job_accounting` `[COD process.py:850-910]`; `set_job_cpu_rate` devolve só `bool` `[COD process.py:586-600]`; `rebalance_active_job` devolve `applied_cpu_cap_pct` e `job_updated` sem persistir `[COD governor.py:1355-1362]` | Taxa de CPU e limite de memória efetivos não são relidos; Job externo aninhado não é consultável `[COD cli.py:818-822]` | Reler `JobObjectCpuRateControlInformation` e o limite estendido depois de aplicar; emitir `effective_limits` na linha `finished` |
| Vagas livres por mecanismo | Governor: teto efetivo − ativos e `uncommitted_ram_mib` no status `[COD governor.py:937-952]`; Job: limite − ativos `[COD process.py:815-847]`; janela de aquisições só aparece na negação `[COD governor.py:1138-1148]` | A janela de 12/60 s restante não é exposta; o status grava (seção 3.3) | Visão somente leitura com `slots = {governor_concurrency, ram_reservation_mib, acquisition_rate_window, job_active_processes, commit_bytes}`, cada um com proveniência; as vagas do governor descontam os leases recuperáveis, como a admissão faria depois do reclaim (seção 11). AppContainer não tem vaga (não se aplica) |
| Falhas de criação de processo | 1816 no `Popen` vira `JobProcessLimitError` com diagnóstico de Job imediato ou aninhado `[COD cli.py:797-828, :958-973]`; `JobProcessLimitMonitor` lê `JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT` por porta de conclusão, em melhor esforço `[COD process.py:955-1020]`; eventos `job_process_limit` e `_degraded` `[COD governor.py:175, :1242-1285; cli.py:912-929, :947-954]` | Só em `exec` e `launch`: o Job do `run_worker` (`ProcessSupervisor.spawn`) não tem monitor; 1816 fora de Job não é contado | Monitor também no Job do worker (só observação), com contador por escopo na saída e nenhuma escrita nova no banco |
| Órfãos | Leases: `reclaim_abandoned_leases` só libera com dono e worker mortos `[COD governor.py:886-917]`; runs: `Store.reconcile` `[COD storage.py:1708]`; processos que sobrevivem à raiz: `active_processes` lido antes de fechar o Job `[COD cli.py:874-905]` e mortos por `KILL_ON_JOB_CLOSE` `[COD cli.py:1036-1037]` | `active_processes` no fim não é rotulado como sobreviventes; nada fora de Job | Campo `survivors_at_exit` na linha `finished`, com escopo `job` |

---

## 6. L3: agentes

| Família | O que existe | Lacuna | Menor incremento |
|---|---|---|---|
| Consumo local por agente | Desktop detecta agentes por executável e linha de comando `[COD collector.py:43-60, :237]` e agrega CPU/RAM por categoria `[COD collector.py:401-430]` | Fora do Desktop, nada; o Core não atribui consumo a agente | Para Jobs que o Core cria (`launch`, worker, `exec`), contabilidade do Job por escopo; fora disso, `unknown` |
| Cotas | `quota_normalize`: frescor `fresh/aging/stale/renewed`, confiança por fonte, `capacity_confirmed` só para leitura fresca e de confiança alta ou média, projeção de reserva `[COD quota_normalize.py:13-60, :103-109, :466-481, :644]`; CLI `quota status` somente leitura `[COD cli.py:1326-1333]`; Desktop tem parser próprio das mesmas leituras `[COD desktop/ipc/provider_adapters.py:314, :1513]` | Dois parsers para os mesmos arquivos podem divergir | Desktop exibe `status_report` do Core (DT-09); envelope com `method=reported` e a confiança da fonte |
| Tokens (só quando comprováveis) | `runtime.usage` extrai `usage` só de claude, openrouter, chatgptweb e geminiweb, e `step_finish` do opencode `[COD runtime.py:148-170]`; `aggregate_usage` com `accounting_status` `[COD runtime.py:174-191]`; `TokenMetrics` distingue 0 de `None` `[COD telemetry.py:142-174]`; Desktop lê `runs.usage` e `cognitive_telemetry` em `mode=ro` `[COD desktop/ipc/providers_telemetry.py:311-325]` | Codex e AGY como worker ficam sem tokens (correto: `unknown`). `cognitive_telemetry` só é gravado por benchmarks `[COD baseline_runner.py:728; synthetic_benchmark.py:1166]` | Regra: token só é `measured` (com `method=reported`, a divergência explícita da seção 3.1) quando o provedor o reporta na saída da própria tentativa; nunca estimar tokens por caracteres para fins de cota; resumo por tentativa na linha de execução (T3) |
| Ferramentas | `TelemetryCollector.measure_tool` `[COD telemetry.py:693]`; auditoria do broker `[COD tool_broker.py:1508]` | O worker textual não usa ferramentas; o harness não é instrumentado | Contador por run a partir da auditoria do broker, somente leitura; harness `unknown` |
| Subagentes | `delegation_depth` e `parent_lease_id` no lease `[COD governor.py:733-734]` com limite de cascata `[COD governor.py:1133-1136]`; `AI_COORDINATOR_ROLE=worker` impede nova delegação `[COD cli.py:163-164]` | Subagentes do harness são invisíveis ao Core | `l3.subagents.governed` = leases filhos por `parent_lease_id`; harness `unknown` |
| Recursos reservados | Leases ativos com perfil, peso e RAM reservada `[COD governor.py:926-951, :1200-1204]` | Leitura só pelo `status()`, que grava | Visão somente leitura (seção 11) |
| Tempo ativo, ocioso e em espera remota | `ActivityState` (`productive`, `idle`, `provider_wait`, `resource_wait`, `quota_wait`, `startup`, `shutdown`, `transition`, `unknown`) e a regra "espera do provedor não se infere de CPU baixa" `[COD resource_fingerprint.py:3-6, :27-36]`; `observe_process` instrumenta fronteiras `[COD resource_fingerprint.py:290-327]`; heartbeat só no spawn e no fim `[COD cli.py:309, :382]`; `NEEDS_INPUT` existe e nunca é produzido `[COD storage.py:225]` | Nenhum caminho real emite intervalos | `run_worker` envolve as fases conhecidas (reserva, partida suspensa, execução, validação) com `observe_process`; espera remota só por fronteira explícita (por exemplo, ponte HTTP), senão `unknown` |
| Falhas | `route_health` com classificação e cooldown `[COD availability.py:26-186, :200-212, :228-282]`; auditoria de timeout, término e saída `[COD cli.py:398-430]` | Sem taxa por janela | `l3.failures.rate` por cliente e modelo, derivada de `route_health` e `runs` em `mode=ro` |
| Transições | `run_events` com origem, destino e revisão `[COD storage.py:844-854]`; `RunState` `[COD storage.py:216-228]`; tipos ATB só como contratos, sem consumidor `[COD atb.py:1-30]` | Duração por estado não é calculada | Duração por estado derivada de `run_events`, somente leitura |

---

## 7. L4: missões

| Família | O que existe | Lacuna | Menor incremento |
|---|---|---|---|
| Dependências | DAG, validação e conjunto pronto `[COD dag.py:313, :404]`; estado por nó `[COD storage.py:2429]`; Gateway G0 com `dag_ready` `[COD gateway.py:11-20]` | Sem consumidor de despacho (`phase4d5-0-architecture.md:37`) | `l4.ready_set_size` e `l4.blocked_nodes`, somente leitura |
| Progresso e etapas | `record_step`, `telemetry_events` com passos sem checkpoint, `telemetry_summary` `[COD mission.py:331, :575-592; storage.py:877-886]`; liberação por orçamento `[COD mission.py:290-312]` | Plano de voo vazio na prática (`phase4d5-0-architecture.md:36`) | Envelope de `step_count`, `uncheckpointed_steps` e `drift_status` |
| Tempo produtivo × espera | Intervalos de `ActivityState` agregáveis por tarefa `[COD resource_fingerprint.py:389-436]` | Nenhum intervalo real (L3) | Agregação por missão depois de T3 |
| Custo | `CostMetrics` com `pricing_version` `[COD telemetry.py:296-330]`; `aggregate_usage` soma `cost` quando reportado `[COD runtime.py:185-187]` | Sem soma por tarefa ou missão; consumo de cota (% de janela) não é atribuído | Soma por missão só de custo `measured`, com a contagem de tentativas sem custo (`unknown`); nunca preencher com estimativa |
| Retrabalho | `attempts` por run `[COD storage.py:828]`; revisões de checkpoint `[COD storage.py:1411]` | Sem definição | Definição `[PROP]`: run repetido do mesmo nó ou categoria depois de `complete`, ou depois de `failed` não transitório; derivado |
| Qualidade | `landing_checks` e `verify_landing` `[COD storage.py:867-875; mission.py:508]`; `Interval.quality` só com escore validado 0..1 `[COD resource_fingerprint.py:117, :137-139]`; `quality_score` manual do benchmark `[COD cli.py:592, :630-632]` | Sem coleta automática | Envelope dos landing checks (`pass`/`fail`/`unknown`) por missão |
| Mudanças de rota | Candidatos pulados e fallback por tentativa `[COD cli.py:184-200]`; propostas de trajetória `[COD storage.py:924, :2056]` | Sem contagem por missão | Derivado de `runs.attempts` |
| Recursos por missão | Leases com `task_id`, `run_id` e `project` `[COD governor.py:722-739]`; contabilidade do Job por `exec` `[COD cli.py:870-910]` | A linha `finished` só vai para stderr | Persistir a linha `finished` localmente (T4) e agregar por `task_id` |
| Violações de expectativa | Predições gravadas `[COD storage.py:948-958, :2524-2541; trajectory.py:520]`; `drift_status`; orçamento do plano de voo `[COD mission.py:306-312]` | Predições nunca são comparadas com o resultado | Ver L5 (qualidade de predição) |

---

## 8. L5: coordenador

| Família | O que existe | Lacuna | Menor incremento |
|---|---|---|---|
| Qualidade de predição | `trajectory_predictions` com `status` e `confidence` `[COD storage.py:948-958]` | Nenhuma comparação entre predição e resultado | Relatório offline: acerto por status para cada predição com resultado conhecido, com n e intervalo |
| Erro de estimativa | `estimate` com base (`exact_key`, `pooled_key`, `fallback_broader_key`, `other_host`, `no_samples`), confiança por n e exclusão de execuções malsucedidas `[COD fingerprint_estimate.py:57-76, :138-142, :186-216, :446]`; amostras gravadas em Job privado, sem banco `[COD scripts/fingerprint_sample.py:1-40, :274]` | Na branch desde `e547a95`, mas nenhum caminho real o consome; erro nunca medido | Erro relativo `|p50 estimado − medido| / medido` por (atividade, host), só sobre execuções `ok`, com n e a confiança do estimador |
| Eficiência de decisão | Negações com motivo e `cpu_source` `[COD governor.py:1107-1131]`; linhas `waiting` e `admitted` `[COD cli.py:1097-1106]`; linhas `denied` persistidas `[COD governor.py:1045-1068]` | Espera total por admissão não é somada; as linhas de stderr se perdem | Negações por motivo, espera total e % de negações apoiadas em dado estimado, a partir de `denied`/`acquired` (banco em modo somente leitura) e das linhas locais |
| Custo da própria coordenação | Autotempo da admissão (`admission_ms`, `lock_wait_ms`, `lock_hold_ms`, `system_probe_ms`, `os_pressure_probe_ms`), devolvido e nunca persistido `[COD governor.py:78-91, :1034-1043]`; `probe_duration_ms` do rebalanceamento `[COD governor.py:1323-1363]`; `supervisor_overhead_ms` `[COD telemetry.py:250]`; `telemetry_overhead_ms` do baseline `[COD baseline_runner.py:258]` | Não somado por run; custo estrutural do lock (seção 9.4) | Soma por run: admissão + rebalanceamentos + escritas de diagnóstico + sondas, na linha `finished` |
| Eficiência de transição | `child_lifetime_s` (kernel, inclui a partida suspensa) e `duration_s` (supervisor, viés alto) na linha `finished` `[COD cli.py:856-868, :890-904; process.py:913-952]` | Fase suspensa (Job, `attach_worker`, escrita no banco) não é medida isoladamente; ATB sem medição | `suspended_start_ms` por `perf_counter` entre o `Popen` e o `resume` |
| Benefício do paralelismo | Nada. Exige referência sequencial equivalente (`phase4d5-0-architecture.md:366`) | — | Relatório só com par sequencial × paralelo do mesmo DAG; sem par, `unknown` |
| Eficiência do escalonamento | Nada: não há fila (`rg_queue` é proposta, doc do HAS §6.2) | — | Quando houver fila: espera por prioridade e starvation. Até lá, só negações e esperas |
| Impacto das políticas de contenção | Acertos do limite de processos `[COD process.py:955-1020; cli.py:912-929]`; `terminated_processes` do Job `[COD process.py:887]`; teto de CPU aplicado no rebalanceamento `[COD governor.py:1338-1362]` | O efeito do teto de CPU no tempo de execução não é medido; `applied_cpu_cap_pct` não sai do processo | Linha `finished` com tetos mínimo e máximo aplicados e a razão `cpu_s / child_lifetime_s`, comparada com a amostra sem limites do fingerprint (Job privado só com `KILL_ON_JOB_CLOSE`, `scripts/fingerprint_sample.py:9-12`) |

---

## 9. Autotelemetria dos coletores e orçamento de sobrecarga

### 9.1 O que já existe

| Meta ou medida | Onde | Observação |
|---|---|---|
| Monitor de recursos do Desktop < 1% de CPU em repouso | Gate 4D.4 `[COD docs/desktop/phase4d-roadmap.md:274]` | É a **única meta aprovada** de sobrecarga no repositório |
| `measure_collector_overhead` | `[COD collector.py:1983-2016]` | Mede só CPU do processo sobre tempo de parede; sem memória, E/S nem latência por sonda |
| Testes do coletor do Desktop | `< 1,0%` `[COD tests/test_phase4d4_resource_collector.py:258]` e `< 1,5%` `[COD tests/test_phase4d4_integrated_provenance.py:269]` | Duas metas para a mesma medida (DT-03) |
| Sonda L2 | `probe_duration_ms < 250` `[COD tests/test_os_pressure.py:18]` | Só a primeira leitura |
| Autotempo da admissão | `[COD governor.py:78-91]` | Testes só com limite inferior `[COD tests/test_governor_self_timing.py:69-74]`; nada persistido |
| Telemetria cognitiva | Docstring "< 5,0 ms" de sobrecarga da execução da telemetria `[COD tests/test_phase4c_stress_and_concurrency.py:10]` e `assert < 75 ms` sobre o ciclo inteiro de `SyntheticBenchmarkRunner.run_task`, com insert no SQLite e oráculos `[COD :537-550]` | Grandezas diferentes (meta só da telemetria × teto do ciclo completo), e nenhuma das duas mede a gravação isolada (DT-03) |
| Sonda de GPU do HAS | p95 ≤ 500 ms `[PROP]` (doc do HAS §5.5) | Ainda não aprovada |

Não existe orçamento para os coletores do Core.

### 9.2 Campos de autotelemetria `[PROP]`

Cada chamada de sonda devolve, junto com as métricas, um `CollectorSelfSample`:

- `latency_ms`: `time.perf_counter` em volta da chamada inteira (já é o padrão de `governor.py:93`).
- `thread_cpu_ms` e `process_cpu_ms`: deltas de `time.thread_time()` e `time.process_time()`.
- `calls`: número de chamadas de API do SO feitas pela sonda; `sleep_ms`: espera intencional (a janela de 120 ms da CPU não é custo de CPU, mas é latência e, dentro do lock, é contenção).
- `rss_bytes`: working set do processo coletor por `GetProcessMemoryInfo`, já carregado uma vez em `resource_fingerprint.py:218-257`; `io_bytes`: `GetProcessIoCounters` `[PROP]`.
- `persist_ms`, `rows_written`, `bytes_written` (só a partir de T4); `cache_hit` (bool).
- `effective_interval_ms`: intervalo real entre amostras da mesma família.

**Granularidade:** no Windows, o tempo de CPU de thread e de processo anda em ticks de cerca de 15,625 ms `[COD resource_fingerprint.py:163-177]`. A CPU de uma sonda isolada costuma ficar abaixo de um tick, então o orçamento é avaliado em janelas de pelo menos 60 s, com a regra R6.

### 9.3 Orçamento proposto `[PROP]` (DT-02)

| ID | Escopo | Meta | Como medir |
|---|---|---|---|
| O1 | Core em repouso (sem lease ativo) | Nenhuma amostragem de fundo: custo 0 fora de chamadas sob demanda. O Core já não tem amostrador de fundo hoje | Teste estático: nenhuma thread de amostragem é criada sem lease ou Job |
| O2 | Laço de supervisão de um `exec`, `launch` ou worker | CPU de thread da coleta ≤ 1% de um núcleo (≤ 10 ms de CPU por segundo), p95 em janelas de 60 s | `thread_cpu_ms` somado na janela |
| O3 | Host inteiro, Core e Desktop juntos, em repouso | < 1% da CPU do host (estende o Gate 4D.4 ao Core) | `measure_collector_overhead` mais O2 |
| O4 | Latência por sonda | Sistema ≤ 120 ms + 50 ms p95; L2 < 250 ms p95 (meta atual estendida de primeira leitura para p95); contabilidade de Job ≤ 5 ms p95 | `latency_ms`, n = 200 |
| O5 | Memória do coletor | Incremento de RSS ≤ 16 MiB depois de 1 h a 1 Hz | `rss_bytes` no início e no fim |
| O6 | E/S e persistência | Zero escritas por amostra no banco da máquina. `l1l2-minute`: no máximo 1 escrita agregada por minuto. Fluxos de evento (`exec-finished`, `l3-intervals`, `l5-decisions`): no máximo 60 linhas por minuto por fluxo, com o excedente contado e descartado (`dropped`). Todos os fluxos ≤ 1 MiB por dia | `rows_written`, `bytes_written`, `dropped` |
| O7 | Lock global da admissão | Nenhuma sonda nova dentro do `BEGIN IMMEDIATE`; depois de DT-06, `lock_hold_ms` p95 ≤ 50 ms | `lock_hold_ms` com 2 solicitantes concorrentes em banco de pytest |

### 9.4 Custos estruturais encontrados no código

1. **Sonda de CPU dentro do lock global.** A sonda L2 roda antes do `BEGIN IMMEDIATE` justamente para não segurar o lock `[COD governor.py:988-991]`, mas a sonda de CPU/RAM/disco roda depois dele `[COD governor.py:996, :1086-1091]`. No Windows, ela dorme `max(0,05, 0,12)` s `[COD governor.py:514, :271]`. Pelo código, cada admissão segura o lock da máquina por pelo menos cerca de 120 ms, o que limita o sistema a no máximo cerca de 8 admissões por segundo e atrasa todo `acquire` concorrente `[HIP até medir em T1]`. Mover a sonda para antes do lock com idade máxima é mudança de semântica da admissão (DT-06).
2. **1 Hz por supervisor com escrita no banco da máquina.** `rebalance_active_job` sonda e grava `last_band` a cada chamada `[COD governor.py:1330-1337]`, chamada a cada 1 s no `exec`/`launch` `[COD cli.py:985-994]` e no worker `[COD cli.py:368-374]`. Com N supervisores são N sondas e N escritas por segundo (DF-7 do doc do HAS). A telemetria nova não pode somar escritas a esse caminho.
3. **Medição duplicada da mesma grandeza.** Core e Desktop medem a CPU do host com janelas diferentes (seção 4). A mesma tela pode mostrar dois números corretos e diferentes sem dizer por quê.
4. **Varredura completa de processos a cada admissão.** A L2 percorre todos os processos por Toolhelp a cada `acquire` e a cada `status` `[COD os_pressure.py:155-171]`. O custo cresce com o número de processos; medir em T1.

### 9.5 Estratégias de contenção do custo

- **Cache por família com validade:** CPU/RAM do host 1 s para exibição; capacidade de armazenamento 10 s (como `collector.py:1058-1061`); inventário até reboot ou troca de driver; leituras de cota por `mtime` (o Desktop já usa 30 s, `desktop/ipc/provider_adapters.py:11, :31`). **Cache nunca concede:** a admissão sempre remede (P4).
- **Amostragem adaptativa:** 1 Hz só com lease ou Job ativo; se O2 estourar em 3 janelas seguidas, o intervalo dobra até 8 s e volta quando o custo ficar abaixo de 50% do orçamento `[PROP]`.
- **Sob demanda:** famílias caras (lista de PIDs do Job, handles por processo, latência de disco) só na linha `finished`, no `observe` da CLI ou no pedido do Desktop.
- **Coalescência:** dentro do mesmo processo, uma única leitura de host atende admissão, rebalanceamento e telemetria no mesmo intervalo. Compartilhar entre processos exige um meio comum e fica fora deste desenho (DT-13).

---

## 10. Persistência e retenção

### 10.1 Escritas que já existem

| Destino | O que é gravado | Frequência | Retenção hoje |
|---|---|---|---|
| Banco do governor (máquina) | `acquired`, `denied`, `os_pressure_advisory` `[COD governor.py:1045-1068, :1205-1217]`; `job_process_limit` e `_degraded` `[COD governor.py:1242-1311]`; leases e reservas | Por admissão e por evento | Nenhuma. A contagem de taxa lê `acquired` dos últimos 60 s `[COD governor.py:1138-1144]`, então qualquer retenção precisa preservar ao menos essa janela |
| Banco do governor (máquina) | `last_band` | 1 Hz por supervisor ativo `[COD governor.py:1334-1337]` | Sobrescrita |
| Banco do governor (máquina) | Esquema e `ALTER` aditivo ao abrir `[COD governor.py:702-786]` | Toda abertura | — |
| `coordination.sqlite` | `runs` (`usage`, `last_heartbeat`), `run_events`, `route_health`, `telemetry_events` `[COD storage.py:819-886; availability.py:200-212]` | Por run e por passo | Nenhuma |
| `coordination.sqlite` | `cognitive_telemetry`, somente anexação, com gatilhos que proíbem `UPDATE` e `DELETE` `[COD storage.py:1076-1126]` | Só benchmarks hoje | Impossível no lugar (gatilhos) |
| `coordination.sqlite` | `ALTER TABLE` implícito em `runs`, `tasks` e `cognitive_telemetry` ao abrir `[COD storage.py:1144, :1161, :1184]` | Toda abertura do `Store` | — |
| stderr | Linhas `admitted`, `waiting`, `job_process_limit`, `finished` `[COD cli.py:910, :921-922, :1097-1106]` | Por `exec` | Perdidas |
| Arquivo do operador | Amostras JSONL do fingerprint `[COD scripts/fingerprint_sample.py:394-404]` | Por amostra | A cargo do operador |

### 10.2 Regra até a aprovação do operador

- **Banco do governor:** nenhuma tabela, coluna, tipo de evento ou frequência de escrita nova até DEC-04 (migração só por `governor migrate`, depois do inventário de escritores `[V-15]`) e DEC-06 (retenção) do doc do HAS. Os eventos existentes continuam como estão.
- **`coordination.sqlite`:** nenhuma tabela ou coluna nova, porque o `Store` aplica `ALTER` implícito no banco compartilhado pelos clientes (`phase4d5-0-architecture.md:62`). Gravar linhas em tabelas que já existem (por exemplo, `cognitive_telemetry` a partir do `run_worker`) também fica para decisão própria (DT-07), e no laboratório só em pytest.
- **`--root` não isola o banco do governor.** Ele separa só o `coordination.sqlite`. O `Store` sempre cria `ResourceGovernor(self.db, self.root)` `[COD storage.py:563]`, e fora do pytest o banco do governor resolve para o da máquina (`C:\ProgramData\ai-coordinator\global_governor\governor.sqlite` no Windows) `[COD governor.py:608-637]`; o override `AI_COORDINATOR_GLOBAL_GOVERNOR_DIR` só vale com `PYTEST_CURRENT_TEST` `[COD governor.py:614-619]`. Qualquer `run_worker`, `exec` ou `launch` rodado fora do pytest, com qualquer `--root`, aplica esquema e `ALTER` no banco da máquina `[COD governor.py:702-786]`, toma lease `[COD storage.py:1478]` e grava `last_band` a 1 Hz `[COD cli.py:368-374; governor.py:1334-1337]`.
- **Leitura:** sempre `mode=ro` e `PRAGMA query_only`, como o leitor do Desktop já faz `[COD desktop/ipc/provider_adapters.py:1444]`. O leitor de `coordination.sqlite` em `desktop/ipc/providers_telemetry.py:325` abre só com `?mode=ro`, sem `query_only`: copiá-lo dá metade do contrato (correção candidata em T6). Nunca ler pelo construtor de `ResourceGovernor` nem por `status()` (seção 3.3).

### 10.3 Armazenamento local proposto (T4) `[PROP]` (DT-04)

- Arquivos JSONL por fluxo, com esquema versionado (`obs_sample/1`) e um registro por linha, num diretório do usuário configurado explicitamente. Sem diretório configurado, nada é persistido.
- Fluxos: `l1l2-minute` (agregados por minuto: mínimo, máximo, média, n e cobertura), `exec-finished` (a linha `finished` enriquecida), `l3-intervals` (intervalos de `ActivityState`), `l5-decisions` (negações, esperas e autotempo).
- Rotação por tamanho (8 MiB × 4 arquivos por fluxo) e por idade; escrita por anexação com `flush`, sem `fsync` por linha. O padrão `dump_jsonl` de `fingerprint_estimate.py:587` serve de base.
- Amostras de 1 Hz nunca são persistidas: ficam em memória, como no doc do HAS (§5.2).

### 10.4 Retenção proposta `[PROP]` (DT-05)

| Fluxo | Retenção | Coerência com DEC-06 |
|---|---|---|
| `l1l2-minute` | 7 dias (14 dias enquanto durar a janela de observação de DT-14) | DEC-06 propõe anel de 1440 agregados por minuto por dispositivo no banco; aqui 7 dias porque é arquivo local |
| `exec-finished` | 90 dias ou 10.000 linhas | Fonte de L5 (erro de estimativa precisa de histórico) |
| `l3-intervals` | 30 dias ou 20.000 linhas | Igual a `rg_event` em DEC-06 |
| `l5-decisions` | 30 dias ou 10.000 linhas | Igual às decisões em DEC-06 |

### 10.5 Caminho para o banco do governor (T7)

Só agregados de escopo `host` (como o `has_device_sample` por minuto do doc do HAS) e só depois de DEC-04, DEC-06 e `[V-15]`. Telemetria de missão e de agente nunca vai para o banco da máquina, porque ele pode ser gravável por outras contas locais (`[V-02]` do doc do HAS).

---

## 11. Apresentação no Desktop

- **Uma autoridade.** Valores que participam de decisão (faixa, "admitindo", vagas, negações, cotas confirmadas) só aparecem como vindos do Core, com `origin=core`. O Desktop não recalcula faixa nem compara com limiar.
- **O que continua no Desktop:** a árvore de processos do próprio Desktop (host, WebView, terminais), legítima e local, rotulada `origin=desktop_collector` `[COD collector.py:1743]`.
- **Hoje o IPC não expõe o Core:** os métodos de telemetria registrados são só `telemetry.process_tree_metrics` e `telemetry.providers_snapshot` `[COD desktop/ipc/server.py:418-419]`.
- **Incremento `[PROP]`:** método IPC somente leitura `telemetry.core_snapshot`, que chama os mesmos adaptadores do Core e monta:
  - a visão do governor por conexão `mode=ro`, só com `SELECT` (sem reclaim, sem esquema, sem commit). Como `status()` e `acquire_lease` recuperam os leases de dono e worker mortos antes de contar `[COD governor.py:886-917, :919-925, :1087]`, a visão verifica a vida dos processos com `safe_process_alive` `[COD process.py:1478]`, sem gravar nada, e mostra `ativos` e `recuperáveis` separados. As vagas e a RAM reservada são calculadas como a admissão as veria depois do reclaim e rotuladas `method=derived`; sem isso, depois de um `exec` que caiu, o Desktop mostraria o teto cheio enquanto o próximo `acquire` seria concedido;
  - a sonda L2;
  - `quota_normalize.status_report`;
  - resumos de `runs`/`run_events` em `mode=ro`.
- **Cotas:** o Desktop deixa de interpretar as leituras do aviso-cota por conta própria e exibe o relatório do Core (DT-09). O parser do Desktop pode continuar para dados que o Core não normaliza (sessões, contexto do último turno), marcado como `origin=desktop_collector`.

---

## 12. Plano faseado e critérios de aceite

Regras comuns a todas as fases:
- Os testes rodam em pytest com arquivos dirigidos, sob o protocolo de laboratório vigente (varredura de guarda antes e depois e lock de atividade pesada), sempre com banco de governor e `--root` temporários de pytest.
- Nenhum teste abre o banco do governor de produção.
- "Nativo" significa Windows real, sem mock da API do SO.
- **Repouso** (A1.1 e A1.2): antes de cada série, 60 s com CPU do host < 10% em toda janela de 1 s (`GetSystemTimes`); a série é descartada e repetida se a CPU do host passar de 20% durante a coleta `[PROP]`.
- **Prova de ausência de escrita** (usada em A1.3, A2.4, A4.2 e A6.1): (a) na conexão sob teste, um `set_authorizer` (ou `set_trace_callback`) conta toda instrução `INSERT`, `UPDATE`, `DELETE`, `REPLACE`, `CREATE`, `ALTER` e `DROP`; (b) depois de `PRAGMA wal_checkpoint(TRUNCATE)` por uma conexão do teste, comparam-se o hash do arquivo principal, o `sqlite_master` e um hash do conteúdo de cada tabela antes e depois. Contagem de linhas não vê `UPDATE` (o `last_band`, gravado a cada `acquire` e a 1 Hz pelo rebalanceamento `[COD governor.py:1093-1096, :1334-1337]`, e o reclaim `[COD governor.py:906-916]` são `UPDATE`), e hash do arquivo sem checkpoint não vê nada, porque o banco do governor está em WAL `[COD governor.py:661]` e a escrita fica no `-wal`. Quando o caminho medido já tem escritas próprias, (a) é comparado com uma rodada de referência sem telemetria, com a mesma duração e a mesma carga, e (b) não se aplica.

### T0: contrato e catálogo (puro)

- **Entrega:** módulo de envelope e catálogo (`MetricSample`, famílias do Apêndice A) e adaptadores puros para `SystemSnapshot`, `OsPressureSnapshot`, `query_job_accounting`, registros de `quota_normalize` e `Interval`.
- **A0.1** Para cada adaptador, todo campo de entrada `None`, `unavailable;...` ou com total zero produz `value=None` e `provenance=unknown`; nenhum produz 0 (teste de propriedade com entradas sintéticas).
- **A0.2** `loadavg_estimate;...` → `estimated`; `/proc/meminfo;MemFree_estimate` → `estimated`; rótulo desconhecido → `unknown` (mesma tabela de `governor.py:197-218`). Conversão de `SignalProvenance`: `derived`, `reported`, `declared` e `stale` → `unknown`, com o valor original em `method` (seção 3.1); família derivada sem regra no Apêndice A → `unknown`.
- **A0.3** As três famílias de R3 (`l2.handles.windows`/`.process`, `l2.file_descriptions.linux` e `l2.fd.posix.process`) são tipos diferentes: `handles_kind=windows_handles` e `linux_open_file_descriptions` caem em famílias diferentes, e qualquer comparação entre duas das três levanta erro.
- **A0.4** Família de taxa com uma só leitura → `unknown` com `first_sample`.
- **A0.5** Teste estático: nenhum módulo de admissão, roteamento ou launch importa o módulo novo (mesma garantia declarada em `quota_normalize.py:10-11`).
- **A0.6** O catálogo tem exatamente as famílias do Apêndice A, com o mesmo `obs_level`, unidade e método (o teste compara com a lista do apêndice); família reservada existe no catálogo, mas sem adaptador.

### T1: autotelemetria e medição de custo (sem persistência)

- **Entrega:** `CollectorSelfSample` em volta das sondas existentes; harness de medição em pytest.
- **A1.1 (nativo)** n = 200 chamadas por sonda, em série, em repouso: relatório JSON com p50/p95 de `latency_ms` e CPU somada. Aprovado só se, contra os valores provisórios de O4, o p95 da sonda de sistema ficar ≤ 170 ms, o da L2 < 250 ms e o da contabilidade de Job ≤ 5 ms. Se falhar, o critério falha e o relatório vai ao operador para DT-02; um valor novo de O4 só vale depois de aprovado, nunca pelo próprio teste.
- **A1.2 (medição, sem aprovação)** Dois processos fazem 50 `acquire` cada, em repouso, num banco de pytest com configuração fixa: `max_delegations_per_window` ≥ 200, `max_global_concurrent` ≥ 2 e cada lease liberado logo depois de concedido, para que as 100 tentativas passem pelo caminho de concessão. Com o padrão (12 por 60 s e teto 4 `[COD governor.py:145-148]`), a maioria cairia nas negações `rate_limit_exceeded` e `concurrency_limit` `[COD governor.py:1138-1166]`, que gravam `denied` e fazem commit, e as duas distribuições se misturariam. O relatório separa `lock_wait_ms` e `lock_hold_ms` das tentativas concedidas e das negadas, com a faixa de cada uma. É a evidência para DT-06; nenhum limiar é aprovado aqui.
- **A1.3** Laço de 1 Hz por 10 min com 1 Job sintético, no processo do teste. Aprovado só se o p95 de `thread_cpu_ms` por segundo nas 10 janelas de 60 s ficar ≤ 10 ms (O2 provisória) e se a contagem de instruções de escrita na conexão do governor for igual à de uma rodada de referência sem telemetria (prova de ausência de escrita, item a).
- **A1.4 (medição, sem aprovação)** Gravação isolada da telemetria cognitiva: n = 200 registros num `coordination.sqlite` de pytest, com `perf_counter` só em volta da gravação; relatório com p50/p95. É a evidência para o limiar de DT-03.

### T2: lacunas de L1/L2, consultivas

- **Entrega:** CPU por núcleo, rede, GPU por LUID, VRAM do adaptador e latência do volume alvo por PDH com nomes em inglês; threads e PPID por processo no laço Toolhelp; releitura dos limites efetivos do Job; janela de aquisições restante; monitor de limite de processos no Job do worker; `survivors_at_exit`.
- **A2.1 (nativo)** O número de instâncias por núcleo é igual a `os.cpu_count()`; a média dos núcleos fica a até 10 p.p. do `_total` na mesma coleta `[PROP]`.
- **A2.2** Com camada PDH falsa que falha, toda família nova é `unknown`, e a primeira leitura de taxa é `first_sample`.
- **A2.3 (nativo)** Taxa de CPU relida de um Job de pytest é igual à aplicada por `set_job_cpu_rate`.
- **A2.4** A janela de aquisições restante é igual a `max_delegations_per_window` menos as `acquired` dos últimos `rate_window_seconds` em banco de pytest, sem nenhuma escrita (prova de ausência de escrita, itens a e b).
- **A2.5 (nativo)** Um worker de pytest que tenta passar do limite de processos gera acerto no monitor, e a linha de saída tem o contador.

### T3: L3/L4 no caminho real (só em pytest)

- **Isolamento:** só em pytest, com banco de governor temporário pelo override que vale só sob pytest. `--root` de laboratório não basta: ele separa só o `coordination.sqlite`, e o `run_worker` continua abrindo e gravando o banco da máquina (seção 10.2). Uma execução fora do pytest exigiria um `shared_db_path` aprovado pelo operador, que o `Store` hoje nem aceita, e fica bloqueada até DEC-04 e `[V-15]`.
- **Entrega:** `run_worker` instrumentado com `observe_process` nas fases conhecidas, resumo de tokens por tentativa e duração por estado derivada de `run_events`.
- **A3.1** Com worker falso e todas as tentativas bem-sucedidas, os intervalos de um run não se sobrepõem e cobrem pelo menos 95% do tempo de parede do run `[PROP]`, em relógio monotônico (a tolerância é de tempo de parede, não o tick de CPU de 15,625 ms). O trecho entre fases que nenhum intervalo cobre sai como lacuna explícita em `coverage`. Com uma tentativa que falha, o corpo que falhou emite um intervalo `transition` ou `unknown` com a duração até a falha, e a mesma cobertura vale; hoje `observe_process` só grava corpo concluído `[COD resource_fingerprint.py:294-296, :312, :318]`, então essa emissão é parte da entrega.
- **A3.2** Nenhum intervalo `provider_wait` é emitido sem fronteira explícita; sem ela, `unknown` (teste com worker falso de CPU baixa).
- **A3.3** Tokens: worker falso sem `usage` → `unknown`; com `usage` → `measured` com os mesmos valores.

### T4: persistência local e retenção

- **Entrega:** fluxos JSONL da seção 10.3, rotação e retenção.
- **A4.1** Com carga sintética fixa (1 h simulada de `l1l2-minute` e 1.000 eventos por fluxo de evento, 100 deles no mesmo minuto): a rotação acontece no tamanho configurado; arquivos mais velhos que a retenção são removidos; o número de linhas e de bytes de cada fluxo é igual ao esperado; cada fluxo fica ≤ 1 MiB por dia simulado; no minuto de rajada, cada fluxo de evento grava 60 linhas e conta 40 `dropped` (O6).
- **A4.2** Zero instruções de escrita do código de T4 na conexão do governor de pytest (prova de ausência de escrita, item a, contra a rodada de referência) e zero tabelas novas no `coordination.sqlite` de pytest (`sqlite_master` igual antes e depois).
- **A4.3** Sem diretório configurado, nenhum arquivo é criado.

### T5: L5 em relatórios offline

- **Entrega:** relatório determinístico de erro de estimativa (com `fingerprint_estimate.py`, já na branch), qualidade de predição, custo da coordenação e eficiência de decisão.
- **A5.1** Relatório gerado a partir de JSONL fixo é idêntico ao arquivo de referência (golden), independentemente da ordem das linhas.
- **A5.2** Métrica com n < 5 sai com confiança `low`; sem par sequencial, o benefício do paralelismo sai `unknown`.

### T6: Desktop

- **Entrega:** `telemetry.core_snapshot` somente leitura e rótulos de autoridade e origem na UI.
- **A6.1** Chamar o método 100 vezes não grava no banco do governor de pytest, pela prova de ausência de escrita (itens a e b); os arquivos `-wal`/`-shm` podem ser criados pelo SQLite numa abertura `mode=ro` e não contam como escrita lógica. Com um lease de dono morto no banco, a visão o mostra como `recuperável` e as vagas já o descontam (seção 11).
- **A6.2** Vitest: todo valor de decisão exibido tem `origin=core`; teste estático garante que o Desktop não importa classificação de faixa.

### T7: persistência no banco do governor (bloqueada)

- **Entrada:** DEC-04, DEC-06 e `[V-15]` decididos. Só agregados de escopo `host`, com anel limitado e escrita no máximo por minuto.

---

## 13. Riscos

| ID | Risco | Probabilidade/impacto | Mitigação |
|---|---|---|---|
| RT-01 | Efeito do observador: a coleta perturba o que mede (CPU, lock, disco) | Média/médio | Orçamento O1–O7 medido em T1; amostragem adaptativa; nada novo dentro do lock |
| RT-02 | Mais contenção no banco da máquina (DF-7) | Alta se ignorado/alto | P7 e seção 10.2: nenhuma escrita nova antes de DEC-04/DEC-06 |
| RT-03 | Duas verdades (Desktop × Core) na mesma tela | Alta/médio | `origin` obrigatório; valores de decisão só do Core (seção 11) |
| RT-04 | Métricas enganosas: `% Disk Time`, máximo de GPU entre adaptadores, zona ACPI tomada por temperatura de CPU | Média/médio | Flags `clamped`, escopo `host`, família `acpi_zone` separada (R8, DT-12) |
| RT-05 | Faixa calculada com CPU estimada (`loadavg`) ou com leitura desconhecida (os zeros de uma sonda que falhou, contradição 5 da seção 3.3) também **concede** quando o valor é baixo `[COD governor.py:1092, :405-408, :270, :504, :558-579]` | Baixa/alto | Fora do escopo deste desenho (muda admissão); encaminhar ao doc do HAS sob P4 como candidato a "faixa mínima `elevated` com CPU estimada" e "negar ou esperar com CPU ou RAM desconhecida" |
| RT-06 | Privacidade: linha de comando lida para detectar agentes (`collector.py:224-262`) vazar para persistência | Baixa/alto | P8: só `agent_kind` é persistido; texto livre por `scrub_sensitive_text` |
| RT-07 | Nomes de contadores localizados: `Get-Counter` com nomes em inglês falhou neste Windows em pt-BR `[MED]` | Alta se usar nome localizado/médio | Só `PdhAddEnglishCounterW`, como o Desktop já faz (`collector.py:688`) |
| RT-08 | Paridade de plataforma: várias famílias só existem no Windows | Alta/baixo | `platform_specific` e `unknown` explícito; nenhum aceite exige paridade antes da 4D.6 |
| RT-09 | Crescimento sem limite de tabelas existentes (`resource_governor_events`, `cognitive_telemetry` imutável) | Média/médio | Retenção fica com DEC-06; a telemetria nova não grava nelas |
| RT-10 | Granularidade de tick produz CPU por sonda abaixo de um tick | Alta/baixo | Avaliar orçamento só em janelas ≥ 60 s (seção 9.2) |
| RT-11 | `fingerprint_estimate` (`ecb08f0`) entrou na branch por fast-forward, sem revisão conjunta com a telemetria | Baixa/médio | Revisão curta da integração (DT-10) antes de o estimador alimentar relatório; não bloqueia T5 |
| RT-12 | Execução de laboratório fora do pytest, com `--root` separado, grava no banco do governor da máquina (esquema, lease e `last_band`) | Média/alto | T3 e DT-07 só em pytest; seção 10.2 |

---

## 14. Decisões em aberto para o operador

1. **DT-01 Tipo de proveniência do envelope.** Recomendação: manter `MetricProvenance` com três valores e tratar frescor, origem e método como eixos separados. A conversão do `SignalProvenance` segue a regra conservadora do doc do HAS (§7.6): só `measured` e `estimated` passam, o resto vira `unknown`, com o valor original em `method`. Família derivada é `unknown`, salvo regra própria no Apêndice A. Única divergência a aprovar: tokens e custo informados pelo provedor na própria tentativa contam como `measured` (seção 3.1), só para relatório. Alternativa: adotar os sete valores do HAS também aqui.
2. **DT-02 Orçamento de sobrecarga do Core** (seção 9.3, todos `[PROP]`): O2 ≤ 1% de um núcleo por supervisor; O3 < 1% do host com Core e Desktop; O4 por sonda; O5 ≤ 16 MiB; O6 ≤ 1 MiB/dia por fluxo; O7 ≤ 50 ms depois de DT-06. Recomendação: aprovar como metas provisórias e reconfirmar com os dados de T1.
3. **DT-03 Metas dos testes.** Coletor do Desktop: 1,0% ou 1,5% para a mesma medida. Telemetria cognitiva: 5 ms (docstring, só a execução da telemetria) e 75 ms (assert, ciclo completo de `run_task` com SQLite e oráculos) são grandezas diferentes, não uma divergência. Recomendação: 1,0% para o coletor (o Gate 4D.4 diz < 1%); manter as duas metas da telemetria com nomes próprios e fixar o limiar da gravação isolada com os dados de A1.4.
4. **DT-04 Local da persistência antes do banco do governor.** Recomendação: JSONL num diretório do usuário configurado explicitamente, desligado por padrão. Decidir o diretório padrão do runtime central e quem pode ligá-lo.
5. **DT-05 Retenção dos fluxos locais** (seção 10.4): 7 dias (14 durante a janela de DT-14), 90 dias/10.000, 30 dias/20.000 e 30 dias/10.000.
6. **DT-06 Sonda de CPU/RAM/disco fora do `BEGIN IMMEDIATE`**, com idade máxima (por exemplo 250 ms) e remedição se vencer. Muda a semântica da admissão (a faixa passa a vir de uma amostra levemente anterior ao lock). Recomendação: decidir depois de A1.2; até lá, nada muda.
7. **DT-07 Gravação pelo `run_worker` em tabelas existentes do `coordination.sqlite`** (`cognitive_telemetry`, resumo de tentativas). Recomendação: só em pytest, com banco de governor temporário, até a revisão de versões mistas, DEC-04 e `[V-15]`. Um `--root` de laboratório não basta, porque separa só o `coordination.sqlite`, e fora do pytest o `run_worker` continua gravando no banco do governor da máquina (seção 10.2, RT-12). No runtime central, só depois de aprovação própria.
8. **DT-08 Corrigir as contradições 1 e 2 da seção 3.3** (`LatencyMetrics` padrão "0 ms medido"; negativos virando 0 em `TokenMetrics`/`CostMetrics`). Afeta `baseline_runner.py` e relatórios já gravados. Recomendação: corrigir com teste de compatibilidade de leitura dos relatórios existentes.
9. **DT-09 Fonte das cotas no Desktop.** Recomendação: exibir `quota_normalize.status_report` do Core e manter o parser do Desktop só para o que o Core não normaliza.
10. **DT-10 Revisão da integração de `ecb08f0`.** A integração já aconteceu: `lab/4d53-overnight` avançou por fast-forward para `e547a95` às 03:44 de 02/12, com `fingerprint_estimate.py` e `scripts/fingerprint_sample.py`. Resta decidir se ela precisa de revisão própria junto com a telemetria. Recomendação: revisão curta antes de o estimador alimentar relatório; não bloqueia T5.
11. **DT-11 Nome dos níveis.** Recomendação: "L1–L5 de observabilidade" no texto e `obs_level` textual nos dados, para não colidir com a hierarquia de memória L0–L4 da arquitetura.
12. **DT-12 Temperatura.** Recomendação: aceitar a zona ACPI só como `acpi_zone`, nunca como temperatura de CPU; temperatura de CPU fica `unknown` sem fonte sem administrador; GPU só via NVML pelo HAS.
13. **DT-13 Compartilhar amostras entre processos** (cache comum para vários supervisores). Recomendação: não agora; reavaliar se A1.3 mostrar O2 estourado com vários supervisores.
14. **DT-14 Janela de observação de L2** antes de qualquer limiar de contagem, para alimentar DEC-12. Proposta: 14 dias de agregados `l1l2-minute` correlacionados com os eventos `job_process_limit` e com falhas 1816, sem nenhum efeito na admissão, com a retenção de `l1l2-minute` em 14 dias durante a janela (seção 10.4). Limite de cobertura: O1 proíbe amostragem de fundo e a amostragem de 1 Hz só existe com lease ou Job ativo (seção 9.5), mas o incidente que motivou a L2 foi 1816 em forks do Git Bash sob o harness, fora de trabalho governado (`os_pressure.py:4-6`), onde não haveria linhas. Opções: (a) restringir a correlação às falhas 1816 dentro de Jobs governados e declarar essa cobertura no relatório; (b) um amostrador de observação ligado pelo operador só durante a janela, com 1 leitura por minuto, orçamento próprio e registro como exceção explícita a O1. Recomendação: (a) por padrão; (b) só se o operador aprovar a exceção.

---

## 15. Limitações deste desenho

- **Leitura estática:** o código foi lido em `cc9950d` e em `ecb08f0` (por `git show`) e as citações foram revalidadas em `e547a95`; nenhum teste foi executado para este documento.
- **Medições únicas:** as sondas `[MED]` de hoje são leituras isoladas de disponibilidade (contadores por núcleo, rede e zonas térmicas), não séries temporais nem medidas de custo.
- **Custos ainda inferidos:** os custos da seção 9.4 vêm do código e viram medida só em T1.
- **Dependência do doc do HAS:** inventário de GPU, SR&P e retenção no banco da máquina são definidos lá; mudanças naquele documento podem mudar as fases T2 e T7.

---

## Apêndice A. Catálogo de famílias (lista fixa de A0.6) `[PROP]`

Toda família das seções 4–8 tem aqui um ID, o nível, a unidade, o método, o escopo, a regra de proveniência e a fase em que passa a ter dado real. "Reservada" quer dizer que o ID existe no catálogo, mas a fonte pertence a outro documento e não há adaptador. `<estado>` se expande nos nove valores de `ActivityState` (`productive`, `idle`, `provider_wait`, `resource_wait`, `quota_wait`, `startup`, `shutdown`, `transition`, `unknown`), um ID por valor. As chaves da visão `slots` (seção 5) apontam para as famílias `l2.slots.*`; a chave `commit_bytes` é `l2.commit.headroom_bytes`.

### A.1 L1 hardware (`obs_level=hardware`)

| Família | Unidade | Método | Escopo | Proveniência | Dado real a partir de |
|---|---|---|---|---|---|
| `l1.cpu.global` | pct_host | instant_delta | host | `provenance_of(cpu_source)`: nativa → measured; `loadavg_estimate` → estimated; `unavailable` → unknown | T0 |
| `l1.cpu.per_core` | pct_core | counter_rate | core | measured; primeira leitura unknown (R4) | T2 |
| `l1.ram.available` | bytes | snapshot | host | `provenance_of(ram_source)`; total 0 → unknown | T0 |
| `l1.ram.reserved_by_leases` | bytes | declared | host | unknown (reserva pedida, não medida) | T6 |
| `l1.gpu.device` | state | snapshot | device | conforme o inventário do HAS | reservada (doc do HAS §5.2) |
| `l1.gpu.engine_util` | pct | counter_rate | device (LUID) | measured; primeira leitura unknown | T2 |
| `l1.gpu.engine_util.host_max` | pct | derived | host (R8) | measured por regra: máximo exato de leituras measured da mesma coleta | T6 |
| `l1.gpu.vram.dedicated_used` | bytes | snapshot | device | measured | T2 |
| `l1.gpu.vram.shared_used` | bytes | snapshot | device | measured | T2 |
| `l1.disk.free_bytes` | bytes | snapshot | volume | `provenance_of(disk_source)` | T0 |
| `l1.disk.used_pct` | pct | snapshot | volume | `provenance_of(disk_source)` | T0 |
| `l1.disk.latency_s_per_transfer` | s | counter_rate | volume | measured; primeira leitura unknown | T2 |
| `l1.disk.queue_length` | count | snapshot | volume | measured | T2 |
| `l1.disk.time_pct` | pct | counter_rate | host | measured, com `clamped` | T6 |
| `l1.disk.job_io_bytes` | bytes | cumulative_total | job | measured | T0 |
| `l1.disk.job_io_ops` | count | cumulative_total | job | measured | T0 |
| `l1.net.bytes_received_per_s` | bytes_per_s | counter_rate | interface | measured, sem loopback; primeira leitura unknown | T2 |
| `l1.net.bytes_sent_per_s` | bytes_per_s | counter_rate | interface | measured, sem loopback; primeira leitura unknown | T2 |
| `l1.device.state` | state | snapshot | device | conforme o inventário PnP do HAS | reservada (doc do HAS) |
| `l1.thermal.acpi_zone` | celsius | snapshot | thermal_zone | measured (temperatura da zona, não da CPU) | T2 |
| `l1.thermal.throttle_reasons` | count | snapshot | thermal_zone | measured | T2 |
| `l1.thermal.cpu` | celsius | snapshot | host | sempre unknown sem fonte sem administrador (DT-12) | T0 |

### A.2 L2 sistema operacional (`obs_level=os`)

| Família | Unidade | Método | Escopo | Proveniência | Dado real a partir de |
|---|---|---|---|---|---|
| `l2.processes.count` | count | snapshot | host | measured; sem fonte → unknown | T0 |
| `l2.tree.nodes` | count | snapshot | tree | measured (árvore do Desktop) | T6 |
| `l2.job.members` | count | snapshot | job | measured (`JobObjectBasicProcessIdList`) | T2 |
| `l2.threads.count` | count | snapshot | host | measured | T0 |
| `l2.threads.process` | count | snapshot | process | measured (laço Toolhelp; o PPID é atributo do escopo, não família) | T2 |
| `l2.handles.windows` | count | snapshot | host | measured | T0 |
| `l2.handles.windows.process` | count | snapshot | process | measured | T2 |
| `l2.file_descriptions.linux` | count | snapshot | host | measured | T0 |
| `l2.fd.posix.process` | count | snapshot | process | measured | T2 |
| `l2.commit.used` | bytes | snapshot | host | measured | T0 |
| `l2.commit.limit` | bytes | snapshot | host | measured | T0 |
| `l2.commit.headroom_bytes` | bytes | derived | host | measured por regra: limite − uso da mesma leitura | T0 |
| `l2.commit.job_peak` | bytes | cumulative_total | job | measured | T0 |
| `l2.console_hosts.count` | count | snapshot | host | measured | T0 |
| `l2.console_hosts.job` | count | snapshot | job | measured | T2 |
| `l2.services.state` | state | reported | — | unknown (reported; só nega) | reservada (SR&P F1) |
| `l2.job.process_limit` | count | snapshot | job | measured | T0 |
| `l2.job.active_processes` | count | snapshot | job | measured | T0 |
| `l2.job.cpu_rate_effective` | pct_host | snapshot | job | measured (relida depois de aplicar) | T2 |
| `l2.job.memory_limit_effective` | bytes | snapshot | job | measured (relido depois de aplicar) | T2 |
| `l2.slots.governor_concurrency` | count | derived | host | unknown até regra própria em T6 (vagas depois do reclaim, seção 11) | T6 |
| `l2.slots.ram_reservation` | bytes | derived | host | unknown até regra própria em T6 | T6 |
| `l2.slots.acquisition_rate_window` | count | derived | host | unknown até regra própria em T2 (A2.4) | T2 |
| `l2.slots.job_active_processes` | count | derived | job | measured por regra: limite − ativos da mesma consulta | T2 |
| `l2.process_limit.hits` | count | cumulative_total | job | measured (porta de conclusão, melhor esforço) | T2 |
| `l2.process_create.error_1816` | count | cumulative_total | job | measured dentro de Job; fora de Job, unknown | T2 |
| `l2.leases.reclaimable` | count | derived | host | unknown até regra própria em T6 | T6 |
| `l2.job.survivors_at_exit` | count | snapshot | job | measured | T2 |

### A.3 L3 agentes (`obs_level=agent`)

| Família | Unidade | Método | Escopo | Proveniência | Dado real a partir de |
|---|---|---|---|---|---|
| `l3.agent.cpu_s` | s | cumulative_total | job | measured (contabilidade do Job); fora de Job criado pelo Core, unknown | T3 |
| `l3.agent.working_set` | bytes | snapshot | tree | measured, com `non_additive` (R7) | T6 |
| `l3.agent.cpu_pct` | pct_host | derived | tree (por categoria) | measured por regra: soma exata das leituras por processo da mesma coleta | T6 |
| `l3.quota.window_used` | pct_window | reported | provider | unknown (reported; só nega) | T0 |
| `l3.quota.capacity_confirmed` | state | reported | provider | unknown (reported; só nega) | T0 |
| `l3.tokens.input` | count | reported | run | measured quando o provedor informa na própria tentativa (divergência de DT-01); senão unknown | T3 |
| `l3.tokens.output` | count | reported | run | idem | T3 |
| `l3.tokens.total` | count | reported | run | idem | T3 |
| `l3.tools.calls` | count | derived | run | measured por regra: contagem exata da auditoria do broker; harness unknown | T3 |
| `l3.subagents.governed` | count | derived | lease | measured por regra: contagem exata de leases filhos por `parent_lease_id` | T6 |
| `l3.lease.reserved_ram` | bytes | declared | lease | unknown (reserva pedida) | T6 |
| `l3.activity.<estado>_s` | s | instant_delta | run | measured com fronteira explícita; `provider_wait` sem fronteira vira unknown (A3.2) | T3 |
| `l3.failures.rate` | pct | derived | provider (cliente e modelo) | unknown até regra própria em T5 | T5 |
| `l3.state.duration_s` | s | derived | run | measured por regra: diferença de carimbos de `run_events` | T3 |

### A.4 L4 missões (`obs_level=mission`)

| Família | Unidade | Método | Escopo | Proveniência | Dado real a partir de |
|---|---|---|---|---|---|
| `l4.ready_set_size` | count | derived | mission | measured por regra: contagem exata do DAG | T5 |
| `l4.blocked_nodes` | count | derived | mission | measured por regra: contagem exata do DAG | T5 |
| `l4.step_count` | count | snapshot | mission | measured | T5 |
| `l4.uncheckpointed_steps` | count | snapshot | mission | measured | T5 |
| `l4.drift_status` | state | derived | mission | unknown (classificação) | T5 |
| `l4.activity.<estado>_s` | s | derived | mission | soma de `l3.activity.<estado>_s`: measured só se todos os intervalos forem measured; senão unknown, com `coverage` | T5 |
| `l4.cost_usd` | usd | reported | mission | soma só de custo measured; tentativas sem custo contadas em `coverage` | T5 |
| `l4.rework_runs` | count | derived | mission | unknown até a definição `[PROP]` da seção 7 ser aprovada | T5 |
| `l4.landing_checks` | state | snapshot | mission | measured (`pass`/`fail`); sem check, unknown | T5 |
| `l4.route_changes` | count | derived | mission | measured por regra: contagem exata em `runs.attempts` | T5 |
| `l4.resources.cpu_s` | s | cumulative_total | mission | soma das linhas `finished` por `task_id`; measured só com todas as linhas presentes | T5 |

Violações de expectativa não têm família própria: usam `l5.prediction.accuracy`.

### A.5 L5 coordenador (`obs_level=coordinator`)

| Família | Unidade | Método | Escopo | Proveniência | Dado real a partir de |
|---|---|---|---|---|---|
| `l5.prediction.accuracy` | pct | derived | coordinator | estimated (estatística amostral, com n e intervalo); n = 0 → unknown | T5 |
| `l5.estimate.relative_error` | pct | derived | coordinator (por atividade e host) | estimated, com n e a confiança do estimador; só execuções `ok` | T5 |
| `l5.decisions.denials` | count | derived | coordinator (por motivo) | measured por regra: contagem exata de `denied` | T5 |
| `l5.decisions.wait_s` | s | derived | coordinator | measured por regra: soma de esperas medidas | T5 |
| `l5.decisions.denials_on_estimated_pct` | pct | derived | coordinator | measured por regra: razão exata de contagens | T5 |
| `l5.coordination.overhead_ms` | ms | derived | run | measured só se todos os termos forem measured; senão unknown, com `coverage` | T3 |
| `l5.transition.suspended_start_ms` | ms | instant_delta | run | measured (`perf_counter`) | T3 |
| `l5.parallelism.benefit` | pct | derived | mission | estimated com par sequencial × paralelo do mesmo DAG; sem par, unknown | T5 |
| `l5.scheduling.wait_by_priority` | s | derived | coordinator | sem fonte | reservada (sem fila; doc do HAS §6.2) |
| `l5.containment.cpu_cap_applied_pct` | pct_host | snapshot | job | measured (teto aplicado; mínimo e máximo na linha `finished`) | T3 |
| `l5.containment.cpu_ratio` | pct_core | derived | job | measured por regra: `cpu_s / child_lifetime_s` do mesmo Job | T3 |
