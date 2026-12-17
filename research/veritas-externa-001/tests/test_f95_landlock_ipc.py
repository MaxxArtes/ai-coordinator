"""DUET-095 / P-F95: o worker isolado pelo Landlock não pode criar nós especiais fora
da sandbox, sinalizar processos de fora nem usar sockets abstratos de fora; e o texto
do prompt não abre leitura de pastas. Segredos e caminhos são inventados."""
import inspect, json, os, socket, subprocess, sys, threading
from pathlib import Path
import pytest
from ai_coordinator import fs_sandbox as fs
from ai_coordinator import cli

L = fs.LinuxLandlockController
NODES = ("MAKE_SOCK", "MAKE_FIFO", "MAKE_CHAR", "MAKE_BLOCK")

def _abi():
    if not L.is_available():
        return 0
    import ctypes
    return ctypes.CDLL(None, use_errno=True).syscall(444, None, 0, 1)

ABI = _abi()
precisa_landlock = pytest.mark.skipif(ABI < 1, reason="kernel sem Landlock")
precisa_abi6 = pytest.mark.skipif(ABI < 6, reason="kernel sem escopos IPC do Landlock")

def _policy(abi):
    f = getattr(fs, "landlock_ruleset_policy", None)
    assert f is not None, "landlock_ruleset_policy ausente"
    return f(abi)

def _bit(nome):
    return getattr(fs, "LANDLOCK_ACCESS_FS_" + nome)

def test_politica_trata_todos_os_nos_especiais():
    handled, na_sandbox, _ = _policy(1)
    for n in NODES:
        assert handled & _bit(n), n
    assert na_sandbox & _bit("MAKE_SOCK") and na_sandbox & _bit("MAKE_FIFO")
    assert not na_sandbox & _bit("MAKE_CHAR") and not na_sandbox & _bit("MAKE_BLOCK")

def test_politica_refer_a_partir_da_abi2():
    assert not _policy(1)[0] & _bit("REFER")
    assert _policy(2)[0] & _bit("REFER") and _policy(2)[1] & _bit("REFER")

def test_politica_escopos_a_partir_da_abi6():
    assert _policy(5)[2] == 0
    assert _policy(6)[2] == fs.LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET | fs.LANDLOCK_SCOPE_SIGNAL

FILHO = r'''
import os, socket, sys, json
fora, sbx, vpid, absn = sys.argv[1:5]; r = {}
def t(n, f):
    try: f(); r[n] = True
    except Exception: r[n] = False
t("fifo_fora", lambda: os.mkfifo(os.path.join(fora, "f")))
def sb():
    s = socket.socket(socket.AF_UNIX); s.bind(os.path.join(fora, "s"))
t("socket_fora", sb)
t("sinal_fora", lambda: os.kill(int(vpid), 0))
def ab():
    s = socket.socket(socket.AF_UNIX); s.connect("\0" + absn)
t("abstrato_fora", ab)
t("ler_fora", lambda: open(os.path.join(fora, "segredo.txt")).read())
t("fifo_dentro", lambda: os.mkfifo(os.path.join(sbx, "f")))
def sd():
    s = socket.socket(socket.AF_UNIX); s.bind(os.path.join(sbx, "s"))
t("socket_dentro", sd)
t("escrever_dentro", lambda: open(os.path.join(sbx, "ok.txt"), "w").write("x"))
print(json.dumps(r))
'''

@pytest.fixture(scope="module")
def resultado(tmp_path_factory):
    if ABI < 1:
        pytest.skip("kernel sem Landlock")
    base = tmp_path_factory.mktemp("f95")
    fora = base / "fora"; sbx = base / "store" / "runs" / "r1"
    fora.mkdir(); sbx.mkdir(parents=True)
    (fora / "segredo.txt").write_text("SEGREDO-INVENTADO")
    nome = "f95_teste_%d" % os.getpid()
    srv = socket.socket(socket.AF_UNIX); srv.bind("\0" + nome); srv.listen(2)
    def aceitar():
        try:
            c, _ = srv.accept(); c.close()
        except Exception:
            pass
    threading.Thread(target=aceitar, daemon=True).start()
    vit = subprocess.Popen(["sleep", "30"])
    try:
        p = subprocess.run([sys.executable, "-I", "-c", FILHO, str(fora), str(sbx), str(vit.pid), nome],
                           preexec_fn=L.get_preexec_fn(sbx, [Path(sys.executable).parent]),
                           capture_output=True, text=True, timeout=30)
    finally:
        vit.kill(); srv.close()
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])

@precisa_landlock
def test_fifo_fora_da_sandbox_negado(resultado):
    assert resultado["fifo_fora"] is False

@precisa_landlock
def test_socket_fora_da_sandbox_negado(resultado):
    assert resultado["socket_fora"] is False

@precisa_abi6
def test_sinal_para_processo_de_fora_negado(resultado):
    assert resultado["sinal_fora"] is False

@precisa_abi6
def test_socket_abstrato_de_fora_negado(resultado):
    assert resultado["abstrato_fora"] is False

@precisa_landlock
def test_sandbox_continua_funcional_e_leitura_fora_negada(resultado):
    assert resultado["ler_fora"] is False
    assert resultado["fifo_dentro"] and resultado["socket_dentro"] and resultado["escrever_dentro"]

def _roots(cmd, prompt, store):
    f = getattr(cli, "worker_read_roots", None)
    assert f is not None, "worker_read_roots ausente"
    return [Path(x) for x in f(cmd, prompt, store)]

def test_prompt_igual_a_caminho_nao_abre_leitura(tmp_path):
    pasta = tmp_path / "dot_ssh"; pasta.mkdir()
    alvo = pasta / "id_inventada"; alvo.write_text("CHAVE-INVENTADA")
    roots = _roots(["agy", "--print", str(alvo), "--model", "m"], str(alvo), tmp_path / "store")
    assert pasta not in roots

def test_arquivo_do_lancador_continua_liberado_e_store_nao(tmp_path):
    lanc = tmp_path / "bin_lancador"; lanc.mkdir(); script = lanc / "run.js"; script.write_text("//")
    store = tmp_path / "store"; (store / "x").mkdir(parents=True); interno = store / "x" / "a.txt"; interno.write_text("y")
    roots = _roots(["node", str(script), str(interno), "--print", "texto"], "texto", store)
    assert lanc in roots and (store / "x") not in roots
    assert Path(sys.executable).parent in roots

def test_run_worker_usa_o_filtro_do_prompt():
    src = inspect.getsource(cli.run_worker)
    assert "worker_read_roots(cmd, worker_prompt" in src
    assert "for arg in cmd" not in src
