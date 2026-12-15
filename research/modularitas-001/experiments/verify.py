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


def verify_cp004():
    """CP-004 evidence: M11–M15."""
    migration = read("migration")
    assert len(migration["trials"]) == 6 and len(migration["interruptions"]) == 31
    for trial in migration["trials"]:
        assert trial["tables"][1] == trial["tables"][0] + 1 and trial["user_versions"] == [0, 0, 0]
        assert trial["summary_preserved"] and trial["restored_signature_equals_pre"]
        assert trial["downgrade_checkpoint_exit"] == 0  # product does not refuse an old binary
    assert all(i["state_after_kill"] in ("old", "migrated") and i["final_matches_reference"]
               and i["integrity_after_kill"] == "ok" for i in migration["interruptions"])
    independence = read("independence")
    assert independence["graph"]["api_imports_cli"] and independence["graph"]["mcp_importers"] == ["mcp_server"]
    blocked = [r for r in independence["runs"] if "mcp" in r.get("blocked", [])]
    healthy = [r for r in blocked if r["api_exit"] == 0]
    assert len(healthy) == 5 and all(r["mcp_entry_exit"] == 2 and not r["mcp_entry_traceback"] for r in healthy)
    panic = [r for r in independence["runs"] if r["api_exit"] != 0]
    assert panic and all(r["python"] == "python3.11" and "cryptography" not in r["blocked"] for r in panic)
    assert all(r["api_exit"] == 0 for r in independence["runs"] if "cryptography" in r.get("blocked", []))
    mcp2 = read("mcp-internal-sdk2")
    assert mcp2["sdk"].startswith("2.")
    sessions = [s for sc in mcp2["scenarios"] for s in sc["sessions"]]
    assert len(sessions) == 6 and all(s["query_effect_free"] and s["missing_is_error"] for s in sessions)
    assert all(c["ok"] == c["n"] for c in mcp2["concurrency"]) and mcp2["concurrency_unique_ids"]
    dist = read("distribution")
    clean = [b for b in dist["builds"] if b["variant"] == "clean"]
    assert len({b["wheel_sha256"] for b in clean}) == 1 and clean[0]["wheel_from_sdist_sha256"] == clean[0]["wheel_sha256"]
    assert dist["builds"][2]["wheel"] == clean[0]["wheel"] and dist["builds"][2]["wheel_sha256"] != clean[0]["wheel_sha256"]
    bundle = dist["bundle"]
    assert bundle["tampered_exit"] != 0 and bundle["relocated_console_script_exit"] != 0
    assert bundle["relocated_launcher_new_exit"] == 0 and bundle["resume_same_task"]
    assert bundle["hidden_python3_exit"] != 0 and dist["zipapp"]["cli_new_exit"] != 0
    cut = read("cutover")
    codes = dict(cut["lifecycle"]["sequence"])
    assert codes["rollback 0.5.1 after migration"] != 0 and codes["tampered same version"] != 0
    assert len(cut["interruptions"]) == 21 and all(k["after_kill"]["record_ok"] and k["retry_exit"] == 0
                                                     for k in cut["interruptions"])
    assert "FAIL" not in cut["readers_during_swaps"]["reads"]
    assert set(cut["concurrent_activators"]["exits"]) == {0}


