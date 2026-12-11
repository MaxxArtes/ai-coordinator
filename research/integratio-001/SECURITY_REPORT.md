# Segurança e limites

| Controle | Evidência | Limite |
|---|---|---|
| Identidade e capability | Token real, PID e tempo de criação associados. Testes de revogação e negação de escopo. | Identidade externa, revogação em voo e fencing ainda pendentes. |
| Fail-closed | Oracle com evidência ausente impede acesso ao Broker. Caminho fora da fixture recusado. | Oracle de laboratório verifica preflight, sem atestar isolamento do SO. |
| Evidência | SQLite do produto persistiu autorização e conclusão; verificador rejeita par cruzado por sessão. | JSONL e SQLite não têm commit atômico entre si. |
| Admissão | Um slot e pressão negativa testados. | Scheduler real e orçamentos por missão entram após validar os contratos. Usar WPS‑02. |
| Cancelamento | Processo filho de fixture reaped; nova sessão confirma leitura. | Descendentes, cancelamento MCP e perda de ACK devem ser verificados no backend real. |
| Caminhos nativos | Driver simulado registra negação da rota conhecida. | T12 real pendente. Não existe evidência de cobertura para agentes reais. |
| SO | A suíte falhou fechado em Linux sem Landlock; bwrap recusado pelo Cloud. | Windows, Linux com backend e executor remoto aguardam execução autorizada. |
| Saída e logs | Argumentos fixos e shell desativado no wrapper; saída e erros originais recuperáveis por ID e hash. | Temporário tem limite de leitura, sem limite de crescimento por quota do SO. |

Nenhum mediador privilegiado foi instalado. Para levar a proposta à bancada, testar o mediador autorizado com identidade de peer, quotas, confirmação de encerramento de descendentes e revisão independente. Reutilizar Admission Controller e Oracle para tempestades de autorização. As falhas de adaptadores exigem diagnóstico e preservação das decisões existentes.
