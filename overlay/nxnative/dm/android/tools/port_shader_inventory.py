"""Verify the split package against the actual NVN content keys, not table ordinals."""
import hashlib
import re
import struct
from pathlib import Path

def inventory(pkg, table):
    declared = {}
    for line in Path(table).read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) >= 5 and cols[0].endswith(".bin"):
            if not re.fullmatch(r"[0-9a-f]{16}", cols[3]):
                raise ValueError("invalid shader map key")
            declared.setdefault(cols[3], (cols[0], int(cols[1])))
    loc = {}
    for path in sorted(Path(pkg).glob("*.bin")):
        if path.name[:2] not in ("vs","ps","gs","hs","ds","cs"):
            raise ValueError(f"unknown shader package stage: {path.name}")
        size = path.stat().st_size
        with path.open("rb") as f:
            i = 0
            while f.tell() < size:
                head = f.read(0x38)
                if len(head) != 0x38 or head[:8] != b"BTCDBTCD":
                    raise ValueError(f"invalid shader record: {path.name}:{i}")
                nctl, ncode = struct.unpack_from("<2I", head, 0x28)
                if nctl < 0x760 or not ncode or nctl + ncode > size - f.tell() or nctl + ncode > 128*1024*1024:
                    raise ValueError(f"invalid shader record lengths: {path.name}:{i}")
                code = f.read(ncode); ctl = f.read(nctl)
                if ctl[:4] != bytes.fromhex("34127698"):
                    raise ValueError(f"invalid shader control: {path.name}:{i}")
                if b"BTCDBTCD" in code or b"BTCDBTCD" in ctl or bytes.fromhex("34127698") in code:
                    raise ValueError(f"ambiguous shader record: {path.name}:{i}")
                n = struct.unpack_from("<I", ctl, 0x20)[0]
                key = hashlib.sha256(ctl[:n if 0x760 <= n < 0x880 else 0x880] + code).hexdigest()[:16]
                if key in loc and loc[key][0][:2] != path.name[:2]:
                    raise ValueError(f"conflicting shader stages: {key}")
                loc.setdefault(key, (path.name, i))
                i += 1
    return loc, set(declared) - set(loc), sum(loc[k] != v for k,v in declared.items() if k in loc)
