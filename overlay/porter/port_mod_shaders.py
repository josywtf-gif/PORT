"""Audit selected RomFS overlay resources using the same split readers as the compiler."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

def bundle_keys(bundle):
    with Path(bundle).open("rb") as f:
        magic, version, count = struct.unpack("<4sII", f.read(12))
        if magic != b"DMSV" or version not in (1,2): raise ValueError("invalid shader bundle")
        result = {}
        for _ in range(count):
            key, stage, *_ = struct.unpack("<Q6I", f.read(32))
            result[f"{key:016x}"] = stage
        return result

def compare(table, bundle):
    known = bundle_keys(bundle)
    stages = {"vertex":0,"pixel":1,"geometry":2,"hull":3,"domain":4,"compute":5}
    missing = set(); found = set()
    for line in Path(table).read_text(encoding="utf-8").splitlines():
        c = line.split("\t")
        if len(c) >= 5 and c[0].endswith(".bin"):
            found.add(c[3])
            if known.get(c[3]) != stages[c[2]]: missing.add(c[3])
    if missing:
        raise ValueError(f"{len(missing)} new or incompatible mod shaders; APK not exported: {', '.join(sorted(missing)[:10])}")
    return len(found)

def audit(mod, bundle, tid, dm, jobs):
    mod = Path(mod)
    if not mod.is_dir(): raise ValueError("selected mod folder is missing")
    if "," in str(mod): raise ValueError("mod path contains a comma")
    # Reject symlinks before the readers traverse the tree.
    for folder, dirs, names in os.walk(mod, followlinks=False):
        for name in dirs + names:
            if (Path(folder)/name).is_symlink(): raise ValueError("symbolic link in selected mods")
    with tempfile.TemporaryDirectory(prefix="port-mod-shaders-") as tmp:
        tmp=Path(tmp); table=tmp/"map.tsv"; log=tmp/"scan.log"
        env=dict(os.environ,DM_GAME=tid,J=str(max(1,min(2,jobs))))
        for k in ("DM_SPLIT_AOC","DM_GLSLC_CAPTURE","DM_UE_SHADERS","DM_SHADER_SPILL_DIR","DM_OODLE_HOST"):
            env.pop(k,None)
        command=[sys.executable,str(dm/"gfx/tools/shader_split.py"),str(mod),"-",str(tmp/"pkg"),str(table),str(tmp/"facts.tsv"),str(tmp/"pairs.tsv")]
        with log.open("w") as out:
            run=subprocess.run(command,env=env,stdout=out,stderr=subprocess.STDOUT)
        if run.returncode:
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-4096))
                tail=f.read().decode("utf-8","replace")
            raise ValueError("mod shader scan failed: "+tail)
        return compare(table,bundle)
