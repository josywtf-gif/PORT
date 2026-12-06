"""Rebuild only the Vulkan shader products before standalone APK export.
The original prepared game remains unchanged; every capture and final bundle is verified.
Use the full retained shader set so cross-stage interfaces and geometry variants remain consistent.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from porter import toolchain
from porter.paths import DM
from porter.port_shader_preflight import capture as discover
import hashlib
import struct
from porter.port_full_apk import digest_file, validate_shader_bundle, validate_shader_inventory
from porter.port_mod_shaders import bundle_keys

def copy_local_captures(source, dest):
    """Only compiler-owned captures from the selected prepared pack/workspace."""
    source = Path(source)
    if not source.is_dir(): return
    files = sorted(source.glob("*.bin"))
    if len(files) > 8192: raise ValueError("Too many local shader captures")
    total = 0
    for f in files:
        if f.is_symlink() or not re.fullmatch(r"[0-9a-f]{16}\.bin", f.name):
            continue
        size = f.stat().st_size
        total += size
        if not 16 <= size <= 16*1024**2 or total > 256*1024**2:
            raise ValueError("Local shader capture exceeds bounds")
        b = f.read_bytes()
        magic, ctl, code = struct.unpack_from("<4sII", b)
        if (magic != b"DMSC" or not 0x760 <= ctl <= 0x880 or not code or
            12+ctl+code != len(b) or b[12:16] != bytes.fromhex("34127698") or
            hashlib.sha256(b[12:]).hexdigest()[:16] != f.stem):
            raise ValueError("Invalid local shader capture: " + f.name)
        target = dest / f.name
        if target.is_file() and target.read_bytes() != b:
            raise ValueError("Conflicting local capture: " + f.name)
        target.write_bytes(b)

def prepare(data, romfs, tid, temp, jobs, emit, mod=None):
    data, romfs, temp = map(Path, (data, romfs, temp))
    original = data / "shaders.dmsv"
    report = data / "shaders.dmsv.report.json"
    validate_shader_bundle(original)
    validate_shader_inventory(original, report)
    known = bundle_keys(original)
    # No public-folder exchange and no installed APK involved. Probe the actual
    # prepared pack using a temporary host and an isolated save directory.
    incoming = temp / "port-capture-input"
    incoming.mkdir()
    copy_local_captures(data / "captured_shaders", incoming)
    work = next((p for p in (romfs.resolve(), *romfs.resolve().parents)
                 if p.name.upper() == (tid + "_build").upper()), None)
    if work is None and os.environ.get("NX2A_WORK"):
        candidate = Path(os.environ["NX2A_WORK"]) / (tid + "_build")
        if candidate.is_dir(): work = candidate
    aw = work / "android" if work else None
    if aw and (aw / "shaders.dmsv").is_file() and digest_file(aw / "shaders.dmsv") == digest_file(original):
        copy_local_captures(aw / "captured_shaders", incoming)
    ndk, _ = toolchain.find_ndk()
    if not ndk: raise ValueError("PORT: NDK unavailable for internal startup verification")
    hostdir = temp / "port-probe-host"
    env = dict(os.environ, DM_GAME=tid, WORK=str(temp))
    libs = toolchain.toolchain_lib_dirs()
    if libs: env["LD_LIBRARY_PATH"] = str(libs[0]) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    emit("PORT_PROGRESS 2 Внутренняя проверка запуска подготовленной игры")
    args = [sys.executable, str(DM / "android/build.py"), "--game", tid, "--ndk", str(ndk),
            "--out", str(hostdir), "--jobs", str(max(1, min(4, jobs))), "--exe", "--gfx", "null", "--release"]
    with (temp / "port-probe-build.log").open("w") as log:
        proc = subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=600)
    if proc.returncode:
        with (temp / "port-probe-build.log").open("rb") as f:
            f.seek(max(0, f.seek(0, 2)-4096))
            raise ValueError("Internal test host build failed: " + f.read().decode("utf-8", "replace"))
    # Select the same profile that the export command has activated.
    sys.path.insert(0, str(DM / "games"))
    try:
        import game
        table = game.load(tid).table("shader_map.tsv")
    finally:
        sys.path.pop(0)
    # Preserve the prepared resource format and selected language/font, not paths
    # to the player's real saves or the installed game's filesystem.
    for row in (data / "env.txt").read_text(encoding="utf-8").splitlines():
        k, sep, v = row.partition("=")
        if sep and k in {"DM_ROMFS_ZSTD", "DM_PORT_SPARSE_RETRY", "DM_LANG", "DM_LANG_SUPPORTED", "DM_SHARED_FONT", "DM_SHARED_FONT_EXT"}:
            env[k] = v
    try:
        count, detail = discover(hostdir / "dmhost", data / "mods", romfs, data / "aoc",
                                 table, incoming, temp / "port-probe-run", temp / "port-probe.log",
                                 env, known=set(known)|{p.stem for p in incoming.glob("*.bin")},
                                 timeout=60, require_present=True, overlay=mod, sysdata=data / "sysdata")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        log = temp / "port-probe.log"
        tail = ""
        if log.is_file():
            with log.open("rb") as f:
                f.seek(max(0, f.seek(0, 2)-4096))
                tail = f.read().decode("utf-8", "replace")
        raise ValueError("PORT: внутренняя проверка запуска не пройдена: " + str(e) + "\n" + tail) from e
    emit(f"PORT: внутренний тест: {detail}; новых записей {count}")
    new = {p.stem for p in incoming.glob("*.bin")} - known.keys()
    if not new:
        emit("PORT: все шейдеры, обнаруженные внутренним тестом, присутствуют в пакете")
        return None
    if aw is None:
        raise ValueError("PORT: найдены новые шейдеры, но исходная рабочая папка удалена. Повторно подготовьте игру в PORT.")
    original_work = aw / "shaders.dmsv"
    pkg = work / "shader" / "pkg"
    if not pkg.is_dir() or not original_work.is_file() or digest_file(original_work) != digest_file(original):
        raise ValueError("PORT: рабочий пакет шейдеров отсутствует или относится к другой сборке игры.")
    capture = incoming
    # Copy the existing translator's exact execution environment, not a second compiler.
    dotnet = toolchain.find_dotnet()
    xlate = Path(os.environ.get("NX2A_DMSH_XLATE") or DM.parent.parent / "tools/dmsh_xlate") / "dmsh_xlate.dll"
    if not dotnet or not xlate.is_file():
        raise ValueError("PORT: отсутствует готовый транслятор шейдеров")
    env = dict(os.environ, DM_GAME=tid, J=str(max(1, min(2, jobs))), WORK=str(temp))
    env["DOTNET_ROOT"] = str(toolchain.dotnet_root(dotnet))
    libs = toolchain.toolchain_lib_dirs()
    if libs:
        env["LD_LIBRARY_PATH"] = str(libs[0]) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    result = temp / "port-repaired-shaders"
    result.mkdir()
    bundle = result / "shaders.dmsv"
    inventory = result / "shaders.dmsv.report.json"
    emit(f"PORT: автоматическое восстановление {len(new)} новых шейдеров")
    emit("PORT_PROGRESS 5 Проверка и трансляция полного набора шейдеров")
    cmd = [sys.executable, str(DM / "android/tools/shader_vk.py"), str(pkg), str(bundle),
           "--jobs", env["J"], "--dotnet", str(dotnet), "--xlate", str(xlate),
           "--capture", str(capture), "--report", str(inventory)]
    from collections import deque
    tail = deque(maxlen=30)
    with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace") as p:
        try:
            for line in p.stdout:
                line = line.rstrip()
                tail.append(line)
                emit(line)
            if p.wait():
                raise ValueError("Трансляция захваченных шейдеров не завершилась: " + "\n".join(tail)[-3000:])
        finally:
            if p.poll() is None: p.kill(); p.wait()
    validate_shader_bundle(bundle)
    validate_shader_inventory(bundle, inventory)
    repaired = bundle_keys(bundle)
    if any(repaired.get(k) != stage for k, stage in known.items()):
        raise ValueError("PORT: восстановление потеряло существующий шейдер или изменило его стадию")
    missing = new - repaired.keys()
    if missing:
        raise ValueError("PORT: не удалось восстановить все захваченные шейдеры: " + ", ".join(sorted(missing)[:20]))
    emit(f"PORT: восстановлено {len(new)} шейдеров; в итоговом пакете {len(repaired)}")
    return result
