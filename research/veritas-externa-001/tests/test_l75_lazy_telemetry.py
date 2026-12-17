"""P-L75 (D32-1): importar ai_coordinator.storage não carrega a telemetria cognitiva; os nomes continuam acessíveis."""
import subprocess
import sys


def _run(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()


def test_storage_nao_carrega_telemetria():
    assert _run("import sys, ai_coordinator.storage; print('ai_coordinator.telemetry' in sys.modules)") == "False"


def test_nomes_reexportados_continuam():
    out = _run(
        "from ai_coordinator.storage import CognitiveTelemetryRecord, TelemetryAggregate, "
        "compute_telemetry_aggregate, scrub_sensitive_dict, MetricProvenance, TokenMetrics, LatencyMetrics, CostMetrics; "
        "import ai_coordinator.telemetry as t; print(CognitiveTelemetryRecord is t.CognitiveTelemetryRecord)"
    )
    assert out == "True"


def test_nome_inexistente_da_erro_normal():
    r = subprocess.run([sys.executable, "-c", "import ai_coordinator.storage as s; s.nao_existe"], capture_output=True, text=True)
    assert r.returncode != 0 and "AttributeError" in r.stderr
