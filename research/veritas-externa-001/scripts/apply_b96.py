"""Aplica P-B96 (SharedFlightBudgetFence) numa árvore. Uso: python3 -I -B apply_b96.py <arvore>"""
import sys
from pathlib import Path
t = Path(sys.argv[1])
p = t / "src" / "ai_coordinator" / "synthetic_benchmark.py"
s = p.read_text(encoding="utf-8")
ini = s.index("    def __init__(self, max_tokens: int, max_cost_usd: float):\n")
fim = s.index("class SyntheticBenchmarkRunner:")
assert s.count("    def __init__(self, max_tokens: int, max_cost_usd: float):\n") == 1
NOVO = '''    # Custos guardados em nanodólares inteiros: somas exatas, sem sobra binária.
    _NANO = 1_000_000_000

    @classmethod
    def _to_nano(cls, value: float) -> int:
        v = float(value)
        if not math.isfinite(v):
            raise ValueError("custo deve ser um número finito")
        return max(0, int(round(v * cls._NANO)))

    @staticmethod
    def _to_tokens(value: Any) -> int:
        v = float(value)
        if not math.isfinite(v):
            raise ValueError("tokens devem ser um número finito")
        # Arredonda para cima: uma estimativa de 0,9 token ainda consome 1.
        return max(0, int(math.ceil(v)))

    def __init__(self, max_tokens: int, max_cost_usd: float):
        self.max_tokens = max(0, int(max_tokens))
        self.max_cost_usd = max(0.0, float(max_cost_usd))
        self._max_cost_nano = self._to_nano(self.max_cost_usd)
        self._lock = threading.Lock()
        self._reserved_tokens = 0
        self._reserved_nano = 0
        self._committed_tokens = 0
        self._committed_nano = 0
        self._active_reservations: Dict[str, Tuple[int, int]] = {}
        self._rejected_requests: int = 0
        self._approved_requests: int = 0
        self._overrun_commits: int = 0

    @property
    def remaining_tokens(self) -> int:
        with self._lock:
            return max(0, self.max_tokens - (self._reserved_tokens + self._committed_tokens))

    @property
    def remaining_cost_usd(self) -> float:
        with self._lock:
            return max(0, self._max_cost_nano - (self._reserved_nano + self._committed_nano)) / self._NANO

    @property
    def approved_count(self) -> int:
        with self._lock:
            return self._approved_requests

    @property
    def rejected_count(self) -> int:
        with self._lock:
            return self._rejected_requests

    @property
    def overrun_count(self) -> int:
        """Commits cujo consumo real passou do teto (registrados mesmo assim)."""
        with self._lock:
            return self._overrun_commits

    @property
    def committed_tokens(self) -> int:
        with self._lock:
            return self._committed_tokens

    @property
    def committed_cost_usd(self) -> float:
        with self._lock:
            return self._committed_nano / self._NANO

    @property
    def reserved_tokens(self) -> int:
        with self._lock:
            return self._reserved_tokens

    @property
    def reserved_cost_usd(self) -> float:
        with self._lock:
            return self._reserved_nano / self._NANO

    def reserve(self, worker_id: str, estimated_tokens: int, estimated_cost_usd: float) -> str:
        """Attempt to atomically reserve budget BEFORE consumption.

        Raises SharedBudgetExceededError if the requested reservation would exceed shared limits.
        Returns a unique reservation_id on success.
        """
        req_tok = self._to_tokens(estimated_tokens)
        req_nano = self._to_nano(estimated_cost_usd)

        with self._lock:
            projected_tokens = self._reserved_tokens + self._committed_tokens + req_tok
            projected_nano = self._reserved_nano + self._committed_nano + req_nano

            if projected_tokens > self.max_tokens or projected_nano > self._max_cost_nano:
                self._rejected_requests += 1
                raise SharedBudgetExceededError(
                    f"Reserva de orçamento rejeitada para worker '{worker_id}' antes do consumo: "
                    f"tokens {projected_tokens}/{self.max_tokens}, custo ${projected_nano / self._NANO:.4f}/${self.max_cost_usd:.4f}"
                )

            reservation_id = f"res_{worker_id}_{uuid.uuid4().hex[:8]}"
            self._reserved_tokens += req_tok
            self._reserved_nano += req_nano
            self._active_reservations[reservation_id] = (req_tok, req_nano)
            self._approved_requests += 1
            return reservation_id

    def commit(self, reservation_id: str, actual_tokens: int, actual_cost_usd: float) -> None:
        """Commit actual consumption for an approved reservation and release any unused reserve.

        O consumo informado já aconteceu, então ele é SEMPRE registrado. Se passar do teto
        compartilhado, o registro é feito, o estouro é contado em ``overrun_count`` e
        SharedBudgetExceededError é levantado para o chamador parar.
        Raises KeyError if the reservation_id is unknown or already finalized.

        NOTE ON PREVENTIVE CONTROL:
        This post-consumption check does not substitute preventive pre-reservation.
        Production workers must always pre-allocate headroom with reserve() prior to invoking services.
        """
        act_tok = self._to_tokens(actual_tokens)
        act_nano = self._to_nano(actual_cost_usd)

        with self._lock:
            if reservation_id not in self._active_reservations:
                raise KeyError(f"Reserva desconhecida, expirada ou já confirmada: '{reservation_id}'")

            res_tok, res_nano = self._active_reservations.pop(reservation_id)
            self._reserved_tokens = max(0, self._reserved_tokens - res_tok)
            self._reserved_nano = max(0, self._reserved_nano - res_nano)
            self._committed_tokens += act_tok
            self._committed_nano += act_nano

            projected_tokens = self._committed_tokens + self._reserved_tokens
            projected_nano = self._committed_nano + self._reserved_nano
            if projected_tokens > self.max_tokens or projected_nano > self._max_cost_nano:
                self._rejected_requests += 1
                self._overrun_commits += 1
                raise SharedBudgetExceededError(
                    f"Consumo efetivo no commit excedeu o orçamento compartilhado para '{reservation_id}' "
                    f"(registrado mesmo assim): tokens {projected_tokens}/{self.max_tokens}, "
                    f"custo ${projected_nano / self._NANO:.4f}/${self.max_cost_usd:.4f} "
                    f"(reserva: {res_tok} tok, ${res_nano / self._NANO:.4f}; efetivo: {act_tok} tok, ${act_nano / self._NANO:.4f})"
                )

    def release(self, reservation_id: str) -> None:
        """Release an unused reservation (e.g. on worker failure or cancellation)."""
        with self._lock:
            if reservation_id not in self._active_reservations:
                return
            res_tok, res_nano = self._active_reservations.pop(reservation_id)
            self._reserved_tokens = max(0, self._reserved_tokens - res_tok)
            self._reserved_nano = max(0, self._reserved_nano - res_nano)


'''
p.write_text(s[:ini] + NOVO + s[fim:], encoding="utf-8")

