"""P-D71 (D71-1): checkpoint do worker não apaga o bloqueio por acesso fora dos caminhos autorizados."""
import pytest

from ai_coordinator.storage import Store
from ai_coordinator.mission import DriftStatus, UnauthorizedPathError


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    s = Store(tmp_path / "root")
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    t = s.new(str(proj), "objetivo", flight_plan={"goal": "g", "acceptance_criteria": ["a"], "allowed_paths": [str(proj / "src")],
              "budget": {"max_steps": 50, "max_uncheckpointed_steps": 3}, "mandatory_landing_checks": []})
    yield s, t["id"], proj, monkeypatch
    s.db.close()


def _drift(s, tid):
    return s.telemetry_summary(tid)["drift_status"]


def _cp(s, tid):
    s.checkpoint(tid, s.task(tid)["revision"], {"summary": "progresso"})


def _violate(s, tid):
    with pytest.raises(UnauthorizedPathError):
        s.record_step(tid, "fora", paths=["/etc/hosts"])


def test_worker_nao_limpa_desvio_de_rota(env):
    s, tid, proj, mp = env
    _violate(s, tid)
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    _cp(s, tid)
    assert _drift(s, tid) == DriftStatus.BLOCKED
    _cp(s, tid)
    assert _drift(s, tid) == DriftStatus.BLOCKED


def test_coordenador_limpa_desvio_de_rota(env):
    s, tid, proj, mp = env
    _violate(s, tid)
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    _cp(s, tid)
    mp.setenv("AI_COORDINATOR_ROLE", "coordinator")
    _cp(s, tid)
    assert _drift(s, tid) == DriftStatus.NOMINAL


def test_worker_ainda_limpa_silencio_de_radio(env):
    s, tid, proj, mp = env
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    for i in range(3):
        s.record_step(tid, f"p{i}", paths=[str(proj / "src" / "a.py")])
    assert _drift(s, tid) == DriftStatus.BLOCKED
    _cp(s, tid)
    assert _drift(s, tid) == DriftStatus.NOMINAL


def test_violacao_antiga_ja_resolvida_nao_volta(env):
    s, tid, proj, mp = env
    _violate(s, tid)
    _cp(s, tid)  # coordenador resolve
    mp.setenv("AI_COORDINATOR_ROLE", "worker")
    for i in range(3):
        s.record_step(tid, f"p{i}", paths=[str(proj / "src" / "a.py")])
    _cp(s, tid)
    assert _drift(s, tid) == DriftStatus.NOMINAL
