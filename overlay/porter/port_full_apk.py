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
        "env.txt", "nx2a-data.json", "RomFS", "vk_compute_skip.txt",
        "vk_compute_pipes.bin", "vk_pipeline_cache.bin", "vk_pipelines.bin", "vk_pipelines.bin.part", "captured_shaders", "port-background.jpg", "port-background.png",
        "port-readiness.json", "port-graphics-mode", "port-graphics-mode.part", "port-warm-target", "port-warm-request", "port-warm-status", "port-warm-done"}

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

def readiness(items, package):
    """Inspect the exact effective inputs to export, not an earlier library scan.
    This is a package preflight, not a certificate of rendering or gameplay.
    Never decode proprietary assets or apply guessed engine-specific conversions.
    """
    sources = {}
    for name, path in items:
        if name in sources:
            raise ValueError("Duplicate payload path: " + name)
        sources[name] = Path(path)
    resources = {}
    for name, path in sources.items():
        if name.startswith("RomFS/"):
            resources[name[len("RomFS/"):]] = path
    for name, path in sources.items():
        if name.startswith("port-mod/"):
            resources[name[len("port-mod/"):]] = path
    engines = set()
    warnings = []
    containers = []
    totals = {}
    for name, path in sorted(resources.items()):
        ext = path.suffix.lower()
        totals[ext] = totals.get(ext, 0) + 1
        if ext in (".utoc", ".ucas") or Path(name).name.lower() == "ue4commandline.txt":
            engines.add("Unreal / IoStore indicators")
        if ext == ".bank" and "/fmod/" in ("/" + name.lower()):
            engines.add("FMOD indicator")
        if Path(name).name.lower() in ("global-metadata.dat", "libil2cpp.so"):
            engines.add("Unity IL2CPP indicator")
        if ext not in (".utoc", ".ucas", ".pak", ".bank"):
            continue
        size = path.stat().st_size
        with path.open("rb") as f:
            head = f.read(32)
        row = {"path": name, "bytes": size, "header_sha256": hashlib.sha256(head).hexdigest()}
        if ext == ".utoc":
            # FIoStoreTocHeader magic (16 bytes), not a full container parser.
            row["iostore_magic"] = head.startswith(b"-==--==--==--==-")
            row["ucas_present"] = name[:-5] + ".ucas" in resources
            if not row["iostore_magic"]:
                warnings.append("Unrecognized IoStore header: " + name)
            if not row["ucas_present"]:
                warnings.append("No matching UCAS: " + name)
        if ext == ".bank":
            row["riff_header"] = head.startswith(b"RIFF")
        if not size:
            warnings.append("Empty resource: " + name)
        if len(containers) < 2048:
            containers.append(row)
    modules = []
    for name, path in sources.items():
        if name.startswith("mods/"):
            size = path.stat().st_size
            if not size:
                raise ValueError("Empty rewritten module: " + name)
            modules.append({"name": name, "bytes": size})
    if not modules:
        raise ValueError("Missing rewritten modules")
    bundle = sources.get("shaders.dmsv")
    report = sources.get("shaders.dmsv.report.json")
    if bool(bundle) != bool(report):
        raise ValueError("Shader bundle/report pair missing; rebuild game")
    shaders = {"present": bool(bundle)}
    if bundle:
        if report.stat().st_size > 32*1024**2:
            raise ValueError("Oversized shader report")
        shaders["records"] = validate_shader_bundle(bundle)
        validate_shader_inventory(bundle, report)
        shaders["inventory_verified"] = True
    # Conflict tables are evidence, not proof of wrong translation; do not silently discard them.
    conflicts = []
    for name, path in sources.items():
        if name.startswith("profile/") and name.endswith("shader_map.tsv.conflicts.tsv"):
            if path.stat().st_size > 2*1024**2:
                warnings.append("Oversized shader conflict table: " + name)
                continue
            with path.open("r", encoding="utf-8", errors="replace") as f:
                header = "dm_ctl_sha16\tchosen_pc\tclass\tcandidates\trecords"
                rows = sum(bool(line.strip()) and not line.lstrip().startswith("#")
                           and line.strip() != header for line in f)
            conflicts.append({"path": name, "nonempty_lines": rows})
            if rows:
                warnings.append("Shader map conflict table requires review: " + name)
    return {"schema": 1, "package": package, "engine_indicators": sorted(engines),
            "resource_counts": totals, "resource_containers": containers,
            "modules": modules, "shader_bundle": shaders, "shader_conflicts": conflicts,
            "warnings": warnings[:2048], "warning_count": len(warnings),
            "resource_adaptation": "original files preserved",
            "checks": {"resource_inventory": "checked", "rewritten_modules": "nonempty",
                       "shader_inventory": "checked" if bundle else "not_applicable",
                       "android_package": "pending", "rendering": "not_tested",
                       "audio": "not_tested", "input": "not_tested", "saves": "not_tested",
                       "performance": "not_tested"}}

