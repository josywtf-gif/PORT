"""Atomic, content-addressed translator checkpoints, independent of temporary job paths."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

def validator_path(tools=None):
    candidates = []
    if tools: candidates.append(Path(tools) / "spirv-val")
    if os.environ.get("NX2A_TOOLCHAIN"): candidates.append(Path(os.environ["NX2A_TOOLCHAIN"]) / "bin/spirv-val")
    if os.environ.get("NX2A_REPO"): candidates.append(Path(os.environ["NX2A_REPO"]) / "toolchain/bin/spirv-val")
    if shutil.which("spirv-val"): candidates.append(Path(shutil.which("spirv-val")))
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK): return str(path.resolve())
    raise ValueError("PORT: spirv-val not available; update the PORT build tools")

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024*1024), b""): h.update(b)
    return h.hexdigest()

class TranslationCache:
    def __init__(self, root, translator, dotnet):
        self.root = Path(root)
        h = hashlib.sha256(b"PORT shader checkpoints v1")
        for p in sorted(Path(translator).parent.rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(Path(translator).parent)).encode())
                h.update(digest(p).encode())
        runtime = shutil.which(str(dotnet)) or str(dotnet)
        if Path(runtime).is_file(): h.update(digest(runtime).encode())
        self.root = self.root / h.hexdigest()
        self.root.mkdir(parents=True, exist_ok=True)

    def entry(self, job):
        args = dict(job)
        args["code"] = digest(args["code"])
        return self.root / hashlib.sha256(json.dumps(args, sort_keys=True, separators=(",",":")).encode()).hexdigest()

    def restore(self, job, work, stage, validate):
        path = self.entry(job)
        try:
            meta = json.loads((path/"check.json").read_text())
            for suffix in (".spv", ".res.json"):
                source = path/("result"+suffix)
                if digest(source) != meta[suffix]: raise ValueError("bad checkpoint digest")
                shutil.copyfile(source, Path(work)/(job["key"]+suffix))
            if validate(work,job["key"],stage) is None: raise ValueError("missing checkpoint")
            return True
        except (OSError, ValueError, KeyError, TypeError):
            for suffix in (".spv", ".res.json"): (Path(work)/(job["key"]+suffix)).unlink(missing_ok=True)
            return False

    def store(self, job, work, stage, validate):
        try:
            if validate(work,job["key"],stage) is None: return
            path = self.entry(job)
            if path.exists(): shutil.rmtree(path)
            with tempfile.TemporaryDirectory(prefix=".shader-",dir=self.root) as tmp:
                stage_dir = Path(tmp)/"entry"; stage_dir.mkdir()
                meta = {}
                for suffix in (".spv", ".res.json"):
                    target = stage_dir/("result"+suffix)
                    shutil.copyfile(Path(work)/(job["key"]+suffix), target)
                    meta[suffix] = digest(target)
                (stage_dir/"check.json").write_text(json.dumps(meta))
                os.replace(stage_dir,path)
        except (OSError, ValueError, KeyError, TypeError):
            return  # cache failure never invalidates successful translation
