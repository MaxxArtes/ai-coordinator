"""CORRECTIO DEF-03 (Linux). Latency test passes with patches/def03_process_group_wait.patch.
The survivor test is the ACCEPTANCE criterion for integrating the subreaper shim: it fails on alpha.2 and on the
current patch set by design, and is skipped unless CORRECTIO_DEF03_ACCEPTANCE=1."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "labs"))
import def03_tree_lab as lab  # noqa: E402


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux /proc required")
class TestDef03(unittest.TestCase):
    def test_terminate_does_not_wait_for_unreaped_leader(self):
        with tempfile.TemporaryDirectory() as d:
            r = lab.trial(False, d, 4.0)
        self.assertLess(r["terminate_s"], 0.5)
        self.assertFalse(r["survivors"]["same_group"])

    @unittest.skipUnless(os.environ.get("CORRECTIO_DEF03_ACCEPTANCE") == "1", "acceptance for shim integration")
    def test_no_descendant_survives_product_terminate(self):
        with tempfile.TemporaryDirectory() as d:
            r = lab.trial(False, d, 4.0)
        self.assertEqual(r["survivors"], {"same_group": False, "setsid_escapee": False, "double_fork_daemon": False})


if __name__ == "__main__":
    unittest.main()
