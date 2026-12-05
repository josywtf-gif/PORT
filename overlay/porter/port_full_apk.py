"""Self-contained APK payload + bounded-memory APK v2 signing."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile
import zlib

LIMIT = 1800 * 1024 * 1024  # conservative single-APK ceiling until installer/device qualification
CHUNK = 1024 * 1024
ROOT_TOKEN = "@PORT_ROOT@"
SKIP = {"saves", "save", "temp", "log.txt", "log.prev.txt", "host", "drivers",
        "env.txt", "nx2a-data.json", "RomFS"}

def tree(root, prefix="", allow_links=False):
    root = Path(root)
    if not root.is_dir():
        raise ValueError(f"Missing directory: {root}")
    boundary = root.resolve()
    # Packed RomFS may link to the original extraction in the same game's build workspace.
    if allow_links:
        for parent in (root, *root.parents):
            if parent.name.endswith("_build"):
                boundary = parent.resolve()
                break
    for folder, dirs, names in os.walk(root, followlinks=False):
        if not prefix and Path(folder) == root:
            dirs[:] = [d for d in dirs if d not in SKIP]
            names = [n for n in names if n not in SKIP]
        dirs.sort()
        for d in dirs:
            if (Path(folder) / d).is_symlink():
                raise ValueError("Directory symlinks are not supported in APK exports")
        for name in sorted(names):
            p = Path(folder) / name
            if not p.is_file() or not p.resolve().is_relative_to(boundary):
                raise ValueError(f"Unsafe payload file: {p}")
            rel = p.relative_to(root).as_posix()
            if not prefix and rel.split("/")[0] in SKIP:
                continue
            if "\\" in rel or any(x in (".", "..", "") for x in rel.split("/")):
                raise ValueError("Unsafe payload name")
            yield prefix + rel, p

def cache_zip(data, romfs, mod, out, package, driver=None, progress=lambda n: None):
    data = Path(data)
    if not (data / "mods").is_dir():
        raise ValueError("Rewritten game modules are missing")
    items = list(tree(data)) + list(tree(romfs, "RomFS/", allow_links=True))
    if mod:
        items += list(tree(mod, "port-mod/"))
    # Rebase paths rather than importing a source device's absolute file references.
    rows = []
    env = (data / "env.txt").read_text(encoding="utf-8").splitlines()
    for line in env:
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key in {"DM_ROMFS", "DM_VK_DRIVER", "DM_ROOT", "DM_SAVE", "DM_TEMP", "DM_VK_SHADERS", "DM_ROMFS_OVERLAY"}:
            if key == "DM_ROMFS_OVERLAY" and not mod:
                raise ValueError("Existing external RomFS overlay is not embedded; select it for export")
            continue
        if key == "DM_SHARED_FONT":
            if not (data / "standard.ttf").is_file():
                font = Path(__file__).resolve().parents[1] / "nxnative/dm/tools/shared_cjk.ttf"
                if not font.is_file():
                    raise ValueError("Shared font is missing")
                items.append(("standard.ttf", font))
            value = ROOT_TOKEN + "/standard.ttf"
        elif value.startswith("/"):
            if key in {"DM_AOC_DIR", "DM_SYSDATA", "DM_SHARED_FONT_EXT"}:
                leaf = value.rstrip("/").rsplit("/", 1)[-1]
                if not (data / leaf).exists():
                    raise ValueError(f"Missing game resource: {key}")
                value = ROOT_TOKEN + "/" + leaf
            else:
                raise ValueError(f"Unportable external path in {key}")
        rows.append(f"{key}={value}")
    if driver:
        rows.append("DM_VK_DRIVER=" + Path(driver).name)
    if mod:
        rows.append("DM_ROMFS_OVERLAY=" + ROOT_TOKEN + "/port-mod")
    rows.append("PORT_STANDALONE=1")
    man = json.loads((data / "nx2a-data.json").read_text(encoding="utf-8"))
    man["package"] = package
    for key in ("romfs_at", "host", "exe", "runtime", "built_from"):
        man.pop(key, None)
    inline = {"env.txt": ("\n".join(rows) + "\n").encode(),
              "nx2a-data.json": json.dumps(man, ensure_ascii=False).encode()}
    total = sum(p.stat().st_size for _, p in items) + sum(map(len, inline.values()))
    if total > LIMIT:
        raise ValueError("Full APK exceeds the current 1800 MiB single-APK export limit")
    if len(items) > 100000:
        raise ValueError("Too many payload files")
    seen = set(inline)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=False) as z:
        z.writestr("RomFS/", b"")
        done = 0
        last = -1
        for name, p in items:
            if name in seen:
                raise ValueError("Duplicate payload path: " + name)
            seen.add(name)
            with p.open("rb") as src, z.open(name, "w") as dst:
                for block in iter(lambda: src.read(CHUNK), b""):
                    dst.write(block)
                    done += len(block)
                    percent = min(100, done * 100 // max(1, total))
                    if percent != last:
                        last = percent
                        progress(percent)
        for name, value in inline.items():
            z.writestr(name, value)
    progress(100)
    return total

def digest_file(path):
    h = hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()

def crc_file(path):
    crc = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            crc = zlib.crc32(chunk, crc)
    return crc

def signing_block(digest, key, crt, apksign):
    lp = apksign.lp
    alg = 0x0103
    signed = lp(lp(struct.pack("<I",alg)+lp(digest))) + lp(lp(crt)) + lp(b"")
    signer = lp(signed) + lp(lp(struct.pack("<I",alg)+lp(apksign.rsa_sign(key,signed)))) + lp(apksign.spki(key))
    value = lp(lp(signer))
    pair = struct.pack("<QI", 4+len(value), 0x7109871a)+value
    size = len(pair)+24
    return struct.pack("<Q",size)+pair+struct.pack("<Q",size)+b"APK Sig Block 42"

def repack(base, cache, out, keyfile, total, driver, apksign):
    """Reuse the small APK's manifest and libraries; never read game assets into RAM."""
    base, cache, out = map(Path,(base,cache,out))
    meta = (f"{total}\n{digest_file(cache)}\n{Path(driver).name if driver else ''}\n").encode()
    raw = json.loads(Path(keyfile).read_text())
    key = {a:int(v) for a,v in raw.items() if a!="cert"}
    crt = bytes.fromhex(raw["cert"])
    part = out.with_name(out.name+".part")
    cd = bytearray()
    count = 0
    stamp = (2026-1980)<<9 | 1<<5 | 1
    try:
        with zipfile.ZipFile(base) as src, open(part,"w+b") as f:
            def entry(name, size, crc, stream, align=4):
                nonlocal count
                nb = name.encode("utf-8")
                off = f.tell()
                if size >= LIMIT or off+size >= LIMIT or count >= 65534:
                    raise ValueError("APK exceeds safe size or entry limit")
                pad = -(off+30+len(nb)) % align
                if 0 < pad < 4: pad += align
                extra = struct.pack("<HH",0xd935,pad-4)+b"\0"*(pad-4) if pad else b""
                f.write(struct.pack("<IHHHHHIIIHH",0x04034b50,20,0x800,0,0,stamp,crc,size,size,len(nb),len(extra)))
                f.write(nb); f.write(extra)
                before = f.tell()
                shutil.copyfileobj(stream,f,CHUNK)
                if f.tell()-before != size: raise ValueError("Payload size changed while exporting")
                cd.extend(struct.pack("<IHHHHHHIIIHHHHHII",0x02014b50,20,20,0x800,0,0,stamp,crc,size,size,len(nb),0,0,0,0,0,off)+nb)
                count += 1
            seen = set()
            for info in src.infolist():
                if info.filename in seen: raise ValueError("Duplicate APK entry: "+info.filename)
                seen.add(info.filename)
                with src.open(info) as inp:
                    entry(info.filename,info.file_size,info.CRC,inp,16384 if info.filename.endswith(".so") else 4)
            with open(cache,"rb") as inp:
                entry("assets/port-cache.zip",cache.stat().st_size,crc_file(cache),inp)
            import io
            entry("assets/port-meta.txt",len(meta),zlib.crc32(meta),io.BytesIO(meta))
            start = f.tell()
            eocd = struct.pack("<IHHHHIIH",0x06054b50,0,0,count,count,len(cd),start,0)
            f.flush(); f.seek(0)
            hashes = []
            remaining = start
            while remaining:
                chunk = f.read(min(CHUNK,remaining))
                if not chunk: raise ValueError("Truncated APK")
                remaining -= len(chunk)
                hashes.append(hashlib.sha256(b"\xa5"+struct.pack("<I",len(chunk))+chunk).digest())
            for section in (cd,eocd):
                for i in range(0,len(section),CHUNK):
                    chunk = section[i:i+CHUNK]
                    hashes.append(hashlib.sha256(b"\xa5"+struct.pack("<I",len(chunk))+chunk).digest())
            digest=hashlib.sha256(b"\x5a"+struct.pack("<I",len(hashes))+b"".join(hashes)).digest()
            block=signing_block(digest,key,crt,apksign)
            f.seek(start); f.write(block); f.write(cd)
            f.write(eocd[:16]+struct.pack("<I",start+len(block))+eocd[20:])
            if f.tell() >= LIMIT: raise ValueError("Final APK exceeds 1800 MiB")
            f.flush(); os.fsync(f.fileno())
        os.replace(part,out)
    finally:
        part.unlink(missing_ok=True)
    return out.stat().st_size
