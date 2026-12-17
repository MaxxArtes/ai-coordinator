"""P-P81 (D81-1, D81-2, D70-3): caminhos relativos do plano e dos passos valem a partir do projeto da tarefa;
a raiz cobre tudo."""
import inspect

import pytest

from ai_coordinator.storage import Store
from ai_coordinator.mission import is_path_allowed, UnauthorizedPathError


def _plan(tid, allowed):
    return {"task_id": tid, "goal": "g", "acceptance_criteria": ["c"], "allowed_paths": allowed,
            "budget": {"max_steps": 50, "max_elapsed_seconds": 3600, "max_uncheckpointed_steps": 50,
                       "max_worker_calls": 50},
            "mandatory_landing_checks": []}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_COORDINATOR_ROLE", raising=False)
    tmp_path = tmp_path.resolve()
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    (proj / "src" / "a.py").write_text("x")
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id").write_text("s")
    s = Store(tmp_path / "root")
    t = s.new(str(proj), "objetivo")
    yield s, t["id"], proj, home, monkeypatch
    s.db.close()


def _blocked(s, tid, path):
    try:
        r = s.record_step(tid, "editar", "", [str(path)])
    except UnauthorizedPathError:
        return True
    return r.get("drift_status") == "blocked"


def test_plano_relativo_vale_a_partir_do_projeto(env):
    s, tid, proj, home, mp = env
    mp.chdir(proj)
    s.set_flight_plan(_plan(tid, ["."]))
    mp.chdir(home)
    assert _blocked(s, tid, home / ".ssh" / "id")


def test_plano_relativo_de_subpasta(env):
    s, tid, proj, home, mp = env
    s.set_flight_plan(_plan(tid, ["src"]))
    mp.chdir(home)
    (home / "src").mkdir()
    assert _blocked(s, tid, home / "src" / "x.py")


def test_passo_relativo_dentro_do_projeto_com_processo_fora(env):
    s, tid, proj, home, mp = env
    s.set_flight_plan(_plan(tid, [str(proj)]))
    mp.chdir(home)
    assert not _blocked(s, tid, "src/a.py")


def test_passo_relativo_que_sai_do_projeto(env):
    s, tid, proj, home, mp = env
    s.set_flight_plan(_plan(tid, [str(proj)]))
    mp.chdir(proj)
    assert _blocked(s, tid, "../home/.ssh/id")


def test_raiz_cobre_tudo(env):
    s, tid, proj, home, mp = env
    s.set_flight_plan(_plan(tid, ["/"]))
    assert not _blocked(s, tid, proj / "src" / "a.py")
    assert is_path_allowed("/", ["/"])
    assert is_path_allowed(str(home / ".ssh" / "id"), ["/"])


def test_prefixo_parecido_continua_fora(tmp_path):
    (tmp_path / "proj").mkdir()
    (tmp_path / "proj2").mkdir()
    assert not is_path_allowed(str(tmp_path / "proj2" / "a"), [str(tmp_path / "proj")])
    assert not is_path_allowed("proj2/a", ["proj"], base=str(tmp_path))
    assert is_path_allowed("proj/a", ["proj"], base=str(tmp_path))


def test_sem_base_mantem_o_comportamento_antigo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "x").mkdir()
    assert is_path_allowed(str(tmp_path / "x" / "f"), ["x"])
    assert not is_path_allowed(str(tmp_path / "y"), ["x"])


def test_reduzir_plano_relativo_nao_pede_token_de_outro_diretorio(env):
    s, tid, proj, home, mp = env
    if "admin_token" not in inspect.signature(s.set_flight_plan).parameters:
        pytest.skip("sem P-F70 nesta arvore")
    from ai_coordinator.dag import UnauthorizedOverrideError
    mp.chdir(proj)
    s.set_flight_plan(_plan(tid, ["src"]))
    mp.chdir(home)
    s.set_flight_plan(_plan(tid, ["src/sub"]))
    s.set_flight_plan(_plan(tid, [str(proj / "src" / "sub" / "x")]))
    with pytest.raises(UnauthorizedOverrideError):
        s.set_flight_plan(_plan(tid, [str(home)]))
