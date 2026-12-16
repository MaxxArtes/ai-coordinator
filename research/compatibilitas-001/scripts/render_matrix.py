"""Writes COMPATIBILITY_MATRIX.md from proto/compat.py so the document and the code cannot drift."""
import os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(root, "proto"))
import compat as C
A = ("claude_code", "codex", "opencode", "agy")
L = ["# Matriz de compatibilidade (gerada por scripts/render_matrix.py)", "",
     "Nível: 0 desconhecido · 1 documental · 2 unitário · 3 confirmado. Célula vazia = 0 (sem evidência).",
     "Fonte: documentos da alpha.2 (feature/core-evolution-001 @ 89f3b4f). Nada aqui foi medido nesta missão.", "",
     "| capacidade | " + " | ".join(f"{a} {sorted(C.MATRIX[a]['_versions'])[0]}" for a in A) + " |",
     "|---|" + "---|" * len(A)]
for c in C.CAPS:
    L.append(f"| {c} | " + " | ".join(str(C.MATRIX[a].get(c, (0,))[0]) if c in C.MATRIX[a] else "" for a in A) + " |")
L += ["", "## Evidência por célula", ""]
for a in A:
    for c in C.CAPS:
        if c in C.MATRIX[a]:
            lv, ev = C.MATRIX[a][c]
            L.append(f"- {a} · {c}: {C.LEVEL_NAME[lv]} ({ev})")
L += ["", "## Plano fail-closed resultante (exige nível 3)", ""]
for a in A:
    v = sorted(C.MATRIX[a]["_versions"])[0]
    L.append(f"- {a} {v}: {C.plan(a, v)}")
L += ["- qualquer outra versão, versão sem parse ou agente desconhecido: dispatch False"]
open(os.path.join(root, "COMPATIBILITY_MATRIX.md"), "w").write("\n".join(L) + "\n")
