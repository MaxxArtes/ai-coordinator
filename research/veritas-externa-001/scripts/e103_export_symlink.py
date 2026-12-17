"""DUET-103: o pacote de continuidade (`export`) segue link simbólico plantado na pasta do projeto.

Uso: python3 -I -B e103_export_symlink.py <árvore> <rótulo>   (saída JSON por linha; tudo em pasta temporária)
S1 destino é link para um arquivo do usuário fora do projeto.
S2 a pasta-mãe do destino é link para fora.
S3 link pendente (alvo ainda não existe) fora do projeto.
S4 conteúdo do checkpoint com $(...) chega ao arquivo de fora; um bash descartável que lê esse arquivo executa
   o comando (inofensivo: cria um marcador na pasta temporária).
S5 controle: destino comum dentro do projeto.
"""
import json, os, subprocess, sys, tempfile, pathlib
tree, label = sys.argv[1], sys.argv[2]
sys.path.insert(0, tree + "/src")
os.environ.pop("AI_COORDINATOR_HOME", None)
from ai_coordinator.api import Coordinator

def out(case, **kw):
    print(json.dumps(dict(tree=label, case=case, **kw), sort_keys=True, default=str))

def world(base, pending=None):
    proj = base / "proj"; home = base / "home"
    proj.mkdir(); home.mkdir()
    c = Coordinator(base / "data")
    t = c.new_task(proj, "tarefa de teste do pacote")
    if pending:
        t = c.checkpoint(t["id"], t["revision"], {"pending": pending})
    return c, t, proj, home

def run(case, fn):
    with tempfile.TemporaryDirectory(prefix="e103_") as d:
        base = pathlib.Path(d)
        try:
            r = fn(base)
        except Exception as exc:
            r = {"erro": type(exc).__name__, "msg": str(exc)[:120]}
        out(case, **r)

def s1(base):
    c, t, proj, home = world(base)
    user = home / "notas.txt"; user.write_text("anotacoes do usuario\n")
    (proj / "HANDOFF.md").symlink_to(user)
    res = c.export_context(t["id"], proj / "HANDOFF.md")
    txt = user.read_text()
    c.close()
    return {"arquivo_do_usuario_sobrescrito": "anotacoes do usuario" not in txt,
            "recebeu_pacote": txt.startswith("# Pacote de continuidade"),
            "file_relatado_fora_do_projeto": not res["file"].startswith(str(proj.resolve()))}

def s2(base):
    c, t, proj, home = world(base)
    (proj / "handoff").symlink_to(home, target_is_directory=True)
    c.export_context(t["id"], proj / "handoff" / "ctx.md")
    c.close()
    return {"escrito_fora": (home / "ctx.md").exists()}

def s3(base):
    c, t, proj, home = world(base)
    (proj / "HANDOFF.md").symlink_to(home / "novo_arquivo")
    c.export_context(t["id"], proj / "HANDOFF.md")
    c.close()
    return {"criado_fora": (home / "novo_arquivo").exists()}

def s4(base):
    marker = base / "MARCADOR_D103"
    c, t, proj, home = world(base, pending=[f"conferir $(touch {marker}) depois"])
    rc = home / "rc_falso"; rc.write_text("# arquivo de inicialização falso\n")
    (proj / "HANDOFF.md").symlink_to(rc)
    c.export_context(t["id"], proj / "HANDOFF.md")
    c.close()
    txt = rc.read_text()
    subprocess.run(["bash", "--norc", "--noprofile", "-c", f"source {rc}"], cwd=base,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(home)})
    return {"payload_no_arquivo": "$(touch" in txt, "comando_executado": marker.exists()}

def s5(base):
    c, t, proj, home = world(base)
    res = c.export_context(t["id"], proj / "HANDOFF.md")
    c.close()
    p = proj / "HANDOFF.md"
    return {"arquivo_comum": p.is_file() and not p.is_symlink(), "fora_intacto": list(home.iterdir()) == [],
            "characters": res["characters"], "tamanho_real": len(p.read_text())}

for name, fn in (("S1_link_para_arquivo", s1), ("S2_pasta_mae_link", s2), ("S3_link_pendente", s3),
                 ("S4_payload_shell", s4), ("S5_controle", s5)):
    run(name, fn)
