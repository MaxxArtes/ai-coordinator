# Registro verificável para importar ao painel

IDs de pesquisa, pendentes de mapeamento para o painel oficial. Não são IDs, contagem, pesos ou novos critérios oficiais. O fechamento depende de importar o painel, mapear evidência por commit e revisar aplicabilidade com o responsável.

| ID de pesquisa | Requisito | Estado / evidência | Gate e risco | Ação |
|---|---|---|---|---|
| MOD-R01 | Core sozinho, administração sem agentes | Validado em Linux (M01/M02). Testes próprios do Core passam em 3.12, 3.13 e 3.14 (M21) | Instalação com wheels originais em todas as plataformas; 3.11 declarado no pyproject mas não coletou neste host (M21) | Aplicar M01 com wheelhouse original e corrigir import de cryptography |
| MOD-R02 | Interfaces opcionais e independentes | CLI/API sem mcp em 3.11–3.13; entry MCP sai com erro tratável (M12). MCP interno real com SDK 2.3.0 (M13). Desktop isola o host em 2 de 45 arquivos (M18) | api.py importa cli.py; cryptography importado no __init__ derruba API/CLI quando o binário nativo falha (M12) | Inverter dependência api→cli e importar cryptography sob demanda |
| MOD-R03 | Contrato e autoridade central | Consulta sem efeito em API/MCP/Node; CLI resume reconcilia e é idempotente na segunda chamada (M20). Mesma tarefa e campos centrais em 4 interfaces (M17) | A abertura do Core espera o escritor: consulta bloqueou 3,1 s atrás de transação (M20). Ferramentas MCP dependem do ambiente (8 de 13) | Separar task.get somente leitura e execution.reconcile; declarar capacidades por describe |
| MOD-R04 | Distribuição Python | Wheel reproduzível com toolchain própria; pacote offline com CPython relocável sem Python do sistema (M14) | Exige setuptools ≥77; zipapp inviável (dados por caminho, extensão nativa); script de console com caminho absoluto | Pacote com runtime embutido e lançador relativo |
| MOD-R05 | Distribuição Node/integrações | Cliente Node e tipos gerados do Core passam no tsc --strict com negativos recusados (M17) | Tipos escritos à mão ficaram incompletos (7 campos) e a união do cliente atual não estreita | Gerar tipos do contrato do Core e tipar cliente por operação |
| MOD-R06 | Versão, esquema e dependências | Manifesto de payload distingue mesma versão com conteúdo diferente e adulteração local (M16); digest de contrato por versão (M16) | RECORD reescrito passa localmente; __version__ igual para builds distintos; user_version sempre 0 (M11) | Manifesto externo assinado e marcador de schema próprio |
| MOD-R07 | Atualização, interrupção e recuperação | Migração real com 31 interrupções sem estado parcial (M11); cutover com releases reais, 21 interrupções e rollback bloqueado por schema (M15); limpeza de resíduos na nova tentativa (M22) | O produto não recusa binário antigo sobre banco migrado (M11) | Gate de schema no ativador e recusa no próprio Core |
| MOD-R08 | Desktop/Web | 84% das linhas do frontend sem Tauri; acesso ao host por uma função com 17 comandos e 1 evento (M18) | Sem build, e2e ou adaptador Web executado; dependências npm não instaladas | Porta de host com implementação Tauri e HTTP |
| MOD-R09 | Portabilidade | Linux com 3.12, 3.13 e 3.14 (M21); varredura sem API POSIX fora de guarda (M19) | Windows e macOS sem execução real; simulação por os.name inválida (M19) | Matriz CI Windows/macOS com os testes M21 |
| MOD-R10 | Segurança da cadeia de pacote | Lock de hash recusou wheel adulterado de mesma versão (M14/M15); verificação de identidade por manifesto (M16) | Sem assinatura, SBOM de fornecedor nem dependências originais baixadas | Gates de pipeline, preservar SECURITAS |

Atualizado no CP-006 (15/12/2026) com M11–M22. O estado informado de 73% não foi recalculado: a contagem oficial depende do painel.

Critérios que dependem de autenticação remota, múltiplos agentes reais, publicação ou infraestrutura externa foram mantidos como pendências de homologação, sem efeito sobre o denominador. Nenhum item foi declarado não aplicável unilateralmente.
