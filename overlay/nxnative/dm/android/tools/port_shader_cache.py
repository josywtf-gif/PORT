"""Content-addressed, atomic cache of translator passes; final parity passes still run."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile
import shader_products

MAX_ITEM = 64 * 1024**2
MAX_CACHE = 2 * 1024**3

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""): h.update(block)
    return h.hexdigest()

def validator_path(tools=None):
    options = []
    if tools: options.append(Path(tools) / "spirv-val")
    if os.environ.get("NX2A_TOOLCHAIN"): options.append(Path(os.environ["NX2A_TOOLCHAIN"]) / "bin/spirv-val")
    if os.environ.get("PORT_SPIRV_VAL"): options.append(Path(os.environ["PORT_SPIRV_VAL"]))
    if found := shutil.which("spirv-val"): options.append(Path(found))
    for p in options:
        if p.is_file() and os.access(p, os.X_OK): return str(p)
    return None

def validate_module(path, tools=None):
    validator = validator_path(tools)
    if not validator: raise ValueError("spirv-val is unavailable")
    result = subprocess.run([validator, "--target-env", "vulkan1.1", str(path)], capture_output=True, text=True, errors="replace", timeout=60)
    if result.returncode: raise ValueError("spirv-val: " + (result.stderr or result.stdout)[-1500:])

class TranslationCache:
    def __init__(self, root, xlate, script):
        self.root = Path(root)
        h = hashlib.sha256()
        for p in sorted(Path(xlate).parent.rglob("*")):
            if p.is_file() and p.suffix in (".dll", ".so", ".json", ".exe"):
                h.update(str(p.relative_to(Path(xlate).parent)).encode()); h.update(bytes.fromhex(digest(p)))
        h.update(bytes.fromhex(digest(script)))
        h.update(bytes.fromhex(digest(__file__)))
        self.chain = h.hexdigest()
        self.root = self.root / self.chain
        self.root.mkdir(parents=True, exist_ok=True)

    def signature(self, job):
        job = dict(job)
        job["code"] = digest(job["code"])
        return hashlib.sha256(json.dumps(job, sort_keys=True, separators=(",",":")).encode()).hexdigest()

    def restore(self, sig, key, work, stage):
        src = self.root / (sig + ".zip")
        if not src.is_file(): return False
        work = Path(work)
        try:
            with zipfile.ZipFile(src) as z:
                if sorted(z.namelist()) != ["reflection", "spirv"] or sum(i.file_size for i in z.infolist()) > MAX_ITEM: raise ValueError("invalid cache entry")
                for name, suffix in (("spirv",".spv"),("reflection",".res.json")):
                    (work / (key+suffix)).write_bytes(z.read(name))
            if shader_products.output(work, key, stage) is None: raise ValueError("empty cache entry")
            os.utime(src, None)
            return True
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            for suffix in (".spv",".res.json"): (work/(key+suffix)).unlink(missing_ok=True)
            src.unlink(missing_ok=True)
            return False

    def store(self, sig, key, work, stage):
        work = Path(work)
        try:
            if shader_products.output(work,key,stage) is None: return
            paths = [work/(key+".spv"),work/(key+".res.json")]
            if sum(p.stat().st_size for p in paths)>MAX_ITEM: return
            # Cache is optional. Do not consume the last space needed by the game.
            if shutil.disk_usage(self.root).free < 1024**3: return
            fd, name = tempfile.mkstemp(prefix=sig+".",suffix=".part",dir=self.root)
            os.close(fd)
            try:
                with zipfile.ZipFile(name,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
                    for p,n in zip(paths,("spirv","reflection")): z.write(p,n)
                os.replace(name,self.root/(sig+".zip"))
            finally: Path(name).unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError): return

    def prune(self):
        try:
            entries = sorted((p.stat().st_mtime,p.stat().st_size,p) for p in self.root.parent.glob("*/*.zip"))
            total = sum(n for _,n,_ in entries)
            for _,n,p in entries:
                if total <= MAX_CACHE: break
                p.unlink(missing_ok=True); total -= n
        except OSError: pass