def verify_cp005():
    """CP-005 evidence: M16-M19."""
    ident = read("identity")
    cases = ident["cases"]
    assert cases["wheel_clean"] == cases["wheel_from_sdist"] == cases["installed_py314"] == "MATCH"
    assert cases["installed_py313"] == cases["installed_after_compileall"] == "MATCH"
    assert cases["wheel_benign_same_version"] == cases["installed_benign"] == "SAME_VERSION_DIFFERENT_PAYLOAD"
    assert cases["installed_file_modified"] == "TAMPERED_LOCAL"
    assert cases["record_rewritten_local_check"] == "OK"  # local RECORD alone cannot detect a coherent rewrite
    assert cases["record_rewritten_vs_published"] == "SAME_VERSION_DIFFERENT_PAYLOAD"
    assert len(set(ident["runtime_version_strings"].values())) == 1  # __version__ cannot tell them apart
    assert ident["contract"]["0.6.1"]["digest"] != ident["contract"]["0.7.0a2"]["digest"]
    assert ident["contract_delta"]["api"] == {"added": [], "removed": []}
    contract = read("contract")
    assert all(contract["task_keys_equal"].values()) and all(contract["core_fields_equal"].values())
    assert contract["extra_top_level_vs_api"]["cli_resume"] == ["contextual_insights"]
    assert contract["task_fields_missing_in_handwritten_types"]
    hand, gen = contract["typescript_handwritten_v1"], contract["typescript_generated"]
    assert all(hand[k]["exit"] != 0 for k in ("api_resume", "mcp2_resume_task", "node_task_get", "sdk_consumer_query"))
    assert all(gen[k]["exit"] == 0 for k in ("api_resume", "mcp2_resume_task", "node_task_get", "sdk_v2_consumer_query"))
    assert gen["cli_resume"]["exit"] != 0 and "contextual_insights" in gen["cli_resume"]["first_error"]
    assert gen["negative_missing_revision"]["exit"] != 0 and "required in type 'Task'" in gen["negative_missing_revision"]["first_error"]
    assert gen["negative_sdk_v2_effect_operation"]["exit"] != 0 and hand["negative_sdk_effect_operation"]["exit"] != 0
    surface = read("surface")
    desk = surface["desktop"]
    assert len(desk["files_importing_tauri"]) == 2 and desk["portable_line_share"] > 0.8
    assert len(desk["host_commands"]) == 17
    probe = surface["portability"]["import_probe_python313"]
    assert probe["baseline"]["failed"] == {} and probe["simulated_nt_import_surface"]["exit"] != 0


def verify_cp006():
    """CP-006 evidence: M20-M22."""
    q = read("query")
    assert all(q["queries"][k] for k in ("api_content_unchanged", "files_unchanged", "api_outputs_identical",
                                         "readonly_equals_api"))
    assert q["queries"]["run_status_seen"] == "reserved"
    w = q["writer_contention"]
    assert w["api_exit"] == w["readonly_exit"] == 0 and w["api_ms"] >= 2500 and w["readonly_ms"] < 1000
    ro = q["readonly_storage"]
    assert ro["control_write_exit"] != 0 and ro["api_exit"] == 0 and ro["readonly_exit"] == 0
    assert ro["readonly_equals_writable_api"] and ro["api_output_equals_writable"]
    rec = q["reconciliation"]
    assert rec["cli_exit"] == [0, 0] and rec["first_changed_content"] and not rec["second_changed_content"]
    assert rec["run_status_after"] == "interrupted" and rec["api_after_equals_readonly"]
    runs = {r["python"].rsplit(".", 1)[0]: r for r in read("interpreters")["runs"]}
    assert all(runs[v]["exit"] == 0 and runs[v]["counts"].get("passed") == 79 for v in ("3.12", "3.13", "3.14"))
    assert runs["3.11"]["exit"] != 0 and runs["3.11"]["counts"].get("passed") is None
    gc = read("cutover-gc")
    assert len(gc["runs"]) == 14 and all(r["kill_exit"] != 0 for r in gc["runs"])
    assert any(r["before_retry"]["stages_left"] for r in gc["runs"])
    assert any(r["before_retry"]["tmp_links_left"] for r in gc["runs"])
    assert all(r["retry_exit"] == 0 and r["after_retry"]["version"] == "0.7.0a2" and r["after_retry"]["record_ok"]
               and r["after_retry"]["stages_left"] == 0 and r["after_retry"]["tmp_links_left"] == 0
               for r in gc["runs"])
    guard = gc["live_guard"]
    assert guard["exit"] == 0 and guard["after"]["version"] == "0.6.1" and guard["after"]["stages_left"] == 0


