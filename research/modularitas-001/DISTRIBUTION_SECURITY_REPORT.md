# Segurança de distribuição e migração

| Controle | Verificado | Limite |
|---|---|---|
| Origem e integridade | Blobs pinados, hash lock, RECORD wheel e instalação | O wheelhouse reconstruído não é proveniência de fornecedor |
| Cópia de artefato modificada | Digest divergente recusado por pip. Instalação anterior permaneceu íntegra | Controle de integridade com digest esperado confiável, não assinatura |
| Inventário | Arquivos compactados de Core e plugin inspecionados; sem arquivos de contas, bancos ou credenciais no recorte | Scanner automatizado e SBOM assinado ainda pendentes em pipeline |
| Ativação interrompida | 36 casos sintéticos testaram antes/depois de troca, schema/contrato e hash incompatíveis | Não testa falha de energia, serviço real, Windows ou migração SQLite |
| Governação nos adaptadores | Cliente experimental só consulta por Core; callbacks submetem checkpoint ao mesmo Store | SECURITAS e políticas de execução produtiva precisam de nova validação por versão |

Na homologação, rodar SCA em SBOM CycloneDX/SPDX por plataforma e data de base, com dependências de build, opcionais e transitivas separadas. Não houve varredura de vulnerabilidades com feed autorizado nesta sessão. Exigir revisão de licenças e release, teste de downgrade após migração, configuração de privilégio mínimo e validação da assinatura/política do instalador. Transporte não cria tokens nem concede permissões em nome do Core. Remover segredo e caminhos privados do diagnóstico público; equipe local mantém a evidência sensível.

Janela de rollback: se schema incompatível, restaurar backup verificado com escrita suspensa e autorização. Se só binário mudou e o schema segue compatível, voltar ao ponteiro anterior após drenar sessões. O protótipo testa somente o ponteiro em staging. Locks entre deploys, revalidação do conteúdo no mount de execução e fencing entre grupos de workers são pendências explícitas.

## CP-002 · Inventário e feedback ao pipeline

Incluído [SBOM CycloneDX experimental](data/sbom-lab.cdx.json), gerado de evidência instalada em Linux, com três dependências, grafo e hashes. Os hashes dessas dependências identificam somente os arquivos reconstruídos no ambiente. É inventário de laboratório, não SBOM oficial, attestation do fabricante ou resultado de SCA.

## Atualização CP-006

Lock de hash recusou wheel adulterado de mesma versão no pacote offline e no cutover; a nova tentativa após interrupção coleta resíduos sem tocar a release ativa. [M14](data/distribution.json) · [M15](data/cutover.json) · [M22](data/cutover-gc.json)

## Atualização CP-009/CP-010

Com os wheels originais do PyPI (M25): procedência conferida em leitura independente do PyPI, lock fixado com hashes, instalação totalmente offline e seis controles negativos recusados. O ponto fraco medido é o atacante que troca o wheel e reescreve o lock: o pip aceita, e só o inventário independente com os digests do PyPI detecta. Seis dependências (annotated-types, cffi, h11, opentelemetry-api, pycparser, pydantic-core) não têm atestado de publicação. [CP-009](checkpoints/CP-009.md)
