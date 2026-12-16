"""Checks data/evidence_ledger.csv: allowed types and states, each commit reachable from its branch in the clone given."""
import csv, os, subprocess, sys
TIPOS = {"fisico", "fisico_agente_real", "simulacao", "documental", "pendente_homologacao"}
ESTADOS = {"comprovado", "parcial", "negativo", "bloqueado", "pendente"}


def check(path, repo=None):
    rows, erros = list(csv.DictReader(open(path, encoding="utf-8"))), []
    for r in rows:
        if r["tipo"] not in TIPOS: erros.append(f"{r['id']}: tipo {r['tipo']}")
        if r["estado"] not in ESTADOS: erros.append(f"{r['id']}: estado {r['estado']}")
        if r["tipo"] == "pendente_homologacao" and r["estado"] != "pendente":
            erros.append(f"{r['id']}: homologação pendente não pode ter outro estado")
        if repo:
            ok = subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", r["commit"], "origin/" + r["branch"]],
                                capture_output=True).returncode == 0
            if not ok: erros.append(f"{r['id']}: {r['commit']} não está em {r['branch']}")
    return rows, erros


if __name__ == "__main__":
    rows, erros = check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    cont = {}
    for r in rows: cont[r["tipo"]] = cont.get(r["tipo"], 0) + 1
    print(len(rows), "linhas", cont); print("\n".join(erros) or "sem erros")
    sys.exit(1 if erros else 0)
