# CP-005 · Protocolo (M16–M19)

Base CP-004 d34254c. Fontes inalteradas: v0.5.1 (9346a0c), 0.6.1 (678e0f6), alpha.2 (89f3b4f). Alpha.3 continua indisponível.

- M16. Identidade de build. Manifesto de payload (sha256 de cada arquivo do wheel, sem RECORD, INSTALLER, REQUESTED, direct_url.json e bytecode) comparado com wheel limpo, wheel vindo do sdist, wheel benigno de mesma versão, instalações em Python 3.14 e 3.13, instalação após compileall, arquivo alterado e RECORD reescrito de forma coerente. Contrato canônico por digest das superfícies CLI, MCP e API em 0.6.1 e alpha.2. Aceite: veredito distinto para mesma versão com payload diferente; adulteração local detectada.
- M17. Contrato entre interfaces. A mesma tarefa lida por CLI, API, MCP (SDK 2.3.0) e cliente Node; comparação de chaves e campos centrais. Tipos TypeScript checados com tsc 6.0.2 --strict: tipos escritos à mão (v1), tipos gerados de uma resposta do Core e tipagem do cliente discriminada por operação (v2). Controles negativos: falta de revision e operação de efeito no SDK de leitura.
- M18. Reuso Desktop → Web. Varredura estática de desktop/src: arquivos de produção que importam @tauri-apps, comandos do host chamados, eventos e imports exclusivos de Node.
- M19. Portabilidade. Varredura AST de src/ e desktop/ para módulos e chamadas só POSIX ou só Windows, sinais, caminhos e executáveis literais, com verificação de guarda por plataforma. Sonda de import com módulos POSIX bloqueados e com os.name simulado como nt.

Sem rede, sem registros de pacotes, sem instalar dependências do projeto, sem credenciais. Tudo em diretórios temporários.
