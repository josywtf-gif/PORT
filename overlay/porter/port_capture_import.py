"""Import bounded, content-addressed runtime captures exported by a standalone PORT game."""
import hashlib
import os
from pathlib import Path
import re
import struct
import zipfile

MAX_FILE = 16 * 1024**2
MAX_TOTAL = 256 * 1024**2
MAX_COUNT = 8192

def import_archive(archive, title, destination):
    title = str(title).upper()
    if not re.fullmatch(r"[0-9A-F]{16}", title):
        raise ValueError("Invalid title ID")
    archive = Path(archive)
    if not archive.is_file():
        return 0
    destination = Path(destination)
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        names = {i.filename for i in infos}
        if len(infos) != len(names) or len(infos) > MAX_COUNT + 1 or sum(i.file_size for i in infos) > MAX_TOTAL + 16:
            raise ValueError("Invalid capture archive limits")
        if "title-id.txt" not in names or z.getinfo("title-id.txt").file_size != 16 or z.read("title-id.txt") != title.encode("ascii"):
            raise ValueError("Shader archive belongs to another game")
        # Validate all members before publishing any. Never extract paths from the ZIP.
        for i in infos:
            if i.filename == "title-id.txt":
                continue
            if not re.fullmatch(r"[0-9a-f]{16}\.bin", i.filename) or not 12 <= i.file_size <= MAX_FILE:
                raise ValueError("Invalid shader capture name or size")
            b = z.read(i)
            magic, nctl, ncode = struct.unpack_from("<4sII", b)
            if magic != b"DMSC" or nctl < 4 or ncode == 0 or 12+nctl+ncode != len(b) or b[12:16] != bytes.fromhex("34127698") or hashlib.sha256(b[12:]).hexdigest()[:16] != i.filename[:16]:
                raise ValueError("Invalid shader capture: " + i.filename)
        destination.mkdir(parents=True, exist_ok=True)
        count = 0
        for i in infos:
            if i.filename == "title-id.txt":
                continue
            target = destination / i.filename
            b = z.read(i)
            if target.is_file() and target.read_bytes() == b:
                continue
            temp = target.with_suffix(".partial")
            try:
                temp.write_bytes(b)
                os.replace(temp, target)
            finally:
                temp.unlink(missing_ok=True)
            count += 1
        return count

def shared_archives(title):
    """The standalone game's public recovery files; no ADB, no game-directory access."""
    title = str(title).upper()
    if not re.fullmatch(r"[0-9A-F]{16}", title):
        raise ValueError("Invalid title ID")
    root = Path(os.environ.get("PORT_SHARED_RECOVERY", "/storage/emulated/0/Download/PORT")) / title
    if not root.is_dir():
        return []
    archives = sorted(p for p in root.iterdir()
                      if p.is_file() and not p.is_symlink() and
                      re.fullmatch(r"PORT-shaders-" + title + r"-[0-9a-f]{16}(?: \\(\\d+\\))?\\.zip", p.name))
    # A game normally keeps only its latest complete snapshot. Bound stale copies.
    if len(archives) > 16 or sum(p.stat().st_size for p in archives) > 512*1024**2:
        raise ValueError("Too many shared recovery archives; remove stale duplicates")
    return archives

def import_captures(folder, title, destination):
    title = str(title).upper()
    if not re.fullmatch(r"[0-9A-F]{16}", title):
        raise ValueError("Invalid title ID")
    legacy = Path(folder) / f"PORT-shaders-{title}.zip"
    archives = ([legacy] if legacy.is_file() else []) + shared_archives(title)
    count = 0
    for archive in archives:
        count += import_archive(archive, title, destination)
    return count
