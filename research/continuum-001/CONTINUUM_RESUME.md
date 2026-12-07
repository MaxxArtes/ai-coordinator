# Retomada · CONTINUUM 001

A unidade de persistência é `research/cloud/continuum-001` sob `research/continuum-001/`. Identidade de base em AI_COORDINATOR_CURRENT_STATE.md, resultados no último checkpoint de STATUS_AGENTE e prioridades em RESEARCH_BACKLOG.md. O material publicado é sintético ou agregado autorizado.

1. Verificar o HEAD remoto e o manifesto. Não trocar de base silenciosamente nem escrever em main, release ou branches de produção.
2. Executar `python3 -m unittest discover -s tests -v` no diretório de pesquisa.
3. Extrair os arquivos JSON do pacote de evidência em `benchmarks/` e executar `python3 experiments/audit.py`. Os arquivos de desempenho físico variam entre rodadas. Reproduzir as comparações, preservando dados brutos.
4. Reproduzir C01 com `python3 experiments/benchmark_hooks.py`, e os comparativos Rust/Go com `benchmark_compiled.py` e `hook_contention.py` passando `--rustc` e `--go`. Toolchains e seeds constam no código e em `sources/toolchains.sha256`.
5. Para C05, rodar `python3 experiments/crash_matrix.py`. Para C03–C04, `resident_sched.py` e `scheduling_followup.py`. C07 é `model_fingerprint.py` e C09 é `drift.py`. O benchmark C02 usa `telemetry_transport.py`. Relação de comandos no EXPERIMENT_INDEX.
6. Próxima hipótese: o hook persistente permanece vantajoso sob timeout/restart se a fila for limitada e a fase de readiness for explícita. Manter toda autoridade de efeito no Core e medir recuperação separadamente.

O bundle local não foi utilizado. Testes próprios do produto usam o commit público `1d170c5b675548469e311525bf7f1d18f2123870` e foram executados em Linux. As medições sintéticas não homologam GPU nem Windows.

## Frente permanente de compatibilidade

Ler [CP-005](checkpoints/CP-005.md) e o [relatório Windows](reports/WINDOWS_SANDBOX_RESEARCH.md). WPS‑01: `python3 experiments/approval_storm.py` e `python3 -m unittest discover -s tests -v`. Prioridades: reentrada com justiça, confirmação de releases upstream e homologação em Windows autorizado com sandbox ativo. Esta frente pertence ao Work Cloud. REMOTE LAB 001 conserva o escopo da bancada.

CP‑006 concluiu o [WPS‑02](reports/APPROVAL_FAIRNESS.md) com dados reproduzíveis em `benchmarks/approval-fairness-WPS-02.zip`. Próximos ensaios: falsos diagnósticos de incompatibilidade, limites emprestáveis e prazos em missões concorrentes, timeout/reinício de hooks. Preflight MSIX, B3‑09 e homologação de descendentes seguem no eixo nativo.
