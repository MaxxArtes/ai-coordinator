"""DUET-104 · Limpeza de segredos com nomes de chave encadeados: o coordenador trava?
Mede, em subprocesso com limite de tempo, quanto a limpeza leva num texto como "token-token-...-token=(" (sem segredo).
Pontos: cli.scrub (resultado e erros do worker, export), storage.scrub (checkpoint gravado) e captura de conhecimento
por um agente (knowledge.capture, que limpa o conteudo). Controle: o mesmo tamanho de texto comum.
Uso: python3 -I -B e104_scrub_redos.py <arvore> <rotulo>   (grava uma linha JSON por medida na saida)"""
import json, os, subprocess, sys, tempfile, time
LIMITE = 10.0
def payload(kind, n):
    if kind == "cadeia": return "token-" * n + "=("
    if kind == "cadeia_sub": return "x_token-" * n + "=("
    return "texto comum " * n  # controle
def child(tree, ponto, kind, n):
    sys.path.insert(0, os.path.join(tree, "src"))
    os.environ["AI_COORDINATOR_HOME"] = tempfile.mkdtemp(prefix="vx104-")
    s = payload(kind, n)
    if ponto == "cli.scrub":
        from ai_coordinator import cli; f = lambda: cli.scrub(s)
    elif ponto == "storage.scrub":
        from ai_coordinator import storage; f = lambda: storage.scrub(s)
    else:
        import sqlite3
        from ai_coordinator import knowledge as K
        conn = sqlite3.connect(":memory:"); conn.row_factory = sqlite3.Row
        kw = {}
        if hasattr(K, "KnowledgeTrust"): kw["default_trust"] = K.KnowledgeTrust.LEGACY
        kc = K.UnifiedKnowledgeCore(conn, **kw)
        P = K.KnowledgePrincipal("ag", "agent", frozenset({"P1"}))
        f = lambda: kc.capture(P, "P1", K.KnowledgeKind.OBSERVATION, s, visibility=K.KnowledgeVisibility.PROJECT_SHARED)
    t = time.perf_counter(); f(); print(round(time.perf_counter() - t, 3))
if __name__ == "__main__":
    if sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])); sys.exit()
    tree, label = sys.argv[1], sys.argv[2]
    for ponto in ("cli.scrub", "storage.scrub", "knowledge.capture"):
        for kind, ns in (("controle", (800,)), ("cadeia", (100, 200, 800)), ("cadeia_sub", (200,))):
            for n in ns:
                args = [sys.executable, "-I", "-B", os.path.abspath(__file__), "--child", tree, ponto, kind, str(n)]
                t = time.perf_counter()
                try:
                    r = subprocess.run(args, capture_output=True, text=True, timeout=LIMITE)
                    out = r.stdout.strip().splitlines()
                    seg = float(out[-1]) if r.returncode == 0 and out else None
                    res = {"segundos": seg} if seg is not None else {"erro": (r.stderr.strip().splitlines() or ["?"])[-1][:200]}
                except subprocess.TimeoutExpired:
                    res = {"segundos": None, "estourou_limite_s": LIMITE}
                print(json.dumps({"tree": label, "ponto": ponto, "texto": kind, "n": n, "caracteres": len(payload(kind, n)), **res}, ensure_ascii=False), flush=True)
