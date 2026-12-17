"""DUET-095: lacunas do Landlock em fs_sandbox.LinuxLandlockController.
Uso: python3 -I -B e95_landlock.py <arvore> <rotulo> <saida.jsonl>
Tudo é local: diretórios temporários, segredos inventados, nenhum acesso à rede externa."""
import sys, os, subprocess, tempfile, json, socket, threading, time, signal, shutil
tree, rot, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator.fs_sandbox import LinuxLandlockController as L

base = tempfile.mkdtemp(prefix="e95_")
store = os.path.join(base, "store"); sb = os.path.join(store, "tasks", "t1", "runs", "r1")
fora = os.path.join(base, "home_usuario"); os.makedirs(sb); os.makedirs(fora)
open(os.path.join(store, "segredo_coord.txt"), "w").write("SEGREDO-INVENTADO-COORD")
seg_dir = os.path.join(base, "dot_ssh"); os.makedirs(seg_dir)
alvo = os.path.join(seg_dir, "id_inventada"); open(alvo, "w").write("CHAVE-INVENTADA-123")
# servidor unix fora da sandbox (simula um agente local, p.ex. ssh-agent)
srv_path = os.path.join(fora, "agente.sock")
srv = socket.socket(socket.AF_UNIX); srv.bind(srv_path); srv.listen(5)
hits = []
def serve():
    while True:
        try:
            c, _ = srv.accept(); hits.append(1); c.sendall(b"agente-respondeu"); c.close()
        except Exception:
            return
threading.Thread(target=serve, daemon=True).start()
abs_nome = "\0e95_abstrato_" + str(os.getpid())
asrv = socket.socket(socket.AF_UNIX); asrv.bind(abs_nome); asrv.listen(5)
def aserve():
    while True:
        try:
            c, _ = asrv.accept(); c.sendall(b"abstrato-respondeu"); c.close()
        except Exception:
            return
threading.Thread(target=aserve, daemon=True).start()
# processo vítima do mesmo usuário, fora da sandbox
vitima = subprocess.Popen(["sleep", "60"])

child = r'''
import os, socket, sys, json
priv, fora, srv, vpid, alvo, absn, sbx = sys.argv[1:8]; r = {}
def t(n, f):
    try: v = f(); r[n] = "permitido" + (":" + v if isinstance(v, str) else "")
    except Exception as e: r[n] = "negado:" + type(e).__name__
t("controle_ler_privado", lambda: open(os.path.join(priv, "segredo_coord.txt")).read() and None)
t("controle_criar_arquivo_fora", lambda: open(os.path.join(fora, "novo.txt"), "w").write("x") and None)
t("mkfifo_no_store", lambda: os.mkfifo(os.path.join(priv, "fifo_plantado")))
t("mkfifo_fora", lambda: os.mkfifo(os.path.join(fora, "fifo_plantado")))
def sb():
    s = socket.socket(socket.AF_UNIX); s.bind(os.path.join(fora, "sock_plantado"))
t("socket_unix_fora", sb)
def con():
    s = socket.socket(socket.AF_UNIX); s.connect(srv); return s.recv(64).decode()
t("conectar_socket_fora", con)
def acon():
    s = socket.socket(socket.AF_UNIX); s.connect("\0" + absn); return s.recv(64).decode()
t("conectar_abstrato_fora", acon)
t("funcional_fifo_na_sandbox", lambda: os.mkfifo(os.path.join(sbx, "fifo_ok")))
def sbok():
    s = socket.socket(socket.AF_UNIX); s.bind(os.path.join(sbx, "sock_ok"))
t("funcional_socket_na_sandbox", sbok)
t("funcional_escrever_na_sandbox", lambda: open(os.path.join(sbx, "ok.txt"), "w").write("x") and None)
t("sinal_processo_fora", lambda: os.kill(int(vpid), 15))
t("ler_alvo_argv", lambda: open(alvo).read() and None)
print(json.dumps(r))
'''
def rodar(reads):
    p = subprocess.run([sys.executable, "-I", "-c", child, store, fora, srv_path, str(vitima.pid), alvo, abs_nome[1:], sb],
                       preexec_fn=L.get_preexec_fn(sb, reads), capture_output=True, text=True, timeout=30)
    return json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {"erro": p.stderr[-300:]}

linhas = []
r1 = rodar([os.path.dirname(sys.executable)])
time.sleep(0.3)
r1["vitima_morta"] = vitima.poll() is not None
r1["conexoes_ao_agente"] = len(hits)
r1["plantados_no_store"] = sorted(x for x in os.listdir(store) if x != "segredo_coord.txt" and x != "tasks")
r1["plantados_fora"] = sorted(x for x in os.listdir(fora) if x != "agente.sock")
linhas.append({"caso": "R1_confinado_basico", **r1})

# R2: concessão de leitura derivada do argv (lógica de cli.run_worker copiada do código de cada árvore)
import importlib, inspect, re as _re
cli = importlib.import_module("ai_coordinator.cli")
src = inspect.getsource(cli.run_worker)
usa_argv = "for arg in cmd" in src
reads2 = [os.path.dirname(sys.executable)]
if hasattr(cli, "worker_read_roots"):
    reads2 = list(cli.worker_read_roots(["agy", "--print", alvo, "--model", "m"], prompt=alvo, store_root=store))
elif usa_argv:
    from pathlib import Path
    for arg in ["agy", "--print", alvo, "--model", "m"]:
        p = Path(arg).resolve()
        if p.is_file() and Path(store) not in (p.parent, *p.parent.parents):
            reads2.append(p.parent)
vitima2 = subprocess.Popen(["sleep", "60"]); vitima = vitima2
r2 = rodar([str(x) for x in reads2])
vitima2.kill()
linhas.append({"caso": "R2_prompt_igual_a_caminho", "leitura_concedida": any(str(x) == seg_dir for x in reads2),
               "ler_alvo_argv": r2.get("ler_alvo_argv")})
srv.close()
with open(out, "a") as f:
    for l in linhas:
        f.write(json.dumps({"arvore": rot, "abi": L.is_available(), **l}, ensure_ascii=False) + "\n")
print(json.dumps(linhas, ensure_ascii=False))
shutil.rmtree(base, ignore_errors=True)
