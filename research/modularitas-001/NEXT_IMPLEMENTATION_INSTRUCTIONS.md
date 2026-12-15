# Instruções para o agente local

**Prioridade:** contrato de operação no Core e identidade de build antes de ampliar a distribuição. Importar a versão oficial do painel e a candidata alvo, mapear os IDs sem mudar escopo, comparar builds 0.7.0a3 relatados e registrar a compatibilidade por plataforma. A dimensão permanece pendente de homologação.

## Ordem de entrega

1. **Identidade e diagnóstico.** Em pyproject.toml e pipeline de build (verificar .github/workflows da candidata), registrar commit, toolchain, build, sha256 e schema/contratos. Em src/ai_coordinator/API e CLI, expor a mesma estrutura de identidade sem efeitos. Dependências fixadas por canal e plataforma. Adaptar o verificador M01/M03 para wheels originais e attestation. Aceitação: mesma versão com payload distinto fica identificável em todos os canais, e artefato não verificado não é promovido.
2. **Fachada canônica.** Centralizar dispatch e verificação em um módulo do Core após inspecionar seus pontos reais, reutilizando src/ai_coordinator/api.py, storage.py e o Ledger/Oracle. Mapear cli.py e mcp_server.py sobre a fachada. Preservar empresas/projetos, reservas, recebimento idempotente, revisão humana e fencing. Manter resume legado com comportamento declarado e fornecer operações distintas de consulta e reconciliação. Aceitação: fixtures de [contrato](UNIVERSAL_OPERATION_CONTRACT.md) e regressões em [M02](experiments/consistency.py); cancel/recover ganham testes de ownership e efeito conhecido, com processo autorizado e contido em bancada local.
3. **Empacotamento e cutover.** Validar wheel/sdist + dependências originais em Linux, Windows, macOS e Python suportado. Resolver extra mcp real na versão suportada e rodar lifecycle MCP, capabilities, consulta, checkpoint, timeout/cancelamento e reconexão. Usar [ativação de laboratório](prototypes/activation.py) somente como referência de staging. Tratar migração, backup, compatibilidade, rejeição de artefato divergente e rollback como gates independentes.
4. **Adaptadores.** Em plugins/opencode/package.json, versionar dependência e testar em host suportado. SDK JS/TS consome contrato, com código gerado ou tipos estáveis e testes reais. Em desktop/src e desktop/src-tauri, isolar contrato Tauri e usar portas para API. Web compartilha componentes portáveis; integração remota deve passar por aprovação e autoridade Core. UNIVERSALIS permanece no projeto responsável: handshake, identidade, concessões e limites definidos em interface compatível.
5. **Homologação.** Atualizar [registro de evidências](MODULARITY_CRITERIA_REGISTER.md) com IDs oficiais e anexar logs, manifestos, fixtures Windows/macOS, identidade publicada e teste da candidata. Rodar SECURITAS da versão candidata pelo agente autorizado. O produto não depende de interface gráfica para suas funções administrativas, e cada extra ausente precisa de erro tratável no seu próprio entry point.

**Alternativas descartadas na forma testada:** usar versão semântica como identidade completa, chamar resume por três interfaces esperando efeitos iguais, usar export .ts do OpenCode como SDK universal e promover o protótipo local a transporte Web. Não separar pacote Core/CLI por antecipação sem benefício medido.

**Implantação:** primeiro distribuível offline em staging, depois compatibilidade em sombra, rollout com operadores autorizados e gates do painel. Em falha, drenar sessões, preservar reservas indeterminadas e voltar ao artefato anterior apenas quando schema for compatível. Caso contrário, restaurar backup identificado com escrita suspensa. Não substituir a ponte operacional nem repetir automaticamente uma operação de efeito indeterminado.

## Evidência adicional CP-002

