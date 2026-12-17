"""Mutações de P-L75: pegas por test_l75 + testes de telemetria do projeto (phase4c)."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
TREE = Path(sys.argv[1]); TESTS = [Path(p) for p in sys.argv[2:]]
ST = "src/ai_coordinator/storage.py"
IMP = "        from .telemetry import CognitiveTelemetryRecord, TelemetryAggregate, compute_telemetry_aggregate, scrub_sensitive_dict\n"
MUTS = {
 "T1_import_ansioso": (ST, "def __getattr__(name: str):", "from .telemetry import CognitiveTelemetryRecord\n\n\ndef __getattr__(name: str):", 1),
 "T2_nome_faltando": (ST, '    "CognitiveTelemetryRecord",\n    "TelemetryAggregate",', '    "TelemetryAggregate",', 1),
 "T3_atributo_inexistente_vira_None": (ST, '    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")', '    return None', 1),
 "T4_sem_import_no_registro": (ST, '        """Atomically persist an observational cognitive telemetry record."""\n' + IMP, '        """Atomically persist an observational cognitive telemetry record."""\n', 1),
 "T5_sem_import_na_consulta": (ST, '        """Query stored cognitive telemetry records with filtering and pagination."""\n' + IMP, '        """Query stored cognitive telemetry records with filtering and pagination."""\n', 1),
 "T6_sem_import_no_agregado": (ST, '        """\n' + IMP + '        clauses = []', '        """\n        clauses = []', 1),
}
res = {}
for name, (rel, old, new, cnt) in MUTS.items():
    d = Path(tempfile.mkdtemp(prefix="m75_"))
    shutil.copytree(TREE / "src", d / "src"); (d / "tests").mkdir()
    for t in TESTS: shutil.copy(t, d / "tests")
    p = d / rel; s = p.read_text()
    assert s.count(old) == cnt, (name, s.count(old))
    p.write_text(s.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", str(d / "tests")], cwd=d,
                       env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    res[name] = {"pego": r.returncode != 0, "saida": last}
    shutil.rmtree(d)
print(json.dumps(res, ensure_ascii=False, indent=1))
print("pegas:", sum(v["pego"] for v in res.values()), "de", len(res))
