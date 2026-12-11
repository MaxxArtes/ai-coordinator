"""Independent summary checks over saved benchmark rows."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


EXPECTED = sha256("\n".join(
    f"{line:04d} · synthetic fixture observation" for line in range(210, 219)
).encode("utf-8")).hexdigest()


def verify(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    seen = set()
    assert set(data["arms"]) == {"A", "B", "C", "D"}
    for summary in data["summary"]:
        arm = summary["arm"]
        source = data["arms"][arm]
        rows = source["rows"]
        assert len(rows) == summary["approved"] == 24
        assert {row["expected_sha256"] for row in rows} == {EXPECTED}
        assert source["provider_tokens"] is None and source["provider_cost"] is None
        ids = [row["correlation_id"] for row in rows]
        assert summary["payload_bytes"] == median(row["response_json_bytes"] for row in rows)
        assert summary["source_lines"] == (960 if arm in "AB" else 9)
        if arm == "A":
            assert set(ids) == {None} and summary["verified"] == 0
            continue
        assert None not in ids and len(set(ids)) == source["verified"] == summary["verified"] == 24
        assert not (seen & set(ids))
        seen.update(ids)
    return {"rows": 96, "unique_verified_ids": len(seen), "content_sha256": EXPECTED}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    print(json.dumps(verify(parser.parse_args().path), indent=2))
