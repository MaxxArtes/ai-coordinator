# Handoff · CORRECTIO 001

- O que existe: 7 patches em `patches/`, 17 laboratórios em `labs/`, 8 arquivos de teste em `tests/`, protótipo do lote em `prototypes/`, brutos em `raw/`, checkpoints em `checkpoints/`.
- Linha de base: suíte da alpha.2 no Linux = 1273 passados, 2 falhas de ambiente (bundle desktop não construído; probe de site-packages), 58 pulados. Todos os patches juntos: 1287 passados.
- Armadilhas: `python -I` ignora PYTHONPATH; o laboratório def17 derruba o interpretador na alpha.2 (por isso uma execução por processo); `observe_executor` da ponte é ligado na definição (use o wrapper de `runtime_from_env`); MAX_SESSION_CALLS = 2000.
- Próximo passo: NEXT_IMPLEMENTATION_INSTRUCTIONS.md.
