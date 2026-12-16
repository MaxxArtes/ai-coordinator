# HANDOFF_AGENTE: INTELLIGENTIA 004
Para reproduzir: extrair `ai_coordinator` de 89f3b4f (`git archive 89f3b4f ai_coordinator | tar -x -C /tmp/src`), depois
`python3 -I experiments/e13_context.py /tmp/src/ai_coordinator data` e `E13_STRESS=1 python3 -I experiments/e13_context.py /tmp/src/ai_coordinator data`.
Testes: `python3 -I tests/test_intelligentia_004.py`.
Arquivos: `prototypes/context_pack.py` (Workspace, Memory, build), `experiments/e13_context.py`, `data/`.
Depende de `research/intelligentia-001/prototypes/corpus.py` (oráculo AST), presente nesta branch.
Próximo agente: não reabrir esta missão; usar o relatório na SYNTHESIS 001 e o plano de medição real em NEXT_IMPLEMENTATION_INSTRUCTIONS.
