#!/usr/bin/env python3
"""Exercise the actual patched publication and SDK selection functions."""
import ast
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

root = Path(sys.argv.pop(1))

def functions(relative, names, namespace):
    source = ast.parse((root / relative).read_text())
    selected = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(selected) == len(names)
    exec(compile(ast.Module(body=selected, type_ignores=[]), relative, "exec"), namespace)
    return namespace

publisher = functions("nxnative/scripts/build_ipa_from_nsp.py", {"rmtree", "recover_swap", "swap_in"},
                      dict(Path=Path, os=os, shutil=shutil, time=time))
sdk_identity = functions("nxnative/dm/games/profile_guess.py", {"sdk_identity"}, {})["sdk_identity"]

class Transactions(unittest.TestCase):
    def test_existing_product_survives_failed_publish(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            old, new = root/"live", root/"new"
            old.mkdir(); new.mkdir()
            (old/"data").write_text("old")
            (new/"data").write_text("new")
            replace = os.replace
            def fail_candidate(src, dst):
                if Path(src) == new and Path(dst) == old:
                    raise OSError("injected publication failure")
                return replace(src, dst)
            with patch.object(os, "replace", side_effect=fail_candidate):
                with self.assertRaises(OSError):
                    publisher["swap_in"](new, old)
            self.assertEqual((old/"data").read_text(), "old")
            self.assertEqual((new/"data").read_text(), "new")
            publisher["swap_in"](new, old)
            self.assertEqual((old/"data").read_text(), "new")
            self.assertFalse((root/"live.port-rollback").exists())

    def test_interrupted_rename_recovers_old_product(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            live = root/"live"
            backup = root/"live.port-rollback"
            backup.mkdir()
            (backup/"saves").write_text("preserved")
            publisher["recover_swap"](live)
            self.assertEqual((live/"saves").read_text(), "preserved")
            self.assertFalse(backup.exists())

    def test_sdk_uses_actual_sdk_module(self):
        self.assertEqual(sdk_identity({"sdk":{"16_2_0"},"main":{"3_5_1"},"subsdk0":{"4_4_0"}}), (16,"sdk"))
        self.assertEqual(sdk_identity({"sdk":{"3_5_1"},"main":{"16_2_0"}}), (3,"sdk"))
        self.assertEqual(sdk_identity({"sdk":{"6_0_0","16_2_0"}}), (0,"ambiguous"))
        self.assertEqual(sdk_identity({"main":{"10_4_0"}}), (10,"main"))
        self.assertEqual(sdk_identity({"subsdk0":{"8_0_0"}}), (0,"unknown"))

if __name__ == "__main__":
    unittest.main()
