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

def import_captures(folder, title, destination):
    title = str(title).upper()
    if not re.fullmatch(r"[0-9A-F]{16}", title):
        raise ValueError("Invalid title ID")
    archive = Path(folder) / f"PORT-shaders-{title}.zip"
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
