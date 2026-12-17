"""Mutações de P-X86: cada uma desfaz uma parte da correção; os testes devem pegar todas.
Uso: python3 m86_mutations.py <arvore_com_P-X86> <arquivo_de_testes>
Trabalha numa cópia em /tmp/m86mut; a árvore original não é alterada."""
import os
import shutil
import subprocess
import sys

src_tree, tests = sys.argv[1], sys.argv[2]
work = "/tmp/m86mut"
REL = "src/ai_coordinator/knowledge_learning.py"

M = {
    "M1 rejeitado volta": [("[*params, KnowledgeKind.HYPOTHESIS, KnowledgeState.REJECTED]",
                            "[*params, KnowledgeKind.HYPOTHESIS, '__nenhum__']")],
    "M2 janela de 100 volta": [
        ("AND id IN (", "AND (1 OR id IN ("),
        ("WHERE obs.event_type = 'observation')\"\"\"", "WHERE obs.event_type = 'observation'))\"\"\""),
        ("        candidates.sort(key=lambda r: (r[\"relevance_score\"], r[\"created_at\"], r[\"id\"]), reverse=True)\n",
         "        candidates.sort(key=lambda r: (r[\"relevance_score\"], r[\"created_at\"], r[\"id\"]), reverse=True)\n"
         "        candidates = candidates[:100]\n"),
    ],
    "M3 resumo sem limpeza": [("summary = _secret_scrub_x86.scrub_text(self._valid_text(summary, \"summary\"))",
                               "summary = self._valid_text(summary, \"summary\")")],
    "M4 referencias sem limpeza": [("{_secret_scrub_x86.scrub_text(r) for r in", "{r for r in")],
    "M5 motivo sem limpeza": [("reason = _secret_scrub_x86.scrub_text(self._valid_text(reason, \"reason\", 2000))",
                               "reason = self._valid_text(reason, \"reason\", 2000)")],
    "M6 contexto divergente aceito": [
        ("            if any(k in saved_ctx and saved_ctx[k] != v for k, v in context.items()):\n                continue\n            entry = {",
         "            entry = {")],
    "M7 sem filtro de acesso": [("\" FROM knowledge_entries WHERE \" + access", "\" FROM knowledge_entries WHERE 1\""),
                                ("[*params, KnowledgeKind.HYPOTHESIS", "[KnowledgeKind.HYPOTHESIS")],
    "M8 contexto sempre confirmado": [("\"confirmed\" if context and all(k in saved_ctx for k in context) else \"unconfirmed\"",
                                       "\"confirmed\"")],
}

base = open(os.path.join(src_tree, REL), encoding="utf-8").read()
for nome, trocas in M.items():
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_tree, work, ignore=shutil.ignore_patterns("__pycache__"))
    s = base
    for a, b in trocas:
        assert s.count(a) == 1, (nome, a)
        s = s.replace(a, b)
    open(os.path.join(work, REL), "w", encoding="utf-8").write(s)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests],
                       cwd="/tmp", env={**os.environ, "PYTHONPATH": work + "/src"},
                       capture_output=True, text=True, timeout=100)
    ult = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    print(f"{nome}: {'PEGA' if r.returncode != 0 else 'ESCAPOU'} ({ult})")
shutil.rmtree(work)
