"""Compare token counts for equivalent synthetic tool results."""

import csv
import io
import json


FIELDS = ("path", "name", "kind", "line")
ENCODINGS = ("o200k_base", "cl100k_base")


def delimited(rows: list[dict], delimiter: str) -> str:
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    text = stream.getvalue()
    decoded = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    assert [{**row, "line": int(row["line"])} for row in decoded] == rows
    return text


def render() -> dict[str, str]:
    rows = [
        {"path": f"src/module_{index // 8:02d}.py", "name": f"resolve_item_{index:03d}",
         "kind": "function", "line": 5 + index * 13}
        for index in range(128)
    ]
    compact = (",", ":")
    return {
        "json_indent2": json.dumps(rows, indent=2),
        "json_compact": json.dumps(rows, separators=compact),
        "jsonl": "\n".join(json.dumps(row, separators=compact) for row in rows),
        "json_columnar": json.dumps({"columns": FIELDS, "rows": [[row[field] for field in FIELDS] for row in rows]},
                                    separators=compact),
        "csv": delimited(rows, ","),
        "tsv": delimited(rows, "\t"),
    }


def main() -> None:
    try:
        import tiktoken
    except ImportError as error:
        raise SystemExit("This optional benchmark requires tiktoken in the benchmark environment") from error

    encoders = {name: tiktoken.get_encoding(name) for name in ENCODINGS}
    metrics = {
        name: {"utf8_bytes": len(payload.encode("utf-8")),
               **{encoding: len(encoder.encode(payload)) for encoding, encoder in encoders.items()}}
        for name, payload in render().items()
    }
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