def graphics_compatibility_default(manifest):
    """Title-specific A/B baseline; not a claim that rendering is fixed."""
    return 2 if str(manifest.get("title_id", "")).upper() == "01002FC00412C000" else 0

def cache_zip(data, romfs, mod, out, package, driver=None, progress=lambda n: None, split=False, shader_override=None):
    data = Path(data)
    if not (data / "mods").is_dir():
        raise ValueError("Rewritten game modules are missing")
    items = list(tree(data)) + list(tree(romfs, "RomFS/", allow_links=True))
    if shader_override:
        items = [(n,p) for n,p in items if n not in {"shaders.dmsv","shaders.dmsv.report.json"}]
        items += [(n,Path(shader_override)/n) for n in ("shaders.dmsv","shaders.dmsv.report.json")]
    if mod:
        items += list(tree(mod, "port-mod/"))
    # Rebase paths rather than importing a source device's absolute file references.
    rows = []
    env = (data / "env.txt").read_text(encoding="utf-8").splitlines()
    for line in env:
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key in {"DM_ROMFS", "DM_VK_DRIVER", "DM_ROOT", "DM_SAVE", "DM_TEMP", "DM_VK_SHADERS", "DM_ROMFS_OVERLAY", "DM_MENU_BUTTON", "PORT_STANDALONE"}:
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
    rows.extend(("DM_MENU_BUTTON=0", "PORT_STANDALONE=1"))
    man = json.loads((data / "nx2a-data.json").read_text(encoding="utf-8"))
    man["package"] = package
    for key in ("romfs_at", "host", "exe", "runtime", "built_from"):
        man.pop(key, None)
    # Little Nightmares: retain the working SDK3 NV12 video path and normal audio buffer.
    # Runtime shows 2000 catch-up attempts despite zero device xruns. Use the existing
    # renderer policy to permit startup effect initialization, then let the audio clock
    # alone pace frames instead of repeatedly advancing voices from RequestUpdate.
    if str(man.get("title_id", "")).upper() == "01002FC00412C000":
        overrides = {"PORT_MOVIE_SOFTWARE_AVC": "1", "PORT_AUDIO_LOW_LATENCY": "0",
                     "DM_AUDREN_CATCHUP_FRAMES": "200"}
        rows = [r for r in rows if r.split("=", 1)[0] not in overrides]
        rows.extend(f"{k}={v}" for k, v in overrides.items())
    audit = readiness(items, package)
    inline = {"env.txt": ("\n".join(rows) + "\n").encode(),
              "nx2a-data.json": json.dumps(man, ensure_ascii=False).encode(),
              "port-readiness.json": json.dumps(audit, ensure_ascii=False, sort_keys=True).encode()}
    # Use the existing native compatibility mode, never inherit a source device's override.
    # It disables descriptor/pass reuse while retaining synchronous graphics compilation.
    compat = graphics_compatibility_default(man)
    if compat:
        inline["port-graphics-mode"] = str(compat).encode("ascii")
    total = sum(p.stat().st_size for _, p in items) + sum(map(len, inline.values()))
    if total > (16 * 1024**3 if split else LIMIT):
        raise ValueError("Game data exceeds the selected package format limit")
    if len(items) > 100000:
        raise ValueError("Too many payload files")
    seen = set(inline)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=split) as z:
        z.writestr("RomFS/", b"")
        done = 0
        last = -1
        for name, p in items:
            if name in seen:
                raise ValueError("Duplicate payload path: " + name)
            seen.add(name)
            with p.open("rb") as src, z.open(name, "w", force_zip64=split and p.stat().st_size >= 2**31) as dst:
                for block in iter(lambda: src.read(CHUNK), b""):
                    dst.write(block)
                    done += len(block)
                    percent = min(100, done * 100 // max(1, total))
                    if percent != last:
                        last = percent
                        progress(percent)
        for name, value in inline.items():
            z.writestr(name, value)
    verify_payload(out, total, package)
    progress(100)
    return total

def verify_payload(path, total, package):
    """Check the closed ZIP against the expected manifest before it is signed."""
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = {i.filename for i in infos}
        if len(names) != len(infos) or sum(i.file_size for i in infos) != total:
            raise ValueError("Payload size or unique entry count mismatch")
        if not {"RomFS/", "env.txt", "nx2a-data.json", "port-readiness.json"} <= names or not any(n.startswith("mods/") and not n.endswith("/") for n in names):
            raise ValueError("Incomplete standalone payload")
        for i in infos:
            if i.filename.startswith("/") or "\\" in i.filename or any(p in ("", ".", "..") for p in i.filename.rstrip("/").split("/")):
                raise ValueError("Unsafe payload entry")
        if any(z.getinfo(n).file_size > 1024*1024 for n in ("env.txt","nx2a-data.json")):
            raise ValueError("Oversized payload metadata")
        if json.loads(z.read("nx2a-data.json")).get("package") != package:
            raise ValueError("Payload package identity mismatch")
        if z.getinfo("port-readiness.json").file_size > 8*1024**2:
            raise ValueError("Oversized readiness report")
        audit = json.loads(z.read("port-readiness.json"))
        if audit.get("schema") != 1 or audit.get("package") != package:
            raise ValueError("Readiness report package identity mismatch")
        if audit.get("checks", {}).get("rendering") != "not_tested":
            raise ValueError("Unexpected rendering certification in offline report")
        env = z.read("env.txt").decode("utf-8").splitlines()
        if "PORT_STANDALONE=1" not in env or "DM_MENU_BUTTON=0" not in env:
            raise ValueError("Standalone runtime options missing")
        if ("shaders.dmsv" in names) != ("shaders.dmsv.report.json" in names):
            raise ValueError("Shader inventory missing from payload")
        if "shaders.dmsv" in names:
            if z.getinfo("shaders.dmsv.report.json").file_size > 32*1024**2:
                raise ValueError("Oversized shader report")
            report = json.loads(z.read("shaders.dmsv.report.json"))
            if report.get("failed") or not report.get("expected"):
                raise ValueError("Incomplete shader inventory")
        damaged = z.testzip()  # streaming CRC verification of the actual closed payload
        if damaged is not None:
            raise ValueError("Corrupt payload entry: " + damaged)
    return True

def verify_apk_index(path, expected, base=False):
    """Check the output central directory and local data ranges before publishing."""
    with zipfile.ZipFile(path) as z:
        infos=z.infolist(); names={i.filename for i in infos}
        if len(names)!=len(infos) or names!=set(expected):
            raise ValueError("APK entry inventory mismatch")
        if "AndroidManifest.xml" not in names:
            raise ValueError("APK has no manifest")
        if base:
            if "classes.dex" not in names or not any(n.startswith("lib/arm64-v8a/") and n.endswith(".so") for n in names):
                raise ValueError("Standalone APK runtime incomplete")
            with z.open("classes.dex") as d:
                if d.read(4)!=b"dex\n": raise ValueError("Invalid bootstrap DEX")
        for i in infos:
            if i.header_offset<0 or i.header_offset>=z.start_dir:
                raise ValueError("APK local header outside file")
        damaged = z.testzip()
        if damaged is not None:
            raise ValueError("Corrupt APK entry: " + damaged)
    return True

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

def repack(base, cache, out, keyfile, total, driver, apksign, meta_override=None, extra=None):
    """Reuse the small APK's manifest and libraries; never read game assets into RAM."""
    base, out = map(Path,(base,out))
    cache = Path(cache) if cache else None
    meta = meta_override if meta_override is not None else ((f"{total}\n{digest_file(cache)}\n{Path(driver).name if driver else ''}\n").encode() if cache else None)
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
            if cache:
                seen.add("assets/port-cache.zip")
                with open(cache,"rb") as inp:
                    entry("assets/port-cache.zip",cache.stat().st_size,crc_file(cache),inp)
            if extra:
                name, path = extra
                if name in seen: raise ValueError("Duplicate extra APK entry")
                seen.add(name)
                with open(path,"rb") as inp:
                    entry(name,path.stat().st_size,crc_file(path),inp)
            if meta is not None:
                import io
                seen.add("assets/port-meta.txt")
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
        verify_apk_index(part, seen, base=meta is not None)
        os.replace(part,out)
    finally:
        part.unlink(missing_ok=True)
    return out.stat().st_size


def repack_splits(base, cache, out, key, total, driver, apksign, package, code, version, mkapk, emit=print, chunk_size=512*1024**2):
    """Package one signed base and same-signer asset-only splits in a standard APKS ZIP.
    No unbounded RAM allocation; each split stores a segment of the complete cache ZIP.
    """
    import subprocess
    import sys
    cache, out = Path(cache), Path(out)
    count = (cache.stat().st_size + chunk_size - 1) // chunk_size
    if not 1 <= count <= 64: raise ValueError("Invalid cache split count")
    meta = (f"{total}\n{digest_file(cache)}\n{Path(driver).name if driver else ''}\n{count}\n").encode()
    part = out.with_name(out.name + ".part")
    try:
        with tempfile.TemporaryDirectory(prefix="port_splits_") as tmp:
            tmp = Path(tmp)
            base_out = tmp / "base.apk"
            repack(base, None, base_out, key, total, driver, apksign, meta_override=meta)
            with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive, cache.open("rb") as src:
                archive.write(base_out, "base.apk")
                for i in range(count):
                    name = f"port_cache_{i:04d}"
                    raw = tmp / "segment"
                    with raw.open("wb") as w:
                        remaining = chunk_size
                        while remaining:
                            block = src.read(min(CHUNK, remaining))
                            if not block: break
                            w.write(block); remaining -= len(block)
                    stub, signed = tmp / "stub.apk", tmp / "split.apk"
                    subprocess.run([sys.executable, str(mkapk), str(raw), str(stub), str(key),
                        "--package", package, "--version-code", str(code), "--version-name", version,
                        "--port-split", name], check=True, stdout=subprocess.DEVNULL)
                    repack(stub, None, signed, key, 0, None, apksign, extra=(f"assets/{name}.bin", raw))
                    archive.write(signed, name + ".apk")
                    for p in (raw, stub, signed): p.unlink()
                    emit(f"PORT_PROGRESS {75 + (i+1)*23//count} Подписано частей: {i+1}/{count}")
            with zipfile.ZipFile(part) as check:
                expected = ["base.apk"] + [f"port_cache_{i:04d}.apk" for i in range(count)]
                if check.namelist() != expected: raise ValueError("Incomplete or unexpected APKS split inventory")
                damaged = check.testzip()
                if damaged is not None: raise ValueError("Corrupt APKS member: " + damaged)
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
    return out.stat().st_size


def validate_shader_bundle(path):
    """Match the native renderer's accepted DMSV versions and bounds before packaging."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:
        header = f.read(12)
        if len(header) != 12: raise ValueError("truncated DMSV header")
        magic, version, count = struct.unpack("<4sII", header)
        end = 12 + count * 32
        if magic != b"DMSV" or version not in (1, 2) or not count or end > size:
            raise ValueError("invalid or empty DMSV index")
        previous = -1
        for _ in range(count):
            record = f.read(32)
            if len(record) != 32: raise ValueError("truncated DMSV index")
            key, stage, spv_off, spv_len, refl_off, refl_len, spv_size = struct.unpack("<Q6I", record)
            if (key <= previous or stage > 5 or (version == 1 and spv_size) or
                spv_off < end or spv_off + spv_len > size or
                refl_off < end or refl_off + refl_len > size or refl_len < 20):
                raise ValueError("invalid DMSV shader record")
            previous = key
    return count

def validate_shader_inventory(bundle, report):
    """Do not publish a standalone game with known omitted shaders or a stale report."""
    import json
    report = json.loads(Path(report).read_text(encoding="utf-8"))
    if report.get("schema") != 1 or not isinstance(report.get("expected"), list) or not isinstance(report.get("failed"), list):
        raise ValueError("invalid shader inventory; rebuild the game")
    expected = {}
    for key, stage in report["expected"]:
        if not isinstance(key, str) or len(key) != 16 or type(stage) is not int or not 0 <= stage <= 5:
            raise ValueError("invalid shader identity")
        key = int(key, 16)
        if key in expected: raise ValueError("duplicate expected shader")
        expected[key] = stage
    if report["failed"]:
        raise ValueError(f"{len(report['failed'])} shaders failed translation; see the compilation log")
    with Path(bundle).open("rb") as f:
        _, _, count = struct.unpack("<4sII", f.read(12))
        if count != len(expected): raise ValueError("shader inventory count mismatch")
        for _ in range(count):
            key, stage, *_ = struct.unpack("<Q6I", f.read(32))
            if expected.pop(key, None) != stage: raise ValueError("shader inventory identity mismatch")
    if expected: raise ValueError("missing shader keys")
