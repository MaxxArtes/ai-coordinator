# Baseline

Base `66b11903ca2539c347def5171945bf74276f0bdb`. A [verificação pública do commit](https://github.com/MaxxArtes/ai-coordinator/actions/runs/46024856326) passou em Python 3.11 e 3.14 nas três plataformas.

| Plataforma | Aprovados | Ignorados |
|---|---:|---:|
| Windows | 1.283 | 3 |
| Ubuntu | 1.231 | 55 |
| macOS | 1.232 | 54 |

A execução local de `python -m pytest -q` em Windows/Python 3.14.5 foi iniciada antes das alterações no worktree. Subprocessos posteriores poderiam carregar código da candidata. A execução foi encerrada e substituída por uma cópia isolada do commit da candidata. A matriz do commit original permanece a referência fixa.

Na candidata, os conjuntos dirigidos registraram 24 testes aprovados e 1 ignorado para ToolBroker/regressão multiplataforma e 27 aprovados e 1 ignorado para armazenamento e segurança. A homologação de processos Linux e Windows exige evidência adicional.
