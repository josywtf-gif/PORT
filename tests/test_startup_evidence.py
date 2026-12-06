#!/usr/bin/env python3
"""Regression checks against the materialized PORT source."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
root = Path(sys.argv.pop(1))
sys.path.insert(0, str(root / "porter"))
import port_shader_preflight as pre

class Startup(unittest.TestCase):
    def evidence(self, content):
        with tempfile.TemporaryDirectory() as work:
            p = Path(work) / "probe.log"
            p.write_text(content)
            return pre.startup_evidence(p)

    def test_present_does_not_hide_crash(self):
        frames, fatal, mapping, failed = self.evidence(
            "PORT_PREFLIGHT_PRESENT 120\n[dm] CRASH sig=11 addr=0 pc=sdk+0x2ae738\n")
        self.assertEqual(frames, 120)
        self.assertIn("sdk+0x2ae738", fatal)
        self.assertFalse(mapping or failed)

    def test_rejected_mapping_after_present(self):
        self.assertIn("non-contiguous", self.evidence(
            "PORT_PREFLIGHT_PRESENT 120\n[RED] MapVirtual: non-contiguous mapping\n")[2])

    def test_invalid_mapping_and_audio_fail_closed(self):
        _, fatal, mapping, failed = self.evidence(
            "PORT_MAP_RANGE_INVALID\nPORT_AUDREN_ABI_UNVERIFIED\nPORT_PREFLIGHT_CAPTURE_LIMIT\n")
        self.assertTrue(fatal and mapping and failed)

    def test_retry_is_bounded_and_not_published_on_crash(self):
        with tempfile.TemporaryDirectory() as work:
            log = Path(work) / "start.log"
            def capture(*args, **kwargs):
                where = Path(args[7])
                if where == log:
                    where.write_text("MapVirtual: non-contiguous mapping\n")
                else:
                    where.write_text("CRASH sig=11 addr=0\n")
                raise ValueError("failed")
            with patch.object(pre, "capture", side_effect=capture) as mocked:
                with self.assertRaises(ValueError):
                    pre.recover_capture(None,None,None,None,None,None,None,log,{})
                self.assertEqual(mocked.call_count, 2)

    def test_real_capture_rejects_mapping_even_after_present(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            host = root / "host"
            host.write_text("#!/bin/sh\necho 'PORT_PREFLIGHT_PRESENT 120'\necho 'MapVirtual: non-contiguous mapping'\n")
            with self.assertRaisesRegex(ValueError, "non-contiguous"):
                pre.capture(host, root/"patched", root/"romfs", None, root/"table",
                    root/"captures", root/"temp", root/"probe.log", {}, require_present=True)

    def test_plain_success_keeps_existing_profile(self):
        with patch.object(pre, "capture", return_value=(0,"ok")):
            self.assertEqual(pre.recover_capture(None,None,None,None,None,None,None,
                Path("start.log"),{"DM_PORT_SPARSE_RETRY":"1"}), (0,"ok",{}))

if __name__ == "__main__":
    unittest.main()
