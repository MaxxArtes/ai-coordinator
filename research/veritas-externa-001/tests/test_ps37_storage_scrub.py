"""P-S37: o armazenamento limpa credenciais comuns em objetivos e checkpoints, mantém o snapshot JSON válido
e não apaga chamadas de código. PYTHONPATH=<arvore com P-S37>/src. Valores falsos, só no formato."""
import json, os, random, string, tempfile
import pytest
FAKE = {"github_pat": "ghp_" + "Z" * 36, "google_api": "AIza" + "Q" * 35, "gitlab_pat": "glpat-" + "x" * 20,
        "password_kv": "password=Hunter2Senha", "bearer": "Bearer eyJhbGciOiJIUzI1NiJ9.e30.abc123def456",
        "uri_userpass": "postgres://admin:S3nhaBanco@db.interno:5432/app", "aws_akid": "AKIA" + "ABCDEFGHIJKLMNOP",
        "env_prefixed": "DB_PASSWORD=pwFAKE1234", "quoted": 'token="tokFAKE9876"'}
SECRET = {"github_pat": FAKE["github_pat"], "google_api": FAKE["google_api"], "gitlab_pat": FAKE["gitlab_pat"],
          "password_kv": "Hunter2Senha", "bearer": "abc123def456", "uri_userpass": "S3nhaBanco", "aws_akid": FAKE["aws_akid"],
          "env_prefixed": "pwFAKE1234", "quoted": "tokFAKE9876"}

@pytest.fixture()
def coord(monkeypatch):
    monkeypatch.setenv("AI_COORDINATOR_HOME", tempfile.mkdtemp())
    from ai_coordinator.api import Coordinator
    with Coordinator() as c:
        yield c

@pytest.mark.parametrize("kind", sorted(FAKE))
def test_secret_not_stored_raw(coord, kind):
    proj = tempfile.mkdtemp(); v = FAKE[kind]
    t = coord.new_task(proj, f"configurar acesso com {v}")
    coord.checkpoint(t["id"], t["revision"], {"summary": f"usei {v}", "decisions": [f"guardar {v}"]})
    goal, snap = coord.store.db.execute("SELECT goal, snapshot FROM tasks WHERE id=?", (t["id"],)).fetchone()
    assert SECRET[kind] not in goal and SECRET[kind] not in snap
    json.loads(snap)

def test_legacy_sk_marker_unchanged():
    from ai_coordinator.storage import scrub
    assert scrub("chave sk-" + "a" * 24) == "chave [REDACTED_SECRET]"

def test_code_call_kept():
    from ai_coordinator.storage import scrub
    for line in ("token = self.token_manager.verify_token(token_str, caller_pid=caller_pid)",
                 "api_key = load_key2(path)", 'token=os.environ.get("X")'):
        assert scrub(line) == line

def test_snapshot_json_stays_valid_fuzz():
    from ai_coordinator.storage import scrub
    rnd = random.Random(37); alphabet = string.ascii_letters + string.digits + " =:'\"\\/@._-"
    keys = ["password", "token", "api_key", "senha", "DB_PASSWORD", "Bearer", "://u:", "ghp_", "AKIA"]
    for _ in range(3000):
        s = "".join(rnd.choice(keys) if rnd.random() < 0.15 else rnd.choice(alphabet) for _ in range(rnd.randint(5, 80)))
        json.loads(scrub(json.dumps({"summary": s, "decisions": [s]}, ensure_ascii=False)))

def test_prose_kept_and_colon_secret_redacted():
    from ai_coordinator.storage import scrub
    for line in ("corrigir token: expirado no login", "senha: trocar depois do deploy", "pwd: /home/maxx/proj"):
        assert scrub(line) == line
    assert "s3cr3tFAKE1" not in scrub("PASSWORD: s3cr3tFAKE1")
    assert "correcthorse" not in scrub("password=correcthorsebattery")
