# Portabilidade por evidência

| Ambiente | Resultado real | Pendente |
|---|---|---|
| Debian 13 x86-64, Python 3.12.16 | Wheel instalado em venv limpo; CLI/API, Unicode e SQLite; Node 24.24.0; pacote npm 11.21.3 | MCP SDK exigido, hardware de Windows/macOS e download |
| Linux, Python do sistema 3.13.5 | 16 casos CLI/API/callback a partir da fonte, bibliotecas da distribuição Linux | Instalação limpa usando wheel e compatibilidade SDK |
| Windows/macOS | Fora do ambiente atual | CI segregado, filesystem, encoding, processos, sinais, cancelamento, locks e paths |
| Python 3.11/3.14 | Declarados pelo pacote | Rodar as mesmas provas e wheels nativos das transitivas |
| Docker/Podman e VPS | Runtimes locais não disponíveis / VPS fora do ensaio | Imagem não privilegiada, volumes/SQLite suportados e rollback |
| Navegador | App Node não representa Web | Autenticação, autorização, desconexão e client HTTP com teste real |

Windows 0xC0000005 permanece relato anterior sem homologação na candidata. Os diretórios com espaço e acento foram exercitados em Linux. Operações de SQLite locais não comprovam portabilidade para disco remoto.

## Atualização CP-006

79 testes do Core passam em 3.12, 3.13 e 3.14; 3.11 não coleta por pânico do cryptography nativo; nenhuma API POSIX fora de guarda; Windows e macOS seguem sem execução. [M19](data/surface.json) · [M21](data/interpreters.json)
