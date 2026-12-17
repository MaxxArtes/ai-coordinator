"""DUET-096 / P-B96: a cerca de orçamento compartilhado registra o consumo real mesmo quando
ele passa do teto, soma custos sem sobra binária e arredonda estimativas para cima."""
import threading
import pytest
from ai_coordinator.synthetic_benchmark import SharedFlightBudgetFence as F, SharedBudgetExceededError as E

def test_estouro_no_commit_fica_registrado():
    f = F(1000, 0.010); r = f.reserve("w1", 100, 0.001)
    with pytest.raises(E):
        f.commit(r, 1500, 0.001)
    assert f.committed_tokens == 1500
    assert getattr(f, "overrun_count", None) == 1

def test_liberar_depois_do_estouro_nao_apaga_o_gasto():
    f = F(1000, 0.010); r = f.reserve("w1", 100, 0.001)
    with pytest.raises(E):
        f.commit(r, 1500, 0.001)
    f.release(r)
    assert f.remaining_tokens == 0
    with pytest.raises(E):
        f.reserve("w2", 1, 0.0)

def test_estouro_de_custo_fica_registrado():
    f = F(1000, 0.010); r = f.reserve("w1", 10, 0.001)
    with pytest.raises(E):
        f.commit(r, 10, 0.025)
    assert f.committed_cost_usd == pytest.approx(0.025)
    assert f.remaining_cost_usd == 0.0

def test_corrida_registra_todo_o_consumo():
    f = F(1000, 0.010); ids = [f.reserve(f"w{i}", 50, 0.0005) for i in range(10)]
    rej = []
    def go(i):
        try:
            f.commit(i, 200, 0.002)
        except E:
            rej.append(i)
    ts = [threading.Thread(target=go, args=(i,)) for i in ids]
    for t in ts: t.start()
    for t in ts: t.join()
    assert f.committed_tokens == 2000 and rej
    assert getattr(f, "overrun_count", None) == len(rej)

@pytest.mark.parametrize("teto,passo,n", [(0.010, 0.001, 10), (0.3, 0.1, 3), (0.07, 0.01, 7)])
def test_soma_de_custos_exata(teto, passo, n):
    f = F(10**9, teto)
    for i in range(n):
        f.reserve(f"w{i}", 1, passo)
    with pytest.raises(E):
        f.reserve("extra", 1, passo)

def test_estimativa_fracionaria_arredonda_para_cima():
    f = F(10, 1.0)
    r = f.reserve("w", 0.99, 0.0)
    assert f.reserved_tokens == 1
    f.release(r)
    with pytest.raises(E):
        f.reserve("w", 10.1, 0.0)

def test_commit_fracionario_arredonda_para_cima():
    f = F(10, 1.0); r = f.reserve("w", 1, 0.0)
    f.commit(r, 0.2, 0.0)
    assert f.committed_tokens == 1

@pytest.mark.parametrize("valor", [float("nan"), float("inf")])
def test_valor_nao_finito_recusado(valor):
    f = F(10, 1.0)
    with pytest.raises((ValueError, OverflowError)):
        f.reserve("w", 1, valor)
    assert f.reserved_tokens == 0 and f.reserved_cost_usd == 0.0

def test_commit_dentro_do_teto_devolve_sobra():
    f = F(1000, 0.010); r = f.reserve("w", 300, 0.003)
    f.commit(r, 200, 0.002)
    assert f.committed_tokens == 200 and f.reserved_tokens == 0
    assert f.remaining_tokens == 800 and f.remaining_cost_usd == pytest.approx(0.008)
    assert getattr(f, "overrun_count", 0) == 0
