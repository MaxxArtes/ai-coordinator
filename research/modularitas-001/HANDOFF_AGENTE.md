# Reprodução e retomada

Execute no diretório research/modularitas-001. Use checkout 89f3b4f5108ad03862566e50d536d1db8af4aadc da alpha.2 para M01–04, M06, e 678e0f6dd8f1e8c2aaf3a88210a1f1a02f318f73 para baseline M01. Assumir Python 3.12 com pip, setuptools e wheel para build, e Node/npm para os ensaios correspondentes. Os comandos escrevem resultados apenas no destino informado; ambientes rodados em diretórios temporários.

    python3 -m experiments.verify
    python3 -m unittest discover -s tests -v
    python3 -m experiments.package_lab /checkout/alpha2 /checkout/stable > /tmp/mod-package.json
    python3 -m experiments.package_lab /checkout/alpha2 /checkout/stable --dependency-wheelhouse /wheelhouse > /tmp/mod-vendor.json
    python3 -m experiments.consistency /checkout/alpha2 > /tmp/mod-consistency.json
    /usr/bin/python3.13 -m experiments.consistency /checkout/alpha2 > /tmp/mod-consistency313.json
    python3 -m experiments.node_lab /checkout/alpha2 > /tmp/mod-node.json
    python3 -m experiments.activation_lab > /tmp/mod-activation.json
    python3 -m experiments.npm_lab /checkout/alpha2 > /tmp/mod-npm.json

A execução de callbacks usa um substituto de registro MCP. Para homologar um SDK real compatível, substitua o controle negativo por uma campanha stdio separada e preserve os dados anteriores. O wheelhouse alternativo deve conter uma variante compatível de cada dependência transitiva esperada para este laboratório. Os testes atuais excluem credenciais, clientes reais, produção e ponte operacional. Veja [instruções para a implantação futura](NEXT_IMPLEMENTATION_INSTRUCTIONS.md).

## CP-002

    python3 -m experiments.mcp_transport /checkout/alpha2 > /tmp/mod-mcp.json
    python3 -m experiments.schema_lab /checkout/stable /checkout/alpha2 > /tmp/mod-schema.json
    python3 -m experiments.sbom > /tmp/mod-sbom.json

M07 usa MCP 1.29.0 só no adaptador de consulta em laboratório. Ele não é um fallback recomendado para o servidor interno, nem substitui ensaio com SDK 2.x e UNIVERSALIS. M08 verificou schema físico igual nas versões testadas. Implantação ainda requer backup/restore entre esquemas divergentes numa cópia autorizada.

## CP-003

    python3 -m experiments.repro_sdist /checkout/alpha2 > /tmp/mod-sdist.json
    python3 -m experiments.rss_lab /checkout/alpha2 > /tmp/mod-rss.json

O build reproduzível foi validado na projeção de pacote Linux. Para próxima etapa, usar duplo build em checkouts novos do commit integral. Conferir o painel local, duas instalações alpha.3 reportadas e a identidade do artefato de cada canal. Os 82 minutos eram janela desejada; cerca de 21 foram observados neste ciclo. A homologação comercial não foi fechada.

## CP-004 a CP-006

Checkouts: v0.5.1 9346a0c, 0.6.1 678e0f6, alpha.2 89f3b4f. RUNTIME é um CPython relocável com setuptools ≥77 (no laboratório: python-build-standalone 3.14.5). M13 e M20 usam um Python com mcp 2.x e pytest presentes (no laboratório: python3.13). Tudo roda em diretórios temporários e escreve só na saída indicada.

    python3 -m experiments.migration_lab /checkout/v051 /checkout/stable /checkout/alpha2 > /tmp/mod-migration.json
    python3 -m experiments.independence_lab /checkout/alpha2 > /tmp/mod-independence.json
    python3.13 -m experiments.mcp_internal_lab /checkout/alpha2 > /tmp/mod-mcp2.json
    python3 -m experiments.distribution_lab /checkout/alpha2 $RUNTIME > /tmp/mod-distribution.json
    python3 -m experiments.cutover_lab /checkout/v051 /checkout/stable /checkout/alpha2 $RUNTIME > /tmp/mod-cutover.json
    python3 -m experiments.identity_lab /checkout/alpha2 /checkout/stable $RUNTIME > /tmp/mod-identity.json
    python3 -m experiments.contract_lab /checkout/alpha2 > /tmp/mod-contract.json
    python3 -m experiments.surface_lab /checkout/alpha2 > /tmp/mod-surface.json
    python3 -m experiments.query_lab /checkout/alpha2 python3.13 > /tmp/mod-query.json
    python3 -m experiments.interpreter_lab /checkout/alpha2 $RUNTIME/bin/python3 > /tmp/mod-interpreters.json
    python3 -m experiments.cutover_gc_lab /checkout/stable /checkout/alpha2 $RUNTIME > /tmp/mod-gc.json

distribution_lab precisa de unshare para ocultar os Pythons do sistema; query_lab usa unshare para a montagem somente leitura. contract_lab precisa de tsc e node. A alpha.3 não estava disponível: nenhum resultado aqui homologa a alpha.3. A ordem de implementação está em [instruções](NEXT_IMPLEMENTATION_INSTRUCTIONS.md#evidência-adicional-cp-004-a-cp-006-m11m22).

## CP-007

    python3 -m experiments.patch_lab /checkout/alpha2 $RUNTIME/bin/python3 /tmp/core_minimal.patch > /tmp/mod-patch.json

Copia a alpha.2 para diretório temporário, aplica o patch e mede original × patch. O checkout informado não é alterado.

## CP-008

    git -C /checkout/alpha2 worktree add --detach /tmp/alpha2-patched 89f3b4f
    git -C /tmp/alpha2-patched apply $PWD/prototypes/core_minimal.patch
    (cd /tmp/alpha2-patched && AI_COORDINATOR_HOME=$(mktemp -d) PYTHONPATH=src python3.13 -m pytest -q -p no:cacheprovider tests)
    python3.13 -m experiments.mcp_internal_lab /tmp/alpha2-patched > /tmp/mod-mcp2-patched.json

Rodar a partir de checkout git (o preflight do piloto lê git rev-parse HEAD) e sem rede: alguns testes tentam openrouter.ai.


CP-009 e CP-010 (wheels originais baixados com autorização; repetir o download só com aprovação):

    for v in 3.11 3.13 3.14; do python3 -m pip download --only-binary=:all: --python-version $v --implementation cp \
      --platform manylinux_2_34_x86_64 --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 \
      -d /tmp/m25/dl${v/./} "mcp==2.3.0" "cryptography==50.0.1"; done
    python3 -m experiments.wheels_lab /tmp/m25 /checkout/alpha2 > /tmp/wheels.json
    python3 -m experiments.concurrency_guard_lab /checkout/alpha2 /checkout/v051 $(mktemp -d) > /tmp/concurrency-guard.json
    python3 -m experiments.mcp_quota_lab /tmp/m25/runs/full_py313/bin/python /checkout/alpha2 $(mktemp -d) > /tmp/mcp-quota.json

Toda instalação do M25 roda em `unshare -rn` (sem rede). O M27 não chama delegate_to_worker.
    python3 -m experiments.platform_lab /tmp/m25 > /tmp/platforms.json   # requer dl312, win313, macarm313, macx86313 baixados
    python3 -m experiments.migration_readers_lab /checkout/alpha2 /checkout/v051 > /tmp/migration-readers.json