def verify_cp007():
    """CP-007 evidence: M23 minimal Core patch on a copy of alpha.2."""
    d = read("core-patch")
    assert d["patch"]["files"] == 4
    for label in ("original", "patched"):
        by = {r["python"].rsplit(".", 1)[0]: r for r in d["tests"][label]}
        for v in ("3.12", "3.13", "3.14"):
            assert by[v]["exit"] == 0 and by[v]["counts"].get("passed") == 79
    orig311 = [r for r in d["tests"]["original"] if r["python"].startswith("3.11")][0]
    new311 = [r for r in d["tests"]["patched"] if r["python"].startswith("3.11")][0]
    assert orig311["exit"] != 0 and new311["exit"] == 0 and new311["counts"].get("passed") == 79
    assert d["python311_core"]["original"]["exit"] != 0 and d["python311_core"]["patched"]["exit"] == 0
    assert d["layering_python313"]["original"]["cli_loaded"] and d["layering_python313"]["original"]["crypto_loaded"]
    assert not d["layering_python313"]["patched"]["cli_loaded"] and not d["layering_python313"]["patched"]["crypto_loaded"]
    assert d["lazy_signature_python313"] == {"exit": 0, "stdout": "Ed25519Signer True"}
    assert d["zipapp"]["original"]["new_exit"] != 0
    assert d["zipapp"]["patched"]["new_exit"] == 0 and d["zipapp"]["patched"]["resume_exit"] == 0
    ro = d["open_readonly"]
    assert ro["equals_api"] and ro["under_writer_exit"] == 0 and ro["under_writer_equals_api"]
    assert ro["under_writer_ms"] < 1500
    assert (ROOT / "prototypes" / "core_minimal.patch").read_text().count("\n+++ b/src/") == 4


def verify_cp008():
    """CP-008 evidence: M24 full product suite and MCP with the patched Core."""
    d = read("full-suite")
    assert d["original"]["counts"] == d["patched_git_worktree"]["counts"] == {"failed": 2, "passed": 1276, "skipped": 55}
    assert d["original"]["failed"] == d["patched_git_worktree"]["failed"] == sorted(d["environment_failures"])
    extra = set(d["patched_copy_without_git"]["failed"]) - set(d["original"]["failed"])
    assert len(extra) == 6 and all("pilot_preflight" in t for t in extra)
    a, b = read("mcp-internal-sdk2"), read("mcp-internal-sdk2-patched")
    sessions = [s for sc in b["scenarios"] for s in sc["sessions"]]
    assert b["sdk"] == a["sdk"] and len(sessions) == 6
    assert all(s["query_effect_free"] and s["missing_is_error"] for s in sessions)
    assert all(c["ok"] == c["n"] for c in b["concurrency"]) and b["concurrency_unique_ids"]


def verify_cp009():
    """CP-009 evidence: M25 original PyPI wheels, offline installs and negative controls."""
    d = read("wheels")
    pv = d["provenance"]
    assert pv["files"] == 34 and pv["all_match"] and not pv["yanked"]
    assert len(pv["attested"]) == 22 and len(pv["not_attested"]) == 6
    sc = d["scenarios"]
    for k in ("core_py313", "core_py311", "full_py313", "embedded_py314"):
        assert sc[k]["install_rc"] == 0 and not sc[k]["record"]["mismatched"], k
    for k in ("core_py313", "core_py311"):
        assert sc[k]["mcp_importable"] is False and sc[k]["smoke"]["new_rc"] == sc[k]["smoke"]["resume_rc"] == 0
    assert sc["core_py312"]["install_rc"] != 0
    assert sc["full_py313"]["mcp"]["tools"] == 8 and not sc["full_py313"]["mcp"]["error"]
    assert sc["embedded_py314"]["path_has_space"] and "AI Coordinator/runtime" in sc["embedded_py314"]["executable"]
    n = d["negatives"]
    assert all(n[k]["rc"] != 0 for k in ("tampered_wheel", "missing_wheel", "incompatible_abi", "wrong_pin", "unhashed_extra"))
    assert "DO NOT MATCH THE HASHES" in n["tampered_wheel"]["out"] or "Expected sha256" in n["tampered_wheel"]["out"]
    assert n["tampered_and_relocked"]["install_rc"] == 0 and not n["tampered_and_relocked"]["independent_check"]["match"]
    assert n["post_install_tamper"]["mismatched"] == ["cryptography/__about__.py"]


