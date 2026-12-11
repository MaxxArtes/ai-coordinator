# Handoff técnico para o agente local

Base: feature/core-evolution-001@7e21606601d5558ee1e8a298ad1fa03090a07475, 0.7.0a1. Tag v0.6.1: 678e0f6dd8f1e8c2aaf3a88210a1f1a02f318f73. Aplicar primeiro a ponte de leitura ao Core por adaptador comum de CLI/MCP. O [plano da 0.7.0-alpha.2](LOCAL_IMPLEMENTATION_PLAN.md) contém a ordem, o gate e o rollback.

A partir deste diretório, com o checkout alpha e dependências locais disponíveis:

    PYTHONPATH=/caminho/alpha/src python3 -m unittest discover -s tests -v
    python3 -m experiments.quick002 --stable /caminho/stable --alpha /caminho/alpha --output /tmp/quick002
    python3 -m experiments.cli_probe --pytest-python /caminho/venv/bin/python
    python3 -m experiments.codex_probe

Runtime do laboratório: Python 3.12.16, cryptography, MCP 1.29.0 e Pydantic 2.x. Testes dirigidos do produto usaram pytest 8.4.2. Conferir o manifesto antes de usar os resultados. Para Windows, definir PYTHONPATH pelo shell e repetir os gates suportados antes do piloto.

[Resultados e gates](EXPERIMENTAL_RESULTS.md) · [Matriz](CAPABILITY_MATRIX.md) · [Segurança](SECURITY_REPORT.md)

    python3 -m experiments.native_control
    python3 -m experiments.verify_results experiments/results/quick002.json

CP-002 recomenda pilotar o batch de leitura com recibos individuais. Reproduza com:

    PYTHONPATH=/caminho/alpha/src python3 -m experiments.mcp_batch_probe

A disciplina de 1 a 8 passos deve permanecer limitada, com falha parcial explícita e sem reexecução automática de passos concluídos. [CP-002](checkpoints/CP-002.md)