Reutilizar [M07](experiments/mcp_transport.py) apenas como modelo de transporte/contrato. Executar homologação separada com o SDK 2.x do produto e a revisão de protocolo acordada. Registrar as versões de protocolo e do contrato do Core como campos distintos ao descobrir capacidades. Implementar schema de aplicação e lista de compatibilidade; M08 mostra que user_version 0 não identifica formatos. Gerar SBOM a partir do wheelhouse do fornecedor autorizado, usando o inventário experimental como formato de referência.

## Evidência adicional CP-003

Testar reprodução de sdist no pipeline usando o normalizador somente como candidato isolado. Recalcular hashes/attestation após normalização e confirmar que código, licenças, README e fixtures de distribuição final foram mantidos. Adotar processo persistente por evidência de reutilização e orçamento de memória, mantendo wrapper simples para uso episódico. Medir a sessão completa, inclusive inicialização, RSS e encerramento seguro.

## Evidência adicional CP-004 a CP-006 (M11–M22)

Cada ordem abaixo vem de um resultado medido. Não reescrever o Core: as mudanças são locais e preservam a autoridade única do Core, o fencing por revisão e os mecanismos fail-closed.

1. **Consulta separada da reconciliação.** Criar no Core uma abertura de leitura (por exemplo Store.open_readonly) que use SQLite mode=ro e query_only, sem _init_schema, sem criar auth/ e sem trocar journal_mode, e reaproveite Store.task e Store.runs. O [protótipo](prototypes/readonly_query.py) devolveu resultado idêntico ao da API em disco gravável e em montagem somente leitura, e respondeu em ~150 ms enquanto a API esperou 3,1 s atrás de uma transação de escrita (M20). task.get, describe, a ferramenta MCP de consulta e o SDK usam essa abertura. execution.reconcile chama Store.reconcile de forma explícita, com autorização. A CLI resume mantém o comportamento legado (reconcilia; a segunda chamada não altera nada) e passa a anunciar isso. Aceite: M20 sem espera atrás de escritor e sem alteração de conteúdo.
2. **Marcador de schema e recusa de binário antigo.** Gravar uma versão de schema de aplicação (tabela de metadados ou PRAGMA user_version) a cada migração e recusar abrir para escrita quando o banco for mais novo que o binário. Hoje a 0.5.1 grava no banco migrado com saída 0 (M11). Até lá, o gate de schema do ativador ([cutover](prototypes/cutover.py)) é o único bloqueio. Aceite: M11 com downgrade recusado e mensagem tratável.
3. **Imports robustos.** Importar cryptography (manifest_auth) só quando a operação de assinatura for usada e tratar falha de carregamento nativo, não só ImportError: o PanicException do pyo3 derrubou API, CLI e a coleta dos testes em Python 3.11 (M12, M21). Tirar o import de cli.py de dentro de api.py. Aceite: M12 sem pânico e M21 coletando em 3.11 ou o pyproject passando a exigir 3.12.
4. **Dados do pacote por importlib.resources.** data.py copia routes.example.json e COORDINATOR.example.md por caminho de arquivo; isso quebra em zipapp (M14). Aceite: leitura por importlib.resources.files.
5. **Distribuição sem Python do usuário.** Entregar CPython relocável junto (python-build-standalone ou equivalente aprovado), wheel instalado com --no-index --require-hashes e lançador relativo ao próprio diretório (o script de console do pip guarda caminho absoluto e quebrou ao mover, M14). Construir com toolchain própria: setuptools ≥77. Pacote medido: 91 MB, 32 MB em tar.gz. Descartado: zipapp.
6. **Identidade verificável.** Publicar por release um manifesto de payload (sha256 de cada arquivo do wheel, sem RECORD, INSTALLER, REQUESTED, direct_url.json e bytecode), assinado ou atestado fora do pacote. Verificar a instalação contra esse manifesto, não só contra o RECORD: um RECORD reescrito de forma coerente passou na verificação local (M16). Expor na API, CLI e MCP um identity sem efeito com versão, payload, digest de contrato e schema, porque __version__ não distingue builds diferentes de mesma versão.
7. **Contrato e SDK.** Gerar os tipos do SDK a partir do Core (schema JSON ou amostra validada) e tipar o cliente por operação, com sobrecargas como no [cliente v2](prototypes/reader_client.v2.d.mts). Os tipos escritos à mão perderam 7 campos e a união atual não estreita (M17). Declarar em describe as ferramentas MCP condicionadas à ponte (5 de 13). Tratar a CLI como formato próprio: resume acrescenta contextual_insights.
8. **Cutover.** Coletar resíduos de ativações interrompidas sob o lock, antes de instalar ([collect_leftovers](prototypes/cutover.py)); em 14 interrupções a nova tentativa deixou zero resíduos e current íntegro (M22). Manter hash, RECORD, schema e smoke como gates separados e a troca por symlink atômico.
9. **Desktop e Web.** Trocar a função callTauri de App.tsx e o listen de UpdatesSection.tsx por uma porta de host com duas implementações: Tauri e HTTP local autenticado. Os 17 comandos e o evento updater-progress formam a lista da porta (M18). Comandos de terminal e atualizador não vão para a Web sem aprovação; a Web começa por consulta.

