"""DUET-047: seguir o SKILL.md ao pé da letra numa raiz e num projeto novos, como um agente faria, e medir
o que cada passo devolve (código de saída, tamanho, se a mensagem de erro diz o que fazer).
Uso: w47_skill_walkthrough.py TREE OUT.json"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
tree, out = sys.argv[1], sys.argv[2]
base = Path(tempfile.mkdtemp(prefix="w47_")); root, proj = base / "root", base / "proj"; proj.mkdir()
env = {k: v for k, v in os.environ.items() if not k.startswith(("AI_COORDINATOR", "AI_MEMORY"))}
env["PYTHONPATH"] = os.path.join(tree, "src"); env["HOME"] = str(base / "home")
def cli(*args):
    r = subprocess.run([sys.executable, "-m", "ai_coordinator", "--root", str(root), *args], cwd=proj, env=env,
                       capture_output=True, text=True, timeout=60)
    o = r.stdout + r.stderr
    return {"cmd": " ".join(args), "rc": r.returncode, "chars": len(o), "approx_tokens": len(o) // 4, "head": o[:400]}
steps = []
s = cli("bootstrap", "--project", str(proj)); steps.append(s)
s = cli("new", "--project", str(proj), "--goal", "corrigir o teste de login"); steps.append(s)
m = re.search(r'"id"\s*:\s*"([^"]+)"', s["head"]); tid = m.group(1) if m else None
s = cli("resume", "--task", str(tid)); steps.append(s)
rev = re.search(r'"revision"\s*:\s*(\d+)', s["head"]); rev = int(rev.group(1)) if rev else 1
# checkpoint: plausible guesses an agent makes from the words in SKILL.md ("progresso")
guesses = [{"progress": "li o teste e achei a causa"}, {"notes": "li o teste"}, {"summary": "li o teste e achei a causa"}]
for g in guesses:
    f = base / "cp.json"; f.write_text(json.dumps(g, ensure_ascii=False))
    s = cli("checkpoint", "--task", str(tid), "--revision", str(rev), "--file", str(f)); s["guess"] = list(g); steps.append(s)
    if s["rc"] == 0: break
s = cli("checkpoint", "--help"); steps.append(s)
s = cli("plan", "--category", "codigo"); steps.append(s)
s = cli("plan", "--help"); steps.append(s)
s = cli("bootstrap", "--project", str(proj)); steps.append(s)
s = cli("--help"); steps.append(s)
res = {"tree": tree, "task_id_found": bool(tid), "steps": steps,
       "checkpoint_guesses_until_success": next((i + 1 for i, x in enumerate(steps) if x["cmd"].startswith("checkpoint --task") and x["rc"] == 0), None)}
json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
for x in steps: print(x["rc"], x["chars"], x["cmd"][:60], "|", x["head"][:160].replace("\n", " "))
