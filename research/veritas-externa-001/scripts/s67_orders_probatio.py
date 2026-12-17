"""DUET-067: as 19 correções da árvore do PROBATIO 002 (miint) dependem da ordem? Mesma lógica de DUET-062,
com P-M25, P-D17, P-D41 e P-M39+P-M45 rebaseados juntos. Original de DUET-062:
as 16 correções de main integrada dependem da ordem? Aplica em ordens embaralhadas (semente fixa) e na
ordem inversa, sobre uma cópia de main. P-T50 usa a versão feita sobre P-M37 quando P-M37 já entrou, senão a original.
Para cada ordem: quais patches não entram, e se a árvore final é idêntica byte a byte à main integrada (mint).
Uso: s62_orders.py BASE REF OUT N"""
import json, random, shutil, subprocess, sys, tempfile, filecmp
from pathlib import Path
P = Path("/home/claude/vx/research/veritas-externa-001/patches")
BASE, REF, OUT, N = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])
ORDER = ["P-A1_plus_P-A1.1_combined.patch", "P-C29_plus_C29.1_combined.patch", "P-S37_storage_scrub.patch",
 "P-M37_mcp_anticipated_errors.patch", "P-M39_P-M45_on_PROBATIO002.patch",
 "P-S42_main_variant.patch", "P-A46_approvals_mailbox_main.patch", "P-E48_credentials_main.patch",
 "P-T49_compact_output.patch", "T50", "P-U34_cli_entry_errors.patch", "P-U47_checkpoint_guidance.patch",
 "P-D52_foreign_runs_main.patch", "P-T19_usage_accounting.patch", "P-O51_lazy_init_main.patch",
 "P-M25_fact_key_retrieval.patch", "P-D17_integrated_external_compensation.patch", "P-D41_store_path_lease.patch"]
if "--ordem-original" in sys.argv:
    ORDER = ORDER[-3:] + ORDER[:-3]
ALPHA2 = "--alpha2" in sys.argv
T50_ON_M37, T50_ALONE = "P-T50_on_P-M37.patch", "P-T50_mcp_compact.patch"
M37 = "P-M37_mcp_anticipated_errors.patch"
if ALPHA2:
    SWAP = {"P-M37_mcp_anticipated_errors.patch": "P-M37_alpha2_variant.patch", "P-S42_main_variant.patch": "P-S42_contained_open.patch",
            "P-A46_approvals_mailbox_main.patch": "P-A46_approvals_mailbox_alpha2.patch", "P-E48_credentials_main.patch": "P-E48_credentials_alpha2.patch",
            "P-D52_foreign_runs_main.patch": "P-D52_foreign_runs_alpha2.patch", "P-O51_lazy_init_main.patch": "P-O51_lazy_init_alpha2.patch"}
    ORDER = [SWAP.get(x, x) for x in ORDER]
    M37, T50_ON_M37 = "P-M37_alpha2_variant.patch", "P-T50_alpha2_on_P-M37.patch"
IGN = {"__pycache__"}
def diff_files(a, b, rel=Path(".")):
    out = []
    c = filecmp.dircmp(a, b, ignore=list(IGN))
    out += [str(rel / x) for x in c.left_only + c.right_only if not x.endswith((".orig", ".rej", ".pyc"))]
    for x in c.common_files:
        if x.endswith((".orig", ".rej", ".pyc")): continue
        if Path(a, x).read_bytes() != Path(b, x).read_bytes(): out.append(str(rel / x))
    for d in c.common_dirs:
        out += diff_files(Path(a, d), Path(b, d), rel / d)
    return out
def run(order):
    with tempfile.TemporaryDirectory() as td:
        t = Path(td) / "t"; shutil.copytree(BASE, t, ignore=shutil.ignore_patterns("__pycache__"))
        applied, failed = [], []
        for name in order:
            f = (P / (T50_ON_M37 if M37 in applied else T50_ALONE)) if name == "T50" else P / name
            dry = subprocess.run(["patch", "-p1", "--dry-run", "-s", "-f", "-i", str(f)], cwd=t, capture_output=True, text=True)
            if dry.returncode == 0:
                r = subprocess.run(["patch", "-p1", "-f", "-i", str(f)], cwd=t, capture_output=True, text=True)
                fuzz = [l for l in r.stdout.splitlines() if "fuzz" in l]
                applied.append(name if name != "T50" else f.name)
                if fuzz: applied[-1] += " (fuzz)"
            else:
                failed.append((name if name != "T50" else f.name, (dry.stdout + dry.stderr).strip().splitlines()[:2]))
        diffs = diff_files(REF, t)
        return {"order": [o if o != "T50" else "T50" for o in order], "failed": failed, "fuzz": [a for a in applied if "fuzz" in a],
                "identical_to_mint": not diffs, "diff_files": diffs[:20]}
rng = random.Random(67)
CONSTRAINED = "--respeitar" in sys.argv
def fix(o):
    # dependências achadas na primeira rodada: P-M45 foi feito sobre P-M39; P-T50 entra depois de P-M37
    pairs = [(M37, "T50")]
    if "--d17-antes-d41" in sys.argv:  # dependência achada na primeira rodada de DUET-067
        pairs.append(("P-D17_integrated_external_compensation.patch", "P-D41_store_path_lease.patch"))
    for before, after in pairs:
        i, j = o.index(before), o.index(after)
        if i > j: o[i], o[j] = o[j], o[i]
    return o
orders = ([list(ORDER)] if "--ordem-original" in sys.argv else []) + [list(reversed(ORDER))] + [rng.sample(ORDER, len(ORDER)) for _ in range(N)]
if CONSTRAINED: orders = [fix(o) for o in orders]
res = [run(o) for o in orders]
summary = {"orders": len(res), "all_applied": sum(not r["failed"] for r in res),
           "identical": sum(r["identical_to_mint"] for r in res),
           "failing_patches": {}}
for r in res:
    for name, _ in r["failed"]:
        summary["failing_patches"][name] = summary["failing_patches"].get(name, 0) + 1
json.dump({"summary": summary, "trials": res}, open(OUT, "w"), ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
