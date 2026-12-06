#!/usr/bin/env python3
"""Exercise the actual PORT packer with synthetic non-game data and upstream's signing code."""
from pathlib import Path
import hashlib, json, os, struct, subprocess, sys, tempfile, zipfile

root=Path(sys.argv[1])
sys.path[:0]=[str(root),str(root/"nxnative/dm/android/apk")]
from porter import port_full_apk as p
import apksign

with tempfile.TemporaryDirectory() as t:
    d=Path(t); data=d/"data"; romfs=d/"romfs"; mod=d/"mod"
    (data/"mods").mkdir(parents=True); romfs.mkdir(); mod.mkdir()
    (data/"mods/main.bin").write_bytes(b"synthetic module")
    (romfs/"file.bin").write_bytes(b"asset"*1000); (mod/"file.bin").write_bytes(b"mod")
    (data/"env.txt").write_text("DM_ROMFS=/old/device\nDM_LANG=en-US\nDM_MENU_BUTTON=1\n")
    (data/"nx2a-data.json").write_text(json.dumps({"title_id":"0100000000010000","package":"test.game","name":"Synthetic"}))
    (data/"saves").mkdir(); (data/"saves/private").write_text("not shipped")
    for name in ("vk_compute_skip.txt","vk_compute_pipes.bin","vk_pipeline_cache.bin","vk_pipelines.bin"):
        (data/name).write_bytes(b"device-specific runtime cache")
    shader=d/"valid.dmsv"
    shader.write_bytes(struct.pack("<4sIIQ6I",b"DMSV",1,1,1,0,44,4,48,20,0)+bytes(24))
    assert p.validate_shader_bundle(shader)==1
    shader.write_bytes(b"DMSV")
    try: p.validate_shader_bundle(shader)
    except ValueError: pass
    else: raise AssertionError("Invalid shader bundle accepted")
    paks=romfs/"Game/Content/Paks"; paks.mkdir(parents=True)
    (paks/"game.utoc").write_bytes(b"-==--==--==--==-"+bytes(16))
    (paks/"game.ucas").write_bytes(b"synthetic resource")
    audio=romfs/"Game/Content/FMOD/Switch"; audio.mkdir(parents=True)
    (audio/"Master.bank").write_bytes(b"RIFF"+bytes(20))
    profile=data/"profile/0100000000010000"; profile.mkdir(parents=True)
    (profile/"shader_map.tsv.conflicts.tsv").write_text("synthetic conflict\n")
    (data/"port-graphics-mode").write_text("3")
    # Reject known invalid shader pairs at the actual package entry point.
    (data/"shaders.dmsv").write_bytes(b"DMSV")
    (data/"shaders.dmsv.report.json").write_text('{"schema":1,"expected":[],"failed":[]}')
    try: p.cache_zip(data,romfs,mod,d/"invalid.zip","test.port.game")
    except ValueError: pass
    else: raise AssertionError("Invalid bundle published")
    (data/"shaders.dmsv").unlink(); (data/"shaders.dmsv.report.json").unlink()
    # Synthetic PE marker tests transport only, not the native shader validator.
    dll=b"MZ"+bytes(128)
    (data/"Lossless.dll").write_bytes(dll)
    cache=d/"cache.zip"
    size=p.cache_zip(data,romfs,mod,cache,"test.port.game")
    assert p.verify_payload(cache,size,"test.port.game")
    for bad_size,bad_pkg in ((size+1,"test.port.game"),(size,"other.game")):
        try: p.verify_payload(cache,bad_size,bad_pkg)
        except ValueError: pass
        else: raise AssertionError("Mismatched payload accepted")
    with zipfile.ZipFile(cache) as z:
        assert z.testzip() is None
        audit=json.loads(z.read("port-readiness.json"))
        assert set(audit["engine_indicators"])=={"Unreal / IoStore indicators","FMOD indicator"}
        assert audit["shader_conflicts"][0]["nonempty_lines"]==1
        assert audit["checks"]["rendering"]=="not_tested"
        assert audit["warning_count"]==1
        assert "port-graphics-mode" not in z.namelist()
        assert b"PORT_MOVIE_SOFTWARE_AVC=" not in z.read("env.txt")
        assert b"PORT_AUDIO_LOW_LATENCY=" not in z.read("env.txt")
        assert b"DM_AUDREN_CATCHUP_FRAMES=" not in z.read("env.txt")
        assert z.read("Lossless.dll")==dll
        assert z.read("RomFS/file.bin")==b"asset"*1000
        assert z.read("port-mod/file.bin")==b"mod"
        assert b"@PORT_ROOT@/port-mod" in z.read("env.txt")
        assert b"/old/device" not in z.read("env.txt")
        assert b"DM_MENU_BUTTON=0\n" in z.read("env.txt")
        assert b"DM_MENU_BUTTON=1" not in z.read("env.txt")
        assert "saves/private" not in z.namelist()
        assert not any(name in z.namelist() for name in ("vk_compute_skip.txt","vk_compute_pipes.bin","vk_pipeline_cache.bin","vk_pipelines.bin"))
        assert sum(i.file_size for i in z.infolist())==size
    # Little Nightmares starts in the existing compatibility mode; other titles remain unchanged.
    assert p.graphics_compatibility_default({"title_id":"01002fc00412c000"}) == 2
    assert p.graphics_compatibility_default({"title_id":"0100000000010000"}) == 0
    assert p.graphics_compatibility_default({}) == 0
    (data/"nx2a-data.json").write_text(json.dumps({"title_id":"01002FC00412C000","package":"test.game","name":"Synthetic"}))
    (profile/"shader_map.tsv.conflicts.tsv").write_text("# empty\ndm_ctl_sha16\tchosen_pc\tclass\tcandidates\trecords\n")
    # Replace an inherited setting without duplicate env rows.
    with (data/"env.txt").open("a") as env:
        env.write("DM_AUDREN_CATCHUP_FRAMES=9999\n")
    compat_cache=d/"compat.zip"
    compat_size=p.cache_zip(data,romfs,mod,compat_cache,"test.port.game")
    assert p.verify_payload(compat_cache,compat_size,"test.port.game")
    with zipfile.ZipFile(compat_cache) as z:
        assert z.read("port-graphics-mode")==b"2"
        assert b"PORT_MOVIE_SOFTWARE_AVC=1\n" in z.read("env.txt")
        assert b"PORT_AUDIO_LOW_LATENCY=0\n" in z.read("env.txt")
        assert [row for row in z.read("env.txt").splitlines() if row.startswith(b"DM_AUDREN_CATCHUP_FRAMES=")] == [b"DM_AUDREN_CATCHUP_FRAMES=200"]
        audit=json.loads(z.read("port-readiness.json"))
        assert audit["shader_conflicts"][0]["nonempty_lines"]==0
        assert audit["warning_count"]==0
    key=d/"key.json"; so=d/"libdmhost.so"; so.write_bytes(b"synthetic")
    base=d/"base.apk"; out=d/"complete.apk"
    subprocess.run([sys.executable,str(root/"nxnative/dm/android/apk/mkapk.py"),str(so),str(base),str(key),"--package","test.port.game","--label","Synthetic","--lib","dmhost","--dex",str(root/"porter/port_bootstrap.dex"),"--activity","org.port.game.GameActivity","--launcher-activity","org.port.game.Bootstrap"],check=True)
    p.repack(base,cache,out,key,size,None,apksign)
    with zipfile.ZipFile(out) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(set(z.namelist()))
        assert z.read("assets/port-cache.zip")==cache.read_bytes()
        assert z.read("classes.dex").startswith(b"dex\n")
        assert z.read("assets/port-meta.txt").splitlines()[1].decode()==hashlib.sha256(cache.read_bytes()).hexdigest()
    splits=d/"complete.apks"
    p.repack_splits(base,cache,splits,key,size,None,apksign,"test.port.game",1,"1.0",
        root/"nxnative/dm/android/apk/mkapk.py",chunk_size=max(1,cache.stat().st_size//3))
    with zipfile.ZipFile(splits) as archive:
        assert archive.testzip() is None
        members=archive.namelist()
        assert members[0]=="base.apk" and len(members)>2
        import io
        with zipfile.ZipFile(io.BytesIO(archive.read("base.apk"))) as z:
            meta=z.read("assets/port-meta.txt").splitlines()
            assert int(meta[3])==len(members)-1
        joined=b""
        for name in members[1:]:
            with zipfile.ZipFile(io.BytesIO(archive.read(name))) as z:
                assert z.testzip() is None
                joined+=z.read("assets/"+name.removesuffix(".apk")+".bin")
        assert joined==cache.read_bytes()
    sdk=os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk:
        subprocess.run([str(Path(sdk)/"build-tools/36.0.0/apksigner"),"verify","--verbose",str(out)],check=True)
        subprocess.run([str(Path(sdk)/"build-tools/36.0.0/zipalign"),"-c","-P","16","4",str(out)],check=True)
        with zipfile.ZipFile(splits) as archive:
            for name in archive.namelist():
                dest=Path(archive.extract(name,d/"verify"))
                subprocess.run([str(Path(sdk)/"build-tools/36.0.0/apksigner"),"verify","--verbose","--min-sdk-version","29",str(dest)],check=True)
print("PORT full-APK synthetic tests passed")
