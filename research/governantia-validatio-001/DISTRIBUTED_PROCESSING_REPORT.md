# Processamento distribuído

576 simulações, 32 sementes, 256 tarefas por configuração, mesmos perfis heterogêneos e mesmas falhas pré-amostradas por tarefa e tentativa. Relógio virtual. Ao perder contato, reserva por nove ticks extra antes de confirmação sintética. Em 32 executores, medianas de 240,5 ticks (central), 493,5 (estático) e 209,5 (adaptativo), com 252 conclusões medianas em todos. Um executor teve 5.385 ticks em todas as estratégias. O adaptativo aprende velocidade por conclusões; não recebe autoridade adicional. Zero conclusões duplicadas e zero sobreposição de leases por executor no log local do modelo. Sem despesas de transporte físico, relógio compartilhado e distribuição da chegada à bancada.

REMOTE LAB 001/002 teve 33 hashes internos verificados. O relatório histórico compara execução privilegiada antiga com supervisor limitado e mediador mínimo e documenta testes de CPU/RAM, descendentes, reinício e fencing na bancada. Declarações de bancada são evidência antecedente, não uma reprodução ou aprovação do worker atual. Precisa de identidade remota ligada ao grant, fornecedor de prova de encerramento e smoke/soak com 1→2→4 workers autorizados, preservando isolamento. O Cloud não expôs cgroup v2 montado no caminho consultado. Nenhuma VPS ou máquina local foi acessada.

## Atualização CP-004

DI-02 sob congestionamento teve 1.755, 1.779, 1.827 ticks com 8, 16 e 32 slots adaptativos, respectivamente. Medir joelho de capacidade antes de ampliar slots. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-006

DI-03 reprovou ganho genérico da escolha por velocidade e o limite adaptativo universal. Em 32 slots, a espera interna caiu de 242 para 19 ticks, enquanto espera desde a chegada ao primeiro envio permaneceu 412,75 na mediana. Reconciliar tentativas antes do retry, medir as duas filas e conservar controles. [Evidências](CP006_RESULTS.md)