## Plano de homologação

1. Bancada separada, sem dados produtivos: build duplo da candidata (alpha.3 quando disponível) no pipeline, conferindo wheel e manifesto de payload idênticos.
2. Rodar M14, M15, M16, M20, M21 e M22 contra a candidata. Rodar M11 com banco copiado do formato anterior.
3. Matriz Windows, macOS e Linux, Python 3.12–3.14, com os testes do Core usados no M21 e o pacote offline do M14.
4. MCP com o SDK 2.x fixado no produto: lifecycle, capacidades, consulta, criação concorrente e reconexão (M13).
5. Wheels originais das dependências baixados pelo pipeline autorizado, com hashes e SBOM do fornecedor.
6. SECURITAS da candidata pelo agente autorizado. Só então atualizar o painel e o registro de critérios.

## Estratégia de rollback

- Antes de ativar: backup online do banco (API de backup do SQLite) identificado com a release e a assinatura de schema.
- Rollback de binário só quando a assinatura de schema atual estiver na lista suportada pela release anterior; o ativador recusa os demais casos (M15).
- Schema incompatível: suspender escrita, restaurar o backup identificado e então ativar a release anterior. O que foi gravado depois do backup se perde (RPO = intervalo desde o backup), por isso o backup é tirado imediatamente antes da migração.
- Interrupção em qualquer passo deixa current na release anterior ou na nova, nunca parcial; a próxima ativação coleta resíduos (M15, M22).
- Não repetir automaticamente operações de efeito indeterminado; reservas abertas ficam para reconciliação explícita.

## Evidência adicional CP-007 (M23)

As ordens 1, 3 e 4 acima já têm uma forma mínima medida: [core_minimal.patch](prototypes/core_minimal.patch), aplicável com `git apply` na raiz do repositório da alpha.2 (89f3b4f). Usar como ponto de partida, não como entrega: revisar, rodar a suíte completa e o SECURITAS da candidata, e combinar Store.open_readonly com o marcador de schema da ordem 2. Aceite: [M23](data/core-patch.json) reproduzido na candidata, com 3.11 coletando ou o pyproject exigindo 3.12, e a suíte completa sem regressão como no [M24](data/full-suite.json).


## Consolidação final · CP-009 e CP-010 (M25–M27)

Novas evidências que mudam as ordens acima:

