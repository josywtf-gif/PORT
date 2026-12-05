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
    cache=d/"cache.zip"
    size=p.cache_zip(data,romfs,mod,cache,"test.port.game")
    assert p.verify_payload(cache,size,"test.port.game")
    for bad_size,bad_pkg in ((size+1,"test.port.game"),(size,"other.game")):
        try: p.verify_payload(cache,bad_size,bad_pkg)
        except ValueError: pass
        else: raise AssertionError("Mismatched payload accepted")
    with zipfile.ZipFile(cache) as z:
        assert z.testzip() is None
        assert z.read("RomFS/file.bin")==b"asset"*1000
        assert z.read("port-mod/file.bin")==b"mod"
        assert b"@PORT_ROOT@/port-mod" in z.read("env.txt")
        assert b"/old/device" not in z.read("env.txt")
        assert b"DM_MENU_BUTTON=0\n" in z.read("env.txt")
        assert b"DM_MENU_BUTTON=1" not in z.read("env.txt")
        assert "saves/private" not in z.namelist()
        assert not any(name in z.namelist() for name in ("vk_compute_skip.txt","vk_compute_pipes.bin","vk_pipeline_cache.bin","vk_pipelines.bin"))
        assert sum(i.file_size for i in z.infolist())==size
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
