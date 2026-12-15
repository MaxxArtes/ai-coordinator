"""Verify immutable experiment evidence, archive integrity and recorded outcomes."""
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent.parent


def artifacts():
    return sorted(path for path in ROOT.rglob("*") if path.is_file()
                  and "__pycache__" not in path.parts and path.name != "MANIFEST.json")


def manifest():
    return {path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest()
            for path in artifacts()}


def read(name):
    return json.loads((ROOT / "data" / (name + ".json")).read_bytes())


def verify_results():
    package = read("package")
    assert package["sdist_wheel_byte_equal"] and package["sdist_payload_equal"]
    assert package["hash_locked_installs"] and package["exits"]["corrupt_rejected"] != 0
    identities = package["installed_payload_hashes"]
    assert identities["original"] == identities["restored"] != identities["different_build"]
    for label in ("consistency", "consistency-python313"):
        data = read(label)
        cases = data["cases"]
        assert len(cases) == 16 and data["real_mcp_exit"] != 0
        contention = [case for case in cases if case["scenario"] == "checkpoint_contention"]
        assert len(contention) == 12 and all(case["writes"] == case["revision_increment"] == 1
                                             for case in contention)
        resume, = (case for case in cases if case["scenario"] == "resume_effects")
        assert resume["before_api"] == "reserved" and resume["after_cli"] == "interrupted"
    node = read("node")
    assert node["route_equal"] and node["reconnected"] and not node["effects_allowed"]
    assert node["samples"] == len(node["cli_ms"]) == len(node["persistent_ms"]) == 24
    posix = read("activation")
    assert len(posix) == 36 and all(row["rollback"] for row in posix)
    assert all(row["active"] == ("new" if row["case"] in ("normal", "after_exchange") else "old") for row in posix)
    assert read("npm")["repeated_bytes_equal"] and read("npm")["reason"] == "ENOTCACHED"
    assert len(read("sources")["product_blobs"]) == 58
    mcp = read("mcp-transport")
    assert not mcp["internal_transport"] and sum(r["connections"] for r in mcp["scenarios"]) == 6
    assert all(r["persisted_effects"] == 0 for r in mcp["scenarios"])
    schema = read("schema")
    assert len(schema["trials"]) == 6 and all(t["task_revision_preserved"] for t in schema["trials"])
    assert schema["synthetic_control"]["same_user_version"] and not schema["synthetic_control"]["same_signature"]
    assert len(read("sbom-lab.cdx")["components"]) == 3
    reproducible = read("sdist-normalization")
    assert reproducible["files_preserved"] == 59
    assert len(set(reproducible["normalized_hashes"])) == 1
    assert reproducible["wheel_sha256"] == package["alpha_wheel_sha256"]
    rss = read("rss")
    assert len(rss["positions"]) == 12 and all(r["returncode"] == 0 for r in rss["positions"])


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--manifest":
        (ROOT / "MANIFEST.json").write_text(json.dumps(manifest(), indent=2) + "\n")
    documented = json.loads((ROOT / "MANIFEST.json").read_bytes())
    assert documented == manifest()
    verify_results()
    print(f"Manifesto e evidências conferidos: {len(documented)} arquivos")
