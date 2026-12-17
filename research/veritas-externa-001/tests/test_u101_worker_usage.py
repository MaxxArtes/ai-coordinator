"""DUET-101 / P-U101: custo e tokens informados pelo worker só valem como número finito e não negativo;
o JSON do worker não aceita NaN, Infinity nem chave repetida; a avaliação de rotas ignora custo e tempo inválidos."""
import json
import tempfile
import unittest
from pathlib import Path

from ai_coordinator import cli, runtime


def step(cost, tokens=10):
    return json.dumps({"type": "step_finish", "part": {"tokens": {"total": tokens}, "cost": cost, "reason": "stop"}})


def report_first(rows):
    d = Path(tempfile.mkdtemp(prefix="t_u101_"))
    src = d / "r.json"
    src.write_text(json.dumps({"schema_version": 1, "benchmark_id": "t", "results": rows}))
    cli.benchmark_report(str(src), str(d / "r.md"))
    lines = [l for l in (d / "r.md").read_text().splitlines() if l.startswith("| ") and not l.startswith("| Cliente")]
    return [l.split("|")[1].strip() for l in lines], lines


def row(cand, cost, el=1.0, tokens=100):
    return {"candidate": cand, "case_id": "c1", "quality_score": 4, "elapsed_seconds": el,
            "usage": {"total_tokens": tokens, "cost": cost}}


class TestU101WorkerUsage(unittest.TestCase):
    def test_01_opencode_invalid_cost_dropped(self):
        for cost in (float("nan"), float("inf"), -5.0):
            u = runtime.usage("opencode", step(cost))
            self.assertNotIn("cost", u)
            self.assertEqual(u.get("total_tokens"), 10)

    def test_02_opencode_invalid_tokens_dropped(self):
        for tokens in (True, -1000, float("nan")):
            u = runtime.usage("opencode", step(0.01, tokens))
            self.assertNotIn("total_tokens", u)
            self.assertEqual(u.get("cost"), 0.01)

    def test_03_opencode_valid_steps_summed(self):
        u = runtime.usage("opencode", step(0.01, 10) + "\n" + step(0.02, 20))
        self.assertAlmostEqual(u["cost"], 0.03)
        self.assertEqual(u["total_tokens"], 30)

    def test_04_claude_invalid_cost_dropped(self):
        for cost in (float("nan"), -3):
            u = runtime.usage("claude", json.dumps({"result": "ok", "usage": {"total_tokens": 10, "cost": cost}}))
            self.assertNotIn("cost", u)
        u = runtime.usage("claude", json.dumps({"result": "ok", "usage": {"total_tokens": 10, "cost": 0.01}}))
        self.assertEqual(u["cost"], 0.01)

    def test_05_aggregate_ignores_invalid_and_marks_partial(self):
        a = runtime.aggregate_usage([{"usage": {"total_tokens": 5, "cost": float("nan")}},
                                     {"usage": {"total_tokens": 5, "cost": 0.001}}])
        self.assertEqual(a["cost"], 0.001)
        self.assertEqual(a["total_tokens"], 10)
        a = runtime.aggregate_usage([{"usage": runtime.usage("opencode", step(float("nan")))}])
        self.assertEqual(a["accounting_status"], "partial")
        a = runtime.aggregate_usage([{"usage": {"total_tokens": -7, "cost": 0.0}}, {"usage": {"total_tokens": True, "cost": 0.0}}])
        self.assertNotIn("total_tokens", a)

    def test_06_report_negative_cost_does_not_win(self):
        order, _ = report_first([row("honesto/x", 0.01), row("negativo/y", -1.0)])
        self.assertEqual(order[0], "honesto/x")

    def test_07_report_nan_cost_does_not_reorder(self):
        for rows in ([row("caro/z", 0.05), row("nan/y", float("nan")), row("barato/x", 0.01)],
                     [row("nan/y", float("nan")), row("caro/z", 0.05), row("barato/x", 0.01)]):
            order, lines = report_first(rows)
            self.assertEqual(order, ["barato/x", "caro/z", "nan/y"])
            self.assertTrue(lines[2].rstrip().endswith("| n/d |"))

    def test_08_report_negative_time_and_bool_tokens_ignored(self):
        order, lines = report_first([row("honesto/x", 0.01, el=2.0), row("tempo/y", 0.01, el=-50.0)])
        self.assertEqual(order[0], "honesto/x")
        self.assertIn("| n/d |", lines[1])
        _, lines = report_first([row("bool/y", 0.01, tokens=True)])
        self.assertIn("| 0 | 0.01 |", lines[0])

    def test_09_report_control_cheaper_first(self):
        order, _ = report_first([row("caro/x", 0.05), row("barato/y", 0.01)])
        self.assertEqual(order, ["barato/y", "caro/x"])

    def test_10_json_output_rejects_nan_infinity_and_duplicates(self):
        for body in ('{"nota": NaN}', '{"limite": Infinity}', '{"x": -Infinity}', '{"aprovado": true, "aprovado": false}',
                     '{"a": {"b": 1, "b": 2}}'):
            with self.assertRaises(ValueError) as ctx:
                runtime.validate_output(body, {"response_format": "json"}, {})
            self.assertIn("JSON invalido", str(ctx.exception))

    def test_11_json_output_control(self):
        self.assertEqual(runtime.validate_output('{"aprovado": true}', {"response_format": "json", "required_keys": ["aprovado"]}, {}),
                         '{"aprovado": true}')
        self.assertEqual(runtime.validate_output('```json\n{"a": [1, 2.5]}\n```', {"response_format": "json"}, {}), '{"a": [1, 2.5]}')

    def test_12_claude_invalid_tokens_dropped(self):
        for tokens in (float("nan"), -1, True):
            u = runtime.usage("claude", json.dumps({"result": "ok", "usage": {"total_tokens": tokens, "input_tokens": -5,
                                                                                "output_tokens": 7, "cost": 0.01}}))
            self.assertNotIn("total_tokens", u)
            self.assertNotIn("input_tokens", u)
            self.assertEqual(u["output_tokens"], 7)
            self.assertEqual(u["cost"], 0.01)


if __name__ == "__main__":
    unittest.main()
