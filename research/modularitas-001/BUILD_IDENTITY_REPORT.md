# Identidade de origem, compilação e instalação

M03 construiu e instalou dois artefatos chamados ai_coordinator-0.7.0a2-py3-none-any.whl, com diferença benigna num arquivo exemplo. O entry point expôs a mesma versão. O digest do artefato e o digest do arquivo instalado divergiram. Reinstalar a primeira variante restaurou o digest original. Esse controle valida a necessidade de identidade de build e não confirma os dois ambientes operacionais 0.7.0a3 relatados pela UNIVERSALIS.

| Campo | Autoridade e uso |
|---|---|
| Versão semântica | Distribuição, UX e dependências. Não identifica payload |
| Commit, estado da fonte, materiais | Proveniência emitida no pipeline, associada a artefato e plataforma |
| SHA-256 do artefato | Digest externo assinado/publicado e comparado antes da instalação |
| Build ID e toolchain | Identidade imutável pelo manifesto. Evitar contador local-only sem vínculo com digest |
| Manifests de arquivos | RECORD verificado para os arquivos da distribuição, mais inventário de extensões e scripts conhecidos |
| Schema de dados | Campo de aplicação persistido e validado em migração; PRAGMA schema_version não representa esse contrato |
| Versão de contrato e capacidades | Negociadas por CLI/API/MCP/SDK; capacidades dependem da instalação e sessão |
| Dependências efetivas e plataforma | Registrar nome, versão, origem, hash e tags de compatibilidade |

Fluxo proposto: build gera manifesto determinístico e publica attestation externa vinculada ao hash. A identidade de runtime compara versão do Core carregado, caminho de instalação administrativamente seguro, manifesto e schema. Antes de expor capacidades com efeito, valida compatibilidade e sessão. Evitar colocar no wheel um digest autorreferente do próprio wheel. Vetar artefato desconhecido no gate de ativação, permitindo diagnóstico controlado. [RECORD de pacotes instalados](https://packaging.python.org/en/latest/specifications/recording-installed-packages/).

## CP-002 · Schema identificado na prática

Nos seis ensaios 0.6.1 ↔ 0.7.0a2, a assinatura física de schema foi idêntica, user_version 0, e checkpoint posterior foi legível em ambas. Dois bancos sintéticos distintos também tinham user_version 0. Expor versão persistida e intervalos de compatibilidade declarados pelo Core e tratar assinatura física como diagnóstico adicional. Não promover rollback com migração irreversível tendo apenas esta evidência. [Dados](data/schema.json)

## Atualização CP-006

Manifesto de payload publicado separa MATCH, mesma versão com conteúdo diferente e adulteração local; RECORD reescrito só é detectado contra o manifesto externo, e __version__ não distingue builds. [M16](data/identity.json) · [CP-005](checkpoints/CP-005.md)