- **Ordem 2 (schema):** forma mínima pronta em [schema_guard.py](prototypes/schema_guard.py). Usar `PRAGMA application_id` fixo e a época em `PRAGMA user_version`, conferir antes de importar o Core e recusar com código próprio. A gravação da época deve entrar na transação da migração. Aceite: [M26b](data/concurrency-guard.json) reproduzido dentro do Core, com teste de interrupção entre migrar e marcar.
- **Ordem 3 (Python 3.11):** com o wheel original do cryptography o 3.11 funciona sem patch ([M25](data/wheels.json)). O import preguiçoso continua recomendado para a API não carregar CLI e cryptography, mas deixa de ser bloqueio do 3.11.
- **Ordem 5 (distribuição):** usar os locks [lock-core](data/lock-core.txt) e [lock-full](data/lock-full.txt) como modelo: versões fixadas, todos os hashes de plataforma, `--no-index --require-hashes --only-binary=:all:`. Oferecer dois perfis: Core mínimo (4 pacotes, cerca de 31 MB, sem MCP) e completo com MCP (30 pacotes, cerca de 54 MB). Incluir no lock um wheel para cada interpretador suportado: o 3.12 falhou fechado por falta de cp312.
- **Ordem 6 (identidade):** além do manifesto da app, publicar fora do pacote o inventário das dependências com o sha256 do PyPI. O caso adulterado e relockado passou pelo pip e só foi pego por esse inventário independente. Depois da instalação, conferir o RECORD de todas as distribuições, não só a do Core.
- **Consulta (ordem 1):** sob escrita contínua, o somente leitura deu 3 vezes mais vazão com 8 leitores, sem erro nem leitura rasgada ([M26a](data/concurrency-guard.json)).
- **MCP sem cota:** marcar no describe quais ferramentas podem consumir cota. Hoje só `delegate_to_worker` pode; as outras 7 padrão e as 5 da ponte são locais ([M27](data/mcp-quota.json)).

### O que está comprovado e o que ainda exige homologação

| Mecanismo | Comprovado aqui (Linux x86_64, alpha.2) | Exige homologação |
|---|---|---|
| Instalação offline com lock fixado e hashes | Sim, 3.11, 3.12, 3.13 e 3.14, sem rede (M25, M28) | alpha.3; execução em Windows e macOS (wheels já conferidos no M28) |
| Core mínimo sem MCP, agentes ou interface | Sim, CLI new e resume (M25) | alpha.3; Windows e macOS |
| Python embutido relocável | Sim, pasta com espaço, CLI e MCP (M14, M25) | Runtime dedicado menor; assinatura no Windows; notarização no macOS |
| Recusa de dependência adulterada, ausente, incompatível ou sem hash | Sim, 6 controles (M25) | Repetir no pipeline da alpha.3 |
| Verificação independente contra o PyPI | Sim, pega o relock (M25) | Verificação Sigstore criptográfica dos atestados; 6 pacotes sem atestado |
| Identidade de build por manifesto | Sim (M16) | Manifesto assinado da alpha.3 |
| Consulta somente leitura | Sim, 8 leitores sob escrita e 4 leitores durante migração real, zero erros (M20, M26a, M29) | Implementação no Core; disco lento e Windows (bloqueios de arquivo) |
| Guarda de época de schema | Protótipo fora do Core (M26b) | Dentro do Core, na transação de migração, com interrupção |
| Cutover e rollback | Sim, 14 interrupções (M15, M22) | Windows (sem symlink atômico igual) e macOS |
| MCP com SDK 2.x, sem cota | Sim, sem rede (M13, M25, M27) | alpha.3; ponte ativada pela campanha dona |
| Patch mínimo do Core | Sim, suíte completa sem regressão (M23, M24) | Revisão, SECURITAS e aplicação na alpha.3 |
| Desktop reusado na Web | Só análise estática (M18) | Build e e2e |

| Dependências para Windows e macOS | Wheels existem e batem com o PyPI para Windows amd64 e macOS arm64 (M28) | Mac Intel: cryptography 50 não tem wheel; decidir lock por plataforma, fixar 48.0.1 ou retirar o suporte |

O estado informado de 73% não foi recalculado.
