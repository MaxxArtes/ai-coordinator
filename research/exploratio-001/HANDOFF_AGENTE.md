# Retomada do laboratório

Base experimental de leitura 794f319257360030e0d77985a9a764c85b2cbacb (INTEGRATIO CP-002). CORE EVOLUTION em 7e21606601d5558ee1e8a298ad1fa03090a07475. CONTINUUM CP-006 em ed73a51921c055991f2c477faf58fa0f83fcdf88. Todos conferidos no GitHub. A branch de pesquisa nova deriva da base do INTEGRATIO e só acrescenta esta pasta.

    python3 -m unittest discover -s tests -v
    python3 -m experiments.run --output benchmark_results.json
    python3 -m experiments.report benchmark_results.json
    python3 -m experiments.inflight
    python3 -m experiments.adapt

Dependências: Python 3.11+ e biblioteca padrão. Rodadas e sementes são fixadas pelos scripts e protocolos. Usar arquivos gzip do pacote como evidência e MANIFEST para integridade. Continuar com join em voo sob falha e cancelamento, depois reteste de memória entre missões por recibos reais do ToolBroker já publicado no INTEGRATIO.

[Resultados](EXPERIMENTAL_RESULTS.md) · [Plano local](LOCAL_IMPLEMENTATION_PLAN.md) · [Benchmark](BENCHMARK_RESULTS.md)

## Retomada após CP-002

    python3 -m experiments.recovery
    python3 -m experiments.adaptive_verify
    PYTHONPATH="$PWD:/checkout/integratio/research/integratio-001:/checkout/integratio/src" python3 -m experiments.real_receipts

O checkout para a última instrução usa INTEGRATIO 794f3192 e o Core original herdado de 7e216066. Executar sem rede e com arquivos de fixture. Em seguida, avançar em autonomia e antecipação. [Detalhes](stage2/RECOVERY_AND_RECEIPTS.md)

## Reproduzir CP-003

    python3 -m experiments.autonomy_runner
    python3 -m experiments.partition
    python3 -m experiments.prefetch
    python3 -m experiments.forecast_holdout
    python3 -m experiments.local_worker_recovery
    PYTHONPATH="$PWD:/checkout/integratio/research/integratio-001:/checkout/integratio/src" python3 -m experiments.signed_receipts

Linux físico para runners com getrusage/processos. Resultados: stage2/AUTONOMY_AND_FORECAST.md. Prioridade seguinte: avaliar recuperação com múltiplos consumidores cancelando independentemente, e mover a prova do digest para a fronteira transacional do Core em um piloto separado.

## Reproduzir CP-004

    python3 -m experiments.concurrent_consumers
    python3 -m unittest discover -s tests -v

[Controle com threads reais](stage2/CONCURRENT_CONSUMERS.md). A persistência e a revalidação pelo autorizador do Core ainda são condições de integração.

## Reproduzir CP-005

    python3 -m experiments.atomic_publication
    python3 -m experiments.verify_stage2

Mover a prova de digest completo para uma fronteira transacional versionada do Core. Validar outbox se a persistência do Ledger e do grafo for separada, e testar recuperação de publicação entre processos antes de qualquer piloto.

## CP-006 · Revalidação na alpha.2

    PYTHONPATH="$PWD:/checkout/alpha2/src" python3 -m experiments.alpha2_bridge_probe

Checkout destacado de 8161b5b3. Reusar reconciliação por operation_key da alpha.2; acrescentar publicação garantida do resultado completo e autorização do destinatário. [Compatibilidade](stage2/ALPHA2_COMPATIBILITY.md)
