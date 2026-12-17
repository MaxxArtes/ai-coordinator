"""Mutações de P-C100. Uso: python3 -I -B m100_mutations.py <arvore_com_patch> <saida.txt>"""
import sys, shutil, subprocess, tempfile, pathlib, os, resource
tree, out = pathlib.Path(sys.argv[1]), sys.argv[2]
C = "src/ai_coordinator/contracts.py"
M = [
 ("M1 volta a procurar o trecho no comando inteiro", C, "            if text == forbidden or (forbidden.startswith(\"--\") and text.startswith(forbidden + \"=\")):\n", "            if forbidden in text:\n"),
 ("M2 sem a forma --flag=valor", C, " or (forbidden.startswith(\"--\") and text.startswith(forbidden + \"=\"))", ""),
 ("M3 aceita --dangerously-bypass-approvals-and-sandbox", C, "            \"--dangerously-bypass-approvals-and-sandbox\",\n", ""),
 ("M4 aceita --full-auto", C, "            \"--full-auto\",\n", ""),
 ("M5 não confere sandbox_mode em -c", C, "                if key == \"sandbox_mode\" and val != \"read-only\":", "                if False:"),
 ("M6 não confere approval_policy em -c", C, "                if key == \"approval_policy\" and val != \"never\":", "                if False:"),
 ("M7 só -c, sem --config", C, "            if arg in (\"-c\", \"--config\") and idx + 1 < len(command):", "            if arg == \"-c\" and idx + 1 < len(command):"),
 ("M8 não tira as aspas do valor", C, "key, val = key.strip(), val.strip().strip(\"\\\"'\")", "key, val = key.strip(), val.strip()"),
 ("M9 permission-mode aceita bypassPermissions", C, "((\"--permission-mode\", (\"default\", \"plan\"))", "((\"--permission-mode\", (\"default\", \"plan\", \"bypassPermissions\"))"),
 ("M10 sem a forma --permission-mode=valor", C, "                elif arg.startswith(flag + \"=\"):\n                    val = arg.split(\"=\", 1)[1]\n                if val is not None", "                if val is not None"),
 ("M11 aceita --mcp-config extra", C, ", (\"--mcp-config\", ('{\"mcpServers\":{}}',))", ""),
 ("M12 aceita --add-dir", C, "            \"--add-dir\",\n", ""),
 ("M13 aceita --allowedTools", C, "            \"--allowedTools\",\n", ""),
]
lines, killed = [], 0
for name, rel, a, b in M:
    src = (tree / rel).read_text()
    n = src.count(a)
    if n < 1:
        lines.append(f"{name}: ERRO alvo encontrado {n} vezes"); continue
    d = pathlib.Path(tempfile.mkdtemp(prefix="m100_"))
    shutil.copytree(tree, d / "t")
    (d / "t" / rel).write_text(src.replace(a, b))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(d / "t" / "src"), PATH="/usr/bin:/bin")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_c100_headless_contract.py"],
                           cwd=d / "t", env=env, capture_output=True, text=True, timeout=60,
                           preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30)))
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        k = r.returncode != 0
    except subprocess.TimeoutExpired:
        last, k = "tempo esgotado (laço infinito)", True
    killed += k
    lines.append(f"{name}: {'MORTA' if k else 'SOBREVIVEU'} ({last})")
    shutil.rmtree(d)
lines.append(f"total: {killed}/{len(M)} mortas")
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
