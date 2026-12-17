"""Mutation testing do P-A1: cada mutante remove ou enfraquece uma guarda; os testes devem matá-lo.
Uso: python3 mutate_pa1.py <arvore_com_patch> <arquivo_testes> > saida.json"""
import json, shutil, subprocess, sys, tempfile, os
tree, tests = sys.argv[1], sys.argv[2]
SRC = "src/ai_coordinator/storage.py"
MUTANTS = {
 "M1_sem_guarda_terminal_transition": ("            if current_status in TERMINAL_RUN_STATES:\n                # VERITAS", "            if False and current_status in TERMINAL_RUN_STATES:\n                # VERITAS"),
 "M2_revisao_livre": ('        if "revision" in values:\n', '        if False and "revision" in values:\n'),
 "M3_status_sem_maquina": ('        if "status" in values:\n            # P-A1', '        if False and "status" in values:\n            # P-A1'),
 "M4_terminal_sem_guarda_update": ("            if curr_status in TERMINAL_RUN_STATES:\n                extra", "            if False and curr_status in TERMINAL_RUN_STATES:\n                extra"),
 "M5_heartbeat_terminal": ('            if row["status"] in TERMINAL_RUN_STATES:\n                raise TerminalRunStateError(f"Heartbeat', '            if False:\n                raise TerminalRunStateError(f"Heartbeat'),
 "M6_replay_sempre_aceito": ("                if same:\n                    return dict(row)", "                if True:\n                    return dict(row)"),
 "M7_contabilidade_ampla": ('{"attempts", "usage", "pid", "process_create_time"}', '{"attempts", "usage", "pid", "process_create_time", "output_path", "status"}'),
}
out = {}
for name, (a, b) in MUTANTS.items():
    d = tempfile.mkdtemp(prefix="mut-")
    shutil.copytree(tree + "/src", d + "/src")
    p = d + "/" + SRC; s = open(p).read()
    assert s.count(a) == 1, name
    open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests], capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": d + "/src"}, cwd="/tmp")
    last = r.stdout.strip().splitlines()[-1]
    out[name] = {"killed": r.returncode != 0, "summary": last}
    shutil.rmtree(d)
print(json.dumps(out, ensure_ascii=False, indent=1))
