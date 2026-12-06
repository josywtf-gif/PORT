#!/usr/bin/env python3
"""Compile the actual materialized command parser helpers with bounds checks."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "nxnative/dm/host/hle_audren.c").read_text()
start = source.index("static int g_sink_id = ")
end = source.index("// A renderer at 32 kHz", start)
helpers = source[start:end]
program = r"""
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
"""
program += helpers + r"""
static void put16(uint8_t *p, uint16_t v) { memcpy(p, &v, 2); }
static void put32(uint8_t *p, uint32_t v) { memcpy(p, &v, 4); }
int main(void) {
    uint8_t storage[0x149] = {0};
    uint8_t *q = storage + 1; // deliberately unaligned
    g_hdr6 = 1;
    put32(q, 0xcafebabeu); put16(q+4, 0x130); put16(q+6, 0xf);
    put32(q+0x120, 2);
    assert(cmd_ok(q, q+0x130) && cmd_id(q)==0xf);
    assert(port_sink_shape(q, 0x130, 1));
    assert(!port_sink_shape(q, 0x130, 0));
    assert(!cmd_ok(q, q+0x12f));
    assert(!cmd_ok(q, q+8));
    put32(q+0x120, 7);
    assert(!port_sink_shape(q, 0x130, 1));
    put16(q+4, 0);
    assert(!cmd_ok(q, q+0x130));
    memset(q, 0, 0x148);
    g_hdr6=0; put32(q, 0xcafebabeu); put16(q+6, 0x148);
    q[5]=0x13; put32(q+0x130, 2);
    assert(cmd_ok(q,q+0x148) && port_sink_shape(q,0x148,0));
    g_hdr21=1; put16(q+2,0x140); q[1]=0x14; put32(q+0x128,2);
    assert(cmd_ok(q,q+0x140) && port_sink_shape(q,0x140,0));
    assert(!cmd_ok(q,q+0x13f));
    return 0;
}
"""
with tempfile.TemporaryDirectory() as work:
    src = Path(work)/"bounds.c"
    binary = Path(work)/"bounds"
    src.write_text(program)
    subprocess.run(["cc", "-std=c11", "-O1", "-fsanitize=undefined",
        "-fno-sanitize-recover=all", str(src), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print("Audio command bounds: legacy and modern layouts passed")
