#!/usr/bin/env python3
"""Materialize PORT's pinned GPL upstream and apply reviewed source edits."""
import argparse
import base64
import shutil
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://github.com/zFitness/nx2arm.git"

def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)

def apply(root, patch_file):
    edits = json.loads(patch_file.read_text(encoding="utf-8"))
    pending = {}
    for rel, changes in edits.items():
        path = (root / rel).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError(f"Unsafe patch path: {rel}")
        src = path.read_text(encoding="utf-8")
        for change in changes:
            old, new = change["old"], change["replacement"]
            if src.count(old) != 1:
                raise ValueError(f"Expected exactly one patch anchor: {rel}: {old[:80]}")
            src = src.replace(old, new, 1)
        pending[path] = src
    for path, src in pending.items():
        path.write_text(src, encoding="utf-8")
    print(f"Applied {patch_file.name}: {len(pending)} source files", flush=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "work" / "upstream")
    args = parser.parse_args()
    dst = args.out.resolve()
    if dst.exists():
        raise SystemExit("Output already exists; choose a fresh directory")
    dst.parent.mkdir(parents=True, exist_ok=True)
    ref = (ROOT / "upstream.lock").read_text().strip()
    run("git", "init", str(dst))
    run("git", "remote", "add", "origin", UPSTREAM, cwd=dst)
    run("git", "fetch", "--depth=1", "origin", ref, cwd=dst)
    run("git", "checkout", "--detach", ref, cwd=dst)
    for spec in sorted((ROOT / "patches").glob("*.json")):
        try:
            apply(dst, spec)
        except (ValueError, OSError) as exc:
            raise RuntimeError(f"{spec.name}: {exc}") from exc
    for src in (ROOT / "overlay").rglob("*"):
        if src.is_file():
            target = dst / src.relative_to(ROOT / "overlay")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
    (dst / "port-debug.jks").write_bytes(base64.b64decode((ROOT / "signing/port-debug.jks.b64").read_text()))
    run("git", "add", "-A", cwd=dst)
    run("git", "add", "-f", "port-debug.jks", cwd=dst)
    run("git", "-c", "user.name=PORT build", "-c", "user.email=port-build@example.invalid", "commit", "-m", "Apply PORT source patches", cwd=dst)

if __name__ == "__main__":
    main()