def verify_cp010():
    """CP-010 evidence: M26 read-only concurrency and schema guard; M27 MCP tools without quota."""
    d = read("concurrency-guard")
    assert all(l["errors"] == l["torn"] == l["regressions"] == 0 for l in d["loads"])
    ro = {l["readers"]: l["calls"] for l in d["loads"] if l["mode"] == "readonly"}
    api = {l["readers"]: l["calls"] for l in d["loads"] if l["mode"] == "api"}
    assert ro[8] > 2 * api[8]
    cases = {c["case"]: c for c in d["schema_guard"]["cases"]}
    assert cases["v051_guarded_supported_1"]["rc"] == cases["v051_guarded_checkpoint"]["rc"] == 3
    assert cases["foreign_database"]["rc"] == 3 and cases["alpha2_guarded_supported_2"]["rc"] == 0
    assert cases["v051_without_guard_control"]["rc"] == 0
    assert all(c["db_unchanged"] for c in cases.values() if c["rc"] == 3)
    assert d["schema_guard"]["after_v051_unguarded"]["epoch"] == 2
    m = read("mcp-quota")
    assert m["rc"] == 0 and all(not v["error"] for k, v in m["calls"].items() if k != "tools")
    assert [k for k, v in m["classification"].items() if v["quota"] != "none"] == ["delegate_to_worker"]



def verify_cp011():
    """CP-011 evidence: M28 per-platform wheel availability and the Python 3.12 lock."""
    d = read("platforms")
    t = d["targets"]
    assert all(v["files"] == 28 and v["all_match"] for v in t.values())
    assert t["windows_amd64_cp313"]["pins_differ"] == {} and t["macos_arm64_cp313"]["pins_differ"] == {}
    assert t["macos_x86_64_cp313"]["pins_differ"] == {"cryptography": "48.0.1"}
    assert not any("x86_64" in f or "universal2" in f for f in d["cryptography_50_0_1_macos_wheels"])
    x = d["core_py312_with_cp312_lock"]
    assert x["install_rc"] == 0 and not x["record"]["mismatched"]
    assert x["smoke"]["new_rc"] == x["smoke"]["resume_rc"] == 0



def verify_cp012():
    """CP-012 evidence: M29 read-only readers during a real 0.5.1 -> alpha.2 migration."""
    d = read("migration-readers")
    assert d["tables_before"]["schema_sha256"] != d["migration"]["tables_after"]["schema_sha256"]
    assert d["migration"]["tables_after"]["tables"] == d["tables_before"]["tables"] + 1
    assert d["migration"]["rc"] == 0 and d["integrity"] == "ok"
    assert d["alpha2_reader_on_051_schema"]["errors"] == 0 and d["readers_during_migration"]["errors"] == 0
    assert d["readers_during_migration"]["ok"] > 1000


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--manifest":
        (ROOT / "MANIFEST.json").write_text(json.dumps(manifest(), indent=2) + "\n")
    documented = json.loads((ROOT / "MANIFEST.json").read_bytes())
    assert documented == manifest()
    verify_results()
    verify_cp004()
    verify_cp005()
    verify_cp006()
    verify_cp007()
    verify_cp008()
    verify_cp009()
    verify_cp010()
    verify_cp011()
    verify_cp012()
    print(f"Manifesto e evidências conferidos: {len(documented)} arquivos")
