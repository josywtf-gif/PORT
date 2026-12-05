import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
from porter.port_export_profile import profile_scope, host_error_detail


class ExportProfileTest(unittest.TestCase):
    def test_exact_pack_profile_wins_and_environment_restores(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            profile = root / "profile" / "0100CCF012E9A000"
            profile.mkdir(parents=True)
            (profile / "game.tsv").write_text("name\tTest\n")
            with patch.dict(os.environ, {"DM_GAMES_DIR": "old"}, clear=True):
                def unexpected(tid):
                    self.fail("imported profile must not override a bundled build")
                with self.assertRaises(RuntimeError):
                    with profile_scope(root, profile.name, unexpected):
                        self.assertEqual(os.environ["DM_GAMES_DIR"], str(profile.parent))
                        self.assertEqual(os.environ["DM_GAMES_FIRST"], "1")
                        raise RuntimeError("build failed")
                self.assertEqual(os.environ["DM_GAMES_DIR"], "old")
                self.assertNotIn("DM_GAMES_FIRST", os.environ)
                self.assertTrue((profile / "game.tsv").is_file())

    def test_legacy_fallback_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            copied = root / "copied"
            copied.mkdir()
            with profile_scope(root, "0100000000000000", lambda tid: copied):
                self.assertTrue(copied.is_dir())
            self.assertFalse(copied.exists())

    def test_diagnostic_keeps_actual_error(self):
        self.assertIn("no game profile", host_error_detail("no game profile\nCalledProcessError", ""))
        self.assertEqual(host_error_detail("", ""), "no output")


if __name__ == "__main__":
    unittest.main()
