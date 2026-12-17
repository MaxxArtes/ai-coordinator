"""P-A18.1 (DUET-038): sob sobrecarga, leves que esperam mais que o limiar não podem tomar a reserva da pesada.
PYTHONPATH=<arvore com A-adaptive + P-A18 + P-A18.1>/src. Mesmo laço de tempo discreto dos testes do módulo."""
from ai_coordinator.adaptive_dispatch import Task, make_dispatcher

def stream(heavy_arrival, reserve_after=1000, light_dl=300):
    """cap 2, 3 vagas; uma leve (3 ticks) por tick desde 0, acima da vazão (0,67/tick): a fila de leves cresce.
    A pesada (peso 2) chega em heavy_arrival. Devolve (tick de início, carga no início, reservas em leves)."""
    d = make_dispatcher("gov_rec", cpu_capacity=2, reserve_after=reserve_after)
    heavy = Task(0, "h", heavy_arrival, heavy_arrival + 5000, 80)
    queue, running, nid, light_ids = [], [], 1, set()
    for now in range(heavy_arrival + 3000):  # o limite esperado é chegada + 1003; 3000 basta e mantém o teste rápido
        if now == heavy_arrival:
            queue.append(heavy)
        queue.append(Task(nid, "p", now, now + light_dl, 3)); light_ids.add(nid); nid += 1
        running = [(tid, end, w) for tid, end, w in running if end > now]
        while len(running) < 3:
            load = sum(w for _, _, w in running)
            p = d.pick_local(queue, now, load)
            if p is None:
                break
            queue.remove(p)
            if p.id == 0:
                return now, load, sum(1 for e in d.events if e[0] == "reserve" and e[1] in light_ids)
            running.append((p.id, now + 3, d.weight(p)))
    return None, None, sum(1 for e in d.events if e[0] == "reserve" and e[1] in light_ids)

def test_heavy_arriving_after_backlog_is_bounded():
    for arrival in (2000, 5000):  # com P-A18 sem o ajuste, a de 5000 espera as leves mais velhas que ela
        start, load, _ = stream(arrival)
        assert start is not None and start - arrival <= 1000 + 3, (arrival, start)
        assert load == 0

def test_light_tasks_never_reserve():
    _, _, light_reserves = stream(5000)
    assert light_reserves == 0

def test_heavy_from_start_still_bounded():
    start, load, _ = stream(0)
    assert start is not None and start <= 1000 + 3 and load == 0
