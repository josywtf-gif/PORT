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
from porter.port_capture_import import import_archive, shared_archives
from porter.port_full_apk import digest_file, validate_shader_bundle, validate_shader_inventory
from porter.port_mod_shaders import bundle_keys

def prepare(data, romfs, tid, temp, jobs, emit):
    data, romfs, temp = map(Path, (data, romfs, temp))
    archives = shared_archives(tid)
    if not archives:
        return None
    original = data / "shaders.dmsv"
    report = data / "shaders.dmsv.report.json"
    validate_shader_bundle(original)
    validate_shader_inventory(original, report)
    known = bundle_keys(original)
    incoming = temp / "port-capture-input"
    incoming.mkdir()
    for archive in archives:
        import_archive(archive, tid, incoming)
    new = {p.stem for p in incoming.glob("*.bin")} - known.keys()
    if not new:
        emit("PORT: все захваченные шейдеры уже входят в пакет")
        return None
    # The full shader split is retained by the phone porter. Refuse mismatched
    # workspaces instead of rebuilding with a different version of the game's resources.
    work = next((p for p in (romfs.resolve(), *romfs.resolve().parents)
                 if p.name.upper() == (tid + "_build").upper()), None)
    if work is None and os.environ.get("NX2A_WORK"):
        candidate = Path(os.environ["NX2A_WORK"]) / (tid + "_build")
        if candidate.is_dir(): work = candidate
    if work is None:
        raise ValueError("PORT: найдены новые шейдеры, но исходная рабочая папка удалена. Повторно подготовьте игру.")
    aw = work / "android"
    original_work = aw / "shaders.dmsv"
    pkg = work / "shader" / "pkg"
    if not pkg.is_dir() or not original_work.is_file() or digest_file(original_work) != digest_file(original):
        raise ValueError("PORT: рабочий пакет шейдеров отсутствует или относится к другой сборке игры.")
    capture = aw / "captured_shaders"
    capture.mkdir(exist_ok=True)
    for archive in archives:
        import_archive(archive, tid, capture)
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
