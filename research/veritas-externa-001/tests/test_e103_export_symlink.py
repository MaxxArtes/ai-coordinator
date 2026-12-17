"""DUET-103 / P-E103: o pacote de continuidade não segue link simbólico plantado no projeto."""
import os
import pathlib
import tempfile
import unittest

from ai_coordinator.api import Coordinator


class E103(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="t103_")
        self.base = pathlib.Path(self._tmp.name)
        self.proj = self.base / "proj"
        self.home = self.base / "home"
        self.proj.mkdir()
        self.home.mkdir()
        self.c = Coordinator(self.base / "data")
        self.t = self.c.new_task(self.proj, "tarefa do pacote")

    def tearDown(self):
        self.c.close()
        self._tmp.cleanup()

    def test_01_link_to_user_file_is_replaced_not_followed(self):
        user = self.home / "notas.txt"
        user.write_text("anotacoes\n")
        (self.proj / "HANDOFF.md").symlink_to(user)
        self.c.export_context(self.t["id"], self.proj / "HANDOFF.md")
        self.assertEqual(user.read_text(), "anotacoes\n")
        dest = self.proj / "HANDOFF.md"
        self.assertFalse(dest.is_symlink())
        self.assertTrue(dest.read_text().startswith("# Pacote de continuidade"))

    def test_02_parent_link_inside_project_refused(self):
        (self.proj / "handoff").symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.c.export_context(self.t["id"], self.proj / "handoff" / "ctx.md")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_03_dangling_link_creates_nothing_outside(self):
        (self.proj / "HANDOFF.md").symlink_to(self.home / "novo")
        self.c.export_context(self.t["id"], self.proj / "HANDOFF.md")
        self.assertFalse((self.home / "novo").exists())
        self.assertTrue((self.proj / "HANDOFF.md").is_file())

    def test_04_checkpoint_text_never_reaches_outside_file(self):
        t = self.c.checkpoint(self.t["id"], self.t["revision"], {"pending": ["conferir $(touch x) depois"]})
        rc = self.home / "rc"
        rc.write_text("# rc\n")
        (self.proj / "HANDOFF.md").symlink_to(rc)
        self.c.export_context(t["id"], self.proj / "HANDOFF.md")
        self.assertEqual(rc.read_text(), "# rc\n")

    def test_05_control_plain_destination(self):
        res = self.c.export_context(self.t["id"], self.proj / "HANDOFF.md")
        text = (self.proj / "HANDOFF.md").read_text()
        self.assertTrue(text.startswith("# Pacote de continuidade"))
        self.assertEqual(pathlib.Path(res["file"]), self.proj / "HANDOFF.md")

    def test_06_links_outside_project_still_allowed(self):
        real = self.base / "real"
        real.mkdir()
        (self.base / "atalho").symlink_to(real, target_is_directory=True)
        self.c.export_context(self.t["id"], self.base / "atalho" / "ctx.md")
        self.assertTrue((real / "ctx.md").is_file())

    def test_07_reexport_overwrites_regular_file(self):
        dest = self.proj / "HANDOFF.md"
        dest.write_text("velho")
        self.c.export_context(self.t["id"], dest)
        self.assertNotIn("velho", dest.read_text())

    def test_08_characters_match_written_text(self):
        t = self.c.checkpoint(self.t["id"], self.t["revision"],
                              {"pending": ["token=ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"]})
        res = self.c.export_context(t["id"], self.proj / "HANDOFF.md")
        self.assertEqual(res["characters"], len((self.proj / "HANDOFF.md").read_text()))

    def test_09_no_temporary_files_left(self):
        self.c.export_context(self.t["id"], self.proj / "HANDOFF.md")
        self.assertEqual(sorted(p.name for p in self.proj.iterdir()), ["HANDOFF.md"])

    def test_10_project_reached_through_link_still_works(self):
        link = self.base / "proj_link"
        link.symlink_to(self.proj, target_is_directory=True)
        c2t = self.c.new_task(link, "tarefa pelo link")
        self.c.export_context(c2t["id"], link / "HANDOFF.md")
        self.assertTrue((self.proj / "HANDOFF.md").is_file())

    def test_11_nested_link_inside_project_refused(self):
        (self.proj / "docs").mkdir()
        (self.proj / "docs" / "out").symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.c.export_context(self.t["id"], self.proj / "docs" / "out" / "sub" / "ctx.md")
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
