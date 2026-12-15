"""Independent regression controls for the laboratory's proposal and evidence."""
import json
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.activation_lab import approved_fixtures
from experiments.verify import verify_results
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


if __name__ == "__main__":
    unittest.main()
