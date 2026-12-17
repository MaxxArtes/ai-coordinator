"""DUET-025 (P-M25). Rodar com PYTHONPATH=<main+I1-verified+I2-migration>/src.
Os testes *_reproduces documentam a falha da base; os *_fixed exigem o comportamento correto da proposta."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import m25c_retrieval_window as w

def test_base_reproduces_hidden_conflict_and_forgetting():
    r = w.run(100, fixed=False)
    assert r["W1"]["status"] == "known" and r["W1"]["values"] == ["A"]   # resposta errada servida como verificada
    assert r["W2"]["status"] == "unknown"
    assert w.run(1000, fixed=False)["W3"]["status"] == "unknown"

def test_below_threshold_base_is_correct():
    r = w.run(99, fixed=False)
    assert r["W1"]["status"] == "conflict" and r["W2"]["values"] == ["B"] and r["W3"]["values"] == ["B"]

def test_fixed_conflict_visible_beyond_window():
    assert w.run(150, fixed=True)["W1"]["status"] == "conflict"

def test_fixed_current_version_beyond_window():
    assert w.run(150, fixed=True)["W2"]["values"] == ["B"]

def test_fixed_not_forgotten_after_flood():
    assert w.run(1200, fixed=True)["W3"]["values"] == ["B"]
