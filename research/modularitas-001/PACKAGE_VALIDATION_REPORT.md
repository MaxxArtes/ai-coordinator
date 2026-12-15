# Empacotamento e instalação

M01 usou Python 3.12.16 em ambiente virtual sem dependências herdadas, índice desativado e lock SHA-256 local. A primeira tentativa de reconstruir dependências parou ao encontrar um launcher de cffi fora da árvore. O script passou a ignorar unicamente esse launcher regenerado por pip a partir de entry_points. Cada entrada copiada do ambiente foi verificada contra RECORD. O wheelhouse de laboratório não comprova identidade de wheels originais e não é candidato de distribuição.

| Ensaio | Resultado |
|---|---|
| Instalação mínima real | 0.6.1 e alpha.2; pip check sem requisitos quebrados |
| Integridade instalada alpha.2 | 58 arquivos verificáveis pelo RECORD; 120 de cryptography, 32 de cffi e 13 de pycparser |
| Atualização e downgrade | 0.6.1 → 0.7.0a2 → 0.6.1, tarefa, Unicode e revisão preservados |
| Desinstalação e reinstalação | Launcher removido, SQLite mantido, tarefa reaberta na alpha.2 |
| Wheel direto vs via sdist | 328.524 bytes; mesmos bytes e SHA-256 37a7ad4d… |
| Dois sdists de fontes copiadas | Conteúdo de arquivos igual; hashes de arquivo diferentes na medição |
| Extra MCP | Solicitação de extra falhou offline; Core existente permaneceu disponível |
| Candidato com SHA diferente do lock | pip rejeitou antes da troca; instalação anterior verificou |
| npm | Duas cópias idênticas, 6.725 bytes, sete arquivos; dependência ausente no cache bloqueou instalação |

Durações de instalação local na campanha entre aproximadamente 0,45 e 0,70 s. CLI --version teve nove amostras; valores brutos e distribuição em [package.json](data/package.json). Sem medição de download, RSS ou atualização de produção. Publicação PyPI/npm não foi acionada. Proposta de homologação com wheelhouse original, travas por plataforma, metadados e licenças, sdist normalizado e verificação de assinatura antes de ativar. [Pip offline](https://pip.pypa.io/en/stable/user_guide/) · [Pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/).

## CP-003 · Normalização do sdist experimental

M09 preservou 59 digests internos e reproduziu o mesmo wheel em duas versões do sdist normalizado. Os sdists brutos diferiram entre si. A normalização fixa metadados, ordem e gzip, com perda intencional de timestamps/usuários da cópia provisória. Aplicar em pipeline apenas após testar o source tree completo, assinatura do artefato final e consumidores oficiais. [Prova](data/sdist-normalization.json)

## Atualização CP-006

Wheel reproduzível com CPython 3.14.5 relocável e setuptools 80.10.2; pacote autocontido funcionou movido e sem Python do sistema; zipapp descartado. [M14](data/distribution.json) · [CP-004](checkpoints/CP-004.md)
