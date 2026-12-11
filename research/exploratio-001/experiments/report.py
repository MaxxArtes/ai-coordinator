"""Summarize raw results and render an offline HTML report."""
import argparse
from collections import defaultdict
from html import escape
import json
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.input.read_text())
    groups = defaultdict(list)
    for row in rows:
        assert row["work"] <= row["work_budget"]
        assert row["correct"] + row["wrong"] + row["budget_exhausted"] == row["scale"]
        groups[(row["scale"], row["scenario"], row["arm"])].append(row)
    keys = ("correct", "wrong", "work", "calculations", "elapsed_virtual", "retries")
    assert len(groups) == 90 and all(len(group) == 32 for group in groups.values())
    summary = [{"tasks": scale, "scenario": scenario, "arm": arm,
                **{key: median(r[key] for r in group) for key in keys}}
               for (scale, scenario, arm), group in sorted(groups.items())]
    columns = tuple(summary[0])
    body = "".join("<tr>"+"".join("<td>"+escape(str(row[k]))+"</td>" for k in columns)+"</tr>"
                   for row in summary)
    head = "".join("<th>"+k+"</th>" for k in columns)
    html = ('<!doctype html><html lang="pt-BR"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width"><title>EXPLORATIO 001</title>'
            '<style>body{font:16px system-ui;max-width:76rem;margin:2rem auto;padding:0 1rem}'
            'table{border-collapse:collapse}td,th{padding:.35rem;border:1px solid #bcc}</style>'
            '<h1>EXPLORATIO 001 e COGNITIO 001</h1>'
            '<p>Medianas de simulações. Tempo e trabalho em unidades virtuais. '
            'A/B/C/D/E comparam coordenação; m_ identifica a ablação de memória.</p>'
            '<table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></html>')
    Path("benchmark_report.html").write_text(html, encoding="utf-8")
    Path("benchmark_summary.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