# Testes existentes que exigiam esconder o estouro: passam a exigir o registro.
tp = t / "tests" / "test_phase4c_stress_and_concurrency.py"
if tp.exists():
    ts = tp.read_text(encoding="utf-8")
    trocas = [
("""        # Ensure committed state was not breached and rejected count incremented
        self.assertEqual(fence.committed_tokens, 0)
        self.assertEqual(fence.rejected_count, 1)

        # Worker attempts to commit with cost exceeding max_cost_usd (0.010)
        with self.assertRaises(SharedBudgetExceededError):
            fence.commit(res_id, actual_tokens=100, actual_cost_usd=0.025)
        self.assertEqual(fence.committed_cost_usd, 0.0)
        self.assertEqual(fence.rejected_count, 2)

        # Compliant commit succeeds
        fence.commit(res_id, actual_tokens=200, actual_cost_usd=0.0020)
        self.assertEqual(fence.committed_tokens, 200)
        self.assertEqual(fence.committed_cost_usd, 0.0020)
        self.assertEqual(fence.reserved_tokens, 0)
        self.assertEqual(fence.remaining_tokens, 800)
""", """        # P-B96: o consumo real ja aconteceu e fica registrado; o estouro e contado e a reserva encerrada
        self.assertEqual(fence.committed_tokens, 1500)
        self.assertEqual(fence.rejected_count, 1)
        self.assertEqual(fence.overrun_count, 1)
        self.assertEqual(fence.remaining_tokens, 0)
        with self.assertRaises(KeyError):
            fence.commit(res_id, actual_tokens=200, actual_cost_usd=0.0020)

        # Estouro de custo tambem fica registrado
        fence2 = SharedFlightBudgetFence(max_tokens=1000, max_cost_usd=0.010)
        res2 = fence2.reserve("worker_2", estimated_tokens=100, estimated_cost_usd=0.0010)
        with self.assertRaises(SharedBudgetExceededError):
            fence2.commit(res2, actual_tokens=100, actual_cost_usd=0.025)
        self.assertEqual(fence2.committed_cost_usd, 0.025)
        self.assertEqual(fence2.remaining_cost_usd, 0.0)

        # Commit dentro do teto continua normal
        fence3 = SharedFlightBudgetFence(max_tokens=1000, max_cost_usd=0.010)
        res3 = fence3.reserve("worker_3", estimated_tokens=100, estimated_cost_usd=0.0010)
        fence3.commit(res3, actual_tokens=200, actual_cost_usd=0.0020)
        self.assertEqual(fence3.committed_tokens, 200)
        self.assertEqual(fence3.committed_cost_usd, 0.0020)
        self.assertEqual(fence3.reserved_tokens, 0)
        self.assertEqual(fence3.remaining_tokens, 800)
"""),
("""        # Total committed tokens must strictly be <= 1000 and total committed cost <= 0.010
        self.assertLessEqual(fence.committed_tokens, 1000)
        self.assertLessEqual(fence.committed_cost_usd, 0.010)
""", """        # P-B96: todo consumo real fica registrado (10 x 200); os que passaram do teto sao sinalizados
        self.assertEqual(fence.committed_tokens, 2000)
        self.assertAlmostEqual(fence.committed_cost_usd, 0.020)
        self.assertEqual(fence.overrun_count, len(rejected_workers))
        self.assertEqual(fence.remaining_tokens, 0)
"""),
    ]
    for old, new in trocas:
        assert ts.count(old) == 1, old[:60]
        ts = ts.replace(old, new)
    tp.write_text(ts, encoding="utf-8")
print("P-B96 aplicado em", sys.argv[1])
