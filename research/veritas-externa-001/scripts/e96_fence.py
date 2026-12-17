"""DUET-096: SharedFlightBudgetFence (synthetic_benchmark.py). Uso: python3 -I -B e96_fence.py <arvore> <rotulo> <saida.jsonl>
Só contas em memória; nenhum provedor chamado."""
import sys, os, json, threading
tree, rot, out = sys.argv[1:4]
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.synthetic_benchmark import SharedFlightBudgetFence as F, SharedBudgetExceededError as E
L = []
def reg(caso, **k): L.append({"arvore": rot, "caso": caso, **k})

# R1: consumo real acima da reserva; o commit recusa e a liberação apaga o gasto
f = F(1000, 0.010); r = f.reserve("w1", 100, 0.001); real = 1500
try:
    f.commit(r, real, 0.001); erro = None
except E as e: erro = "SharedBudgetExceededError"
f.release(r)
sobra = f.remaining_tokens
try:  # outro worker tenta o orçamento inteiro
    r2 = f.reserve("w2", 1000, 0.009); f.commit(r2, 1000, 0.009); segundo = "aceito"; real += 1000
except E:
    segundo = "recusado"
reg("R1_estouro_some_na_liberacao", erro_no_commit=erro, consumo_real=real, registrado=f.committed_tokens,
    sobra_apos_liberar_reportada=sobra, segundo_worker=segundo, limite=1000)

# R2: corrida do test_12 da suíte: 10 workers reservam 50 e consomem 200 cada
f = F(1000, 0.010); ids = [f.reserve(f"w{i}", 50, 0.0005) for i in range(10)]
rej = []
def go(i):
    try: f.commit(i, 200, 0.002)
    except E: rej.append(i)
ts = [threading.Thread(target=go, args=(i,)) for i in ids]; [t.start() for t in ts]; [t.join() for t in ts]
for i in rej: f.release(i)
reg("R2_corrida_consumo_real_2000", consumo_real=2000, registrado=f.committed_tokens, rejeitados=len(rej),
    custo_real=0.02, custo_registrado=round(f.committed_cost_usd, 6))

# R3: arredondamento binário no custo: 10 reservas de 0,001 num teto de 0,010 (exemplo da documentação)
for teto, passo, n in ((0.010, 0.001, 10), (0.3, 0.1, 3), (1.0, 0.1, 10)):
    f = F(10**9, teto); ok = 0
    for i in range(n):
        try: f.reserve(f"w{i}", 1, passo); ok += 1
        except E: pass
    reg("R3_soma_de_custos", teto=teto, passo=passo, pedidos=n, aceitos=ok)

# R4: estimativas fracionárias ou não numéricas
f = F(10, 1.0)
casos = {}
for nome, tok in (("0.99", 0.99), ("10.9", 10.9), ("True", True), ("'5'", "5")):
    try:
        r = f.reserve("w", tok, 0.0); casos[nome] = f.reserved_tokens; f.release(r)
    except Exception as e: casos[nome] = type(e).__name__
reg("R4_estimativa_truncada", reservado_por_entrada=casos)
with open(out, "a") as fh:
    for l in L: fh.write(json.dumps(l, ensure_ascii=False) + "\n")
print(json.dumps(L, ensure_ascii=False))
