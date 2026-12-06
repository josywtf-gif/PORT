#!/usr/bin/env python3
"""Regression checks against the materialized PORT source."""
from pathlib import Path
import sys
import re
import subprocess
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

    def test_sdk3_movie_constructor_abi(self):
        source = (root / "nxnative/dm/host/hle_movie.c").read_text()
        adapters = []
        for variant in ("C1", "C2"):
            symbol = "_ZN5movie7Decoder" + variant + "ENS_11DecoderTypeENS_19DecoderOutputFormatE"
            self.assertEqual(source.count('HLE_FORCE("' + symbol + '"'), 1)
            match = re.search(r'HLE_FORCE\("' + re.escape(symbol) +
                r'".*?\n\}', source, re.S)
            self.assertIsNotNone(match)
            adapters.append(match.group())
        # Compile and call the real adapter bodies against a recording host
        # constructor, checking self, codec, output and deterministic defaults.
        harness = r"""
#include <assert.h>
static void **got_self;
static int got_type, got_fmt, got_mode, got_prio, calls;
static void h_movie_Decoder(void **self, int type, int fmt, int mode, int prio) {
    got_self = self; got_type = type; got_fmt = fmt;
    got_mode = mode; got_prio = prio; ++calls;
}
#define HLE_FORCE(symbol, why, ret, fn, ...) static ret fn(__VA_ARGS__)
""" + "\n".join(adapters) + r"""
int main(void) {
    void *obj[2] = {0};
    h_movie_Decoder3C1(obj, 1, 4);
    assert(calls == 1 && got_self == obj && got_type == 1 && got_fmt == 4);
    assert(got_mode == 0 && got_prio == 0);
    h_movie_Decoder3C2(obj, 3, 4);
    assert(calls == 2 && got_self == obj && got_type == 3 && got_fmt == 4);
    assert(got_mode == 0 && got_prio == 0);
    h_movie_Decoder3C1(obj, 1, 3);
    assert(calls == 3 && got_type == 1 && got_fmt == 4);
    assert(got_mode == 0 && got_prio == 0);
    h_movie_Decoder3C2(obj, 1, 3);
    assert(calls == 4 && got_type == 1 && got_fmt == 4);
    assert(got_mode == 0 && got_prio == 0);
    h_movie_Decoder3C1(obj, 4, 1);
    assert(calls == 5 && got_type == 4 && got_fmt == 1);
    assert(got_mode == 0 && got_prio == 0);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "movie_abi.c"
            exe = Path(work) / "movie_abi"
            src.write_text(harness)
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_packed_movie_rgba_frame_bounds_and_black_alpha(self):
        source = (root / "nxnative/dm/host/hle_movie.c").read_text()
        start = source.index("static size_t port_movie_frame_bytes(")
        end = source.index("static void md_format(", start)
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define MD_FMT_ABGR 3
#define MD_FMT_NV12 4
""" + source[start:end] + r"""
int main(void) {
    assert(port_movie_frame_bytes(3, 1920, 1080) == 8294400);
    assert(port_movie_frame_bytes(4, 1920, 1080) == 3110400);
    assert(port_movie_frame_bytes(4, 1280, 720) == 1382400);
    assert(port_movie_frame_bytes(3, 0, 1) == 0);
    assert(port_movie_frame_bytes(3, -1, 1) == 0);
    assert(port_movie_frame_bytes(3, 2147483647, 2) == 0);
    assert(port_movie_frame_bytes(3, 2147483647, 1) == 0);
    assert(port_movie_frame_bytes(4, 2147483647, 1) == 0);
    assert(port_movie_frame_bytes(99, 2, 2) == 0);
    uint8_t bytes[10]; memset(bytes, 0x55, sizeof bytes);
    port_movie_black_rgba(bytes + 1, 8);
    assert(bytes[0] == 0x55 && bytes[9] == 0x55);
    for (int i = 0; i < 8; ++i) assert(bytes[i + 1] == (i % 4 == 3 ? 255 : 0));
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "movie_rgba.c"
            exe = Path(work) / "movie_rgba"
            src.write_text(harness)
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_movie_ambiguous_avcc_length_prefix(self):
        source = (root / "nxnative/dm/android/movie_avc.c").read_text()
        start = source.index("static size_t next_sc(")
        end = source.index("static void ps_only(", start)
        harness = r"""
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
#include <assert.h>
""" + source[start:end] + r"""
static void record(void *ctx, const uint8_t *nal, size_t len) {
    size_t *got = ctx;
    assert(nal[0] == 0x65);
    *got = len;
}
int main(void) {
    uint8_t avcc[304] = {0, 0, 1, 44, 0x65};
    memset(avcc + 5, 0x55, sizeof avcc - 5);
    uint8_t annexb[] = {0, 0, 0, 1, 0x65, 0x55};
    uint8_t invalid[] = {0, 0, 1, 44, 0x65};
    size_t got = 0;
    assert(port_movie_avcc_unit(avcc, sizeof avcc));
    assert(!port_movie_avcc_unit(annexb, sizeof annexb));
    assert(!port_movie_avcc_unit(invalid, sizeof invalid));
    assert(setenv("PORT_MOVIE_SOFTWARE_AVC", "1", 1) == 0);
    each_nal(avcc, sizeof avcc, record, &got);
    assert(got == 300);
    got = 0;
    each_nal(annexb, sizeof annexb, record, &got);
    assert(got == 2);
    assert(unsetenv("PORT_MOVIE_SOFTWARE_AVC") == 0);
    got = 0;
    each_nal(annexb, sizeof annexb, record, &got);
    assert(got == 2);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "movie_nal.c"
            exe = Path(work) / "movie_nal"
            src.write_text(harness)
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_verified_shader_buffer_evidence_is_scoped_and_preserves_profile(self):
        import ast
        source = (root / "nxnative/dm/android/tools/shader_vk.py").read_text()
        tree = ast.parse(source)
        job = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "job_for")
        i = next(i for i, n in enumerate(job.body) if isinstance(n, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "port_tex_evidence" for t in n.targets))
        compiled = compile(ast.Module(body=job.body[i:i+2], type_ignores=[]), "<shader evidence>", "exec")
        def apply(key, facts):
            local = {"key": key, "j": facts}
            exec(compiled, {}, local)
            return local["j"]
        self.assertEqual(apply("64414a4bc65d8c8d", {"tex": {"1": "2D"}})["tex"],
                         {"1": "2D", "3": "buffer", "4": "buffer"})
        self.assertEqual(apply("3be75ef360d1ab54", {"tex": {}})["tex"], {"0": "buffer"})
        self.assertEqual(apply("6d87d48e86bd7f3c", {"tex": {"2": "2D"}})["tex"],
                         {"0": "buffer", "1": "buffer", "2": "2D"})
        self.assertEqual(apply("6d87d48e86bd7f3c", {"tex": {"1": "2D"}})["tex"],
                         {"0": "buffer", "1": "2D"})
        self.assertEqual(apply("958a98f45f54c380", {"tex": {}})["tex"], {"0": "buffer"})
        self.assertEqual(apply("958a98f45f54c380", {"tex": {"0": "2D"}})["tex"], {"0": "2D"})
        self.assertEqual(apply("0123456789abcdef", {"tex": {}}), {"tex": {}})

    def test_plain_success_keeps_existing_profile(self):
        with patch.object(pre, "capture", return_value=(0,"ok")):
            self.assertEqual(pre.recover_capture(None,None,None,None,None,None,None,
                Path("start.log"),{"DM_PORT_SPARSE_RETRY":"1"}), (0,"ok",{}))

if __name__ == "__main__":
    unittest.main()
