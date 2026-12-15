"""Independent regression controls for the laboratory's proposal and evidence."""
import json
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.activation_lab import approved_fixtures
from experiments.verify import verify_cp004, verify_cp005, verify_cp006, verify_cp007, verify_cp008, verify_cp009, verify_cp010, verify_cp011, verify_cp012, verify_results
from prototypes.build_identity import verdict
from prototypes.cutover import collect_leftovers, schema_signature, verify_record
from prototypes.activation import activate
from prototypes.normalize_sdist import normalized


class VerificationTests(unittest.TestCase):
    def test_frozen_experimental_results_are_consistent(self):
        verify_results()

    def test_normalizer_rejects_link_before_writing_destination(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            source = root / "link-entry.tar.gz"
            with tarfile.open(source, "w:gz") as archive:
                entry = tarfile.TarInfo("package/link")
                entry.type = tarfile.SYMTYPE
                entry.linkname = "example"
                archive.addfile(entry)
            with self.assertRaises(ValueError):
                normalized(source, root / "destination.tar.gz", 1700000000)
            self.assertFalse((root / "destination.tar.gz").exists())

    def test_unknown_build_is_not_activated(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            with self.assertRaises(KeyError):
                activate(root, "unlisted", approved_fixtures(), 1, 1)
            self.assertFalse((root / "active.json").exists())

    def test_incompatible_schema_preserves_active_identity(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "old.payload").write_bytes(b"fixture A")
            (root / "schema-only.payload").write_bytes(b"fixture C")
            activate(root, "old", approved_fixtures(), 1, 1)
            with self.assertRaises(ValueError):
                activate(root, "schema-only", approved_fixtures(), 1, 1)
            self.assertEqual(json.loads((root / "active.json").read_bytes())["name"], "old")


    def test_cp004_evidence_is_consistent(self):
        verify_cp004()

    def test_cutover_record_detects_tampered_file(self):
        from base64 import urlsafe_b64encode
        from hashlib import sha256
        with TemporaryDirectory() as scratch:
            site = Path(scratch)
            (site / "pkg").mkdir()
            (site / "pkg" / "a.py").write_bytes(b"x = 1\n")
            digest = urlsafe_b64encode(sha256(b"x = 1\n").digest()).decode().rstrip("=")
            (site / "pkg-1.dist-info").mkdir()
            (site / "pkg-1.dist-info" / "RECORD").write_text(f"pkg/a.py,sha256={digest},6\npkg-1.dist-info/RECORD,,\n")
            self.assertEqual(verify_record(site), 1)
            (site / "pkg" / "a.py").write_bytes(b"x = 2\n")
            with self.assertRaises(SystemExit):
                verify_record(site)

    def test_schema_signature_absent_database(self):
        self.assertIsNone(schema_signature(Path("/nonexistent/coordination.sqlite")))


    def test_cp005_evidence_is_consistent(self):
        verify_cp005()

    def test_identity_verdict_distinguishes_same_version(self):
        published = {"version": "0.7.0a2", "payload": "a"}
        self.assertEqual(verdict(published, {"version": "0.7.0a2", "payload": "a"}), "MATCH")
        self.assertEqual(verdict(published, {"version": "0.7.0a2", "payload": "b"}), "SAME_VERSION_DIFFERENT_PAYLOAD")
        self.assertEqual(verdict(published, {"version": "0.7.0a2", "payload": "a", "record_ok": False}), "TAMPERED_LOCAL")
        self.assertEqual(verdict(published, {"version": "0.6.1", "payload": "a"}), "OTHER_VERSION")

    def test_cp006_evidence_is_consistent(self):
        verify_cp006()

    def test_leftover_collection_keeps_live_release(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "releases" / "0.6.1").mkdir(parents=True)
            (root / "releases" / ".stage-x-1" / "site").mkdir(parents=True)
            (root / "current").symlink_to(Path("releases") / "0.6.1")
            (root / ".current-7").symlink_to(Path("releases") / "0.6.1")
            removed = collect_leftovers(root)
            self.assertEqual(sorted(removed), [".current-7", "releases/.stage-x-1"])
            self.assertTrue((root / "releases" / "0.6.1").is_dir())
            self.assertEqual(str((root / "current").readlink()), "releases/0.6.1")

    def test_cp007_evidence_is_consistent(self):
        verify_cp007()

    def test_lazy_init_rewrites_guarded_block(self):
        from experiments.patch_lab import lazy_init
        text = ("x = 1\ntry:\n    from .manifest_auth import (\n        A,\n        B,\n    )\n"
                "    from .openrouter import (\n        C as D,\n    )\nexcept ImportError:\n    # optional\n    pass\n")
        new, count = lazy_init(text)
        self.assertEqual(count, 3)
        self.assertIn('"D": ("openrouter", "C")', new)
        self.assertNotIn("except ImportError", new)
        compile(new, "init", "exec")

    def test_cp008_evidence_is_consistent(self):
        verify_cp008()

    def test_cp009_evidence_is_consistent(self):
        verify_cp009()

    def test_cp010_evidence_is_consistent(self):
        verify_cp010()

    def test_cp011_evidence_is_consistent(self):
        verify_cp011()

    def test_cp012_evidence_is_consistent(self):
        verify_cp012()

    def test_schema_guard_refuses_newer_epoch(self):
        import sqlite3
        import tempfile
        from prototypes import schema_guard as g
        with tempfile.TemporaryDirectory() as tmp:
            sqlite3.connect(Path(tmp) / "coordination.sqlite").execute("CREATE TABLE t(a)").connection.commit()
            g.stamp(tmp, 5)
            with self.assertRaises(g.SchemaRefused):
                g.enforce(tmp, 4)
            self.assertEqual(g.enforce(tmp, 5)["epoch"], 5)

if __name__ == "__main__":
    unittest.main()
