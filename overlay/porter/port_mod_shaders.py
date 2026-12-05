"""Translate selected RomFS overlays before export; never mutate the original game's bundle."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from porter import toolchain
from porter.paths import DM
from porter.port_full_apk import validate_shader_bundle, validate_shader_inventory, digest_file

def run(args, env, emit):
    tail = []
    with subprocess.Popen([str(x) for x in args], env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as p:
        try:
            for line in p.stdout:
                line=line.rstrip(); emit(line)
                tail.append(line)
                if len(tail)>15: tail.pop(0)
            if p.wait(): raise ValueError("\n".join(tail)[-3000:])
        finally:
            if p.poll() is None: p.kill(); p.wait()

def prepare(data, romfs, mod, tid, version, temp, jobs, emit):
    data, romfs, mod, temp = map(Path,(data,romfs,mod,temp))
    work = next((p for p in (romfs.resolve(),*romfs.resolve().parents) if p.name.upper()==(tid+"_build").upper()), None)
    if work is None: raise ValueError("Исходная папка сборки не найдена. Снова скомпилируйте игру в PORT.")
    if not version or "/" in version or "\\" in version or version in (".",".."): raise ValueError("Invalid version")
    main = work/"extract"/version/"ExeFS/main"
    base = work/"shader/pkg"
    if not main.is_file() or not base.is_dir(): raise ValueError("Исходные шейдеры или ExeFS удалены. Перекомпилируйте игру.")
    if not mod.is_dir(): raise ValueError("Mod folder missing")
    # These require game-specific decoders; never claim an unscanned archive is compatible.
    from porter.upstream import uepak
    if uepak.shader_archive_sources(str(mod)): raise ValueError("Мод содержит Unreal shader archive: нужен отдельный декодер при рекомпиляции.")
    for p in mod.rglob("*"):
        if p.is_symlink(): raise ValueError("Symbolic link in mod")
        if p.is_file() and p.suffix.lower() in (".utoc",".ucas",".trpfs",".gfpak",".pkz"):
            raise ValueError(f"Мод содержит архив, требующий отдельного декодера: {p.name}")
    env = dict(os.environ, DM_GAME=tid, J=str(max(1,min(4,jobs))), PORT_EXTENDED_SCAN="1")
    env.pop("DM_SPLIT_AOC",None)
    env.pop("DM_GLSLC_CAPTURE",None)
    env.pop("DM_UE_SHADERS",None)
    libs=toolchain.toolchain_lib_dirs()
    if libs: env["LD_LIBRARY_PATH"]=str(libs[0])+os.pathsep+env.get("LD_LIBRARY_PATH","")
    scan=temp/"mod-scan"; scan.mkdir()
    env["WORK"]=str(scan)
    emit("PORT: проверка ресурсов выбранных модификаций")
    run([sys.executable,DM/"gfx/tools/shader_split.py",mod,main,scan/"pkg",scan/"map.tsv",scan/"facts.tsv",scan/"pairs.tsv"],env,emit)
    base_report=json.loads((data/"shaders.dmsv.report.json").read_text())
    # Check that the retained base package is still the exact build's bundle.
    original=work/"android/shaders.dmsv"
    if not original.is_file() or digest_file(original)!=digest_file(data/"shaders.dmsv"):
        raise ValueError("Рабочая папка содержит другую сборку. Снова скомпилируйте игру.")
    union=scan/"union"; union.mkdir()
    def link(src,dst):
        try: os.link(src,dst)
        except OSError: shutil.copyfile(src,dst)
    for p in base.glob("*.bin"): link(p,union/p.name)
    for p in (scan/"pkg").glob("*.bin"): link(p,union/(p.name[:2]+"_portmod_"+p.name[3:]))
    dotnet=toolchain.find_dotnet()
    xlate=Path(os.environ.get("NX2A_DMSH_XLATE") or DM.parent.parent/"tools/dmsh_xlate")/"dmsh_xlate.dll"
    if not dotnet or not xlate.is_file(): raise ValueError("Shader translator missing")
    env["DOTNET_ROOT"]=str(toolchain.dotnet_root(dotnet))
    out=scan/"result"; out.mkdir()
    bundle=out/"shaders.dmsv"; report=out/"shaders.dmsv.report.json"
    # Use the same game-specific answer table as the base build; new shaders use the translator's defaults.
    env["PORT_SHADER_CACHE_ROOT"]=str(work/"android/port-shader-products")
    run([sys.executable,DM/"android/tools/shader_vk.py",union,bundle,"--jobs",env["J"],"--dotnet",dotnet,"--xlate",xlate,
         "--capture",work/"android/captured_shaders","--report",report],env,emit)
    validate_shader_bundle(bundle); validate_shader_inventory(bundle,report)
    expected={tuple(row) for row in json.loads(report.read_text())["expected"]}
    if not {tuple(row) for row in base_report["expected"]} <= expected: raise ValueError("Mod build lost base shader keys")
    emit(f"PORT: шейдеры с модами проверены ({len(expected)})")
    return out
