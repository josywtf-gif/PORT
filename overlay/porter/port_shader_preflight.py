"""A short isolated null-renderer launch, before shader translation (not a gameplay test)."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess

def package_inventory(pkg, table):
    import sys
    tools = Path(__file__).resolve().parents[1] / "nxnative/dm/android/tools"
    sys.path.insert(0,str(tools))
    try:
        from port_shader_inventory import inventory
        loc, missing, _ = inventory(pkg, table)
        return set(loc), missing
    finally:
        sys.path.pop(0)

def capture(host, patched, romfs, aoc, table, dest, work, log, base_env, known=None):
    work, dest = Path(work), Path(dest)
    shutil.rmtree(work, ignore_errors=True)
    incoming = work / "incoming"
    for p in (incoming, work/"save", work/"temp", dest):
        p.mkdir(parents=True, exist_ok=True)
    # The profile may declare keys absent from the actual extraction. Do not filter them out.
    if known is None: known = set()
    env = dict(base_env)
    for k in ("LD_LIBRARY_PATH", "DM_NVN_SHDUMP", "DM_GLSLC_CAPTURE", "DM_AOC_DIR", "DM_SYSDATA"):
        env.pop(k, None)
    env.update(DM_ROOT=str(work), DM_ROMFS=str(romfs), DM_SAVE=str(work/"save"),
               DM_TEMP=str(work/"temp"), DM_NVN_SHMAP=str(table),
               PORT_SHADER_CAPTURE_DIR=str(incoming))
    if aoc and Path(aoc).is_dir(): env["DM_AOC_DIR"] = str(aoc)
    detail = ""
    try:
        os.chmod(host, 0o755)
        with Path(log).open("w") as out:
            p = subprocess.Popen([str(host), str(patched)], env=env, stdout=out, stderr=subprocess.STDOUT)
            try:
                status = p.wait(timeout=35)
                if status: detail = f"headless launch exited {status}; see {log.name}"
            except subprocess.TimeoutExpired:
                p.terminate()
                try: p.wait(timeout=5)
                except subprocess.TimeoutExpired: p.kill(); p.wait()
            finally:
                if p.poll() is None: p.kill(); p.wait()
        count = 0
        for f in sorted(incoming.glob("*.bin")):
            if not re.fullmatch(r"[0-9a-f]{16}", f.stem) or f.stem in known: continue
            if f.stat().st_size > 16*1024*1024+0x880+12: continue
            b = f.read_bytes()
            if len(b) < 12 or b[:4] != b"DMSC": continue
            nc, nk = struct.unpack_from("<2I", b, 4)
            if not 0x760 <= nc <= 0x880 or not nk or len(b) != 12+nc+nk or b[12:16] != bytes.fromhex("34127698"): continue
            if hashlib.sha256(b[12:]).hexdigest()[:16] != f.stem: continue
            target = dest/f.name
            if not target.is_file() or target.read_bytes() != b:
                partial = dest/(f.name+".partial")
                partial.write_bytes(b); partial.replace(target)
                count += 1
        return count, detail
    finally:
        shutil.rmtree(work, ignore_errors=True)
