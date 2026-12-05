"""Detect resource formats by headers and scan UE4 IoStore without exporting assets.

Use existing shader parsers for payloads; do not infer an engine from title IDs.
UE5 shader libraries stay on the existing uepak path.
"""
from collections import Counter, OrderedDict
from pathlib import Path
import os
import struct
import zlib

MAGIC=b"-==--==--==--==-"
MAX_TABLE=128*1024**2
MAX_BLOCK=16*1024**2
WINDOW=48*1024**2
OVERLAP=16*1024**2+4

def detect(root):
    root=Path(root)
    engines=set()
    tocs=[]
    for dp, dirs, names in os.walk(root, followlinks=False):
        for name in names:
            p=Path(dp)/name
            low=name.lower()
            if p.is_symlink() or not p.is_file(): continue
            if low=="ue4commandline.txt": engines.add("Unreal")
            if low=="global-metadata.dat": engines.add("Unity IL2CPP")
            if low.endswith(".bank") and "fmod" in str(p.parent).lower(): engines.add("FMOD")
            if low.endswith(".utoc"):
                with p.open("rb") as f: h=f.read(17)
                if h[:16]==MAGIC and len(h)==17:
                    engines.add("Unreal IoStore")
                    tocs.append((p,h[16]))
            elif low.endswith((".pak",".bundle",".assets",".unity3d")):
                with p.open("rb") as f:
                    if f.read(7)==b"UnityFS": engines.add("Unity")
                    if low.endswith(".pak"):
                        f.seek(max(0,p.stat().st_size-512))
                        if b"\xe1\x12\x6f\x5a" in f.read(): engines.add("Unreal PAK")
    return sorted(engines), sorted(tocs)

def inflate(data, raw, method):
    if not 0<raw<=MAX_BLOCK: raise ValueError("Invalid IoStore raw block size")
    if method=="": result=data
    elif method.lower()=="zlib":
        d=zlib.decompressobj()
        result=d.decompress(data,raw+1)
        if not d.eof or d.unused_data or d.unconsumed_tail:
            raise ValueError("Invalid IoStore Zlib stream")
    elif method.lower()=="lz4":
        import lz4.block
        result=lz4.block.decompress(data,uncompressed_size=raw)
    else: raise ValueError("Unsupported UE4 IoStore compression: "+method)
    if len(result)!=raw: raise ValueError("IoStore decoded block size mismatch")
    return result

def scan_ue4(path, visit, emit=print):
    """Read UE4 TOC 1–3, validate all referenced ranges and decode each chunk.
    Long chunks are scanned with overlapping bounded windows; no extraction tree.
    """
    path=Path(path)
    if path.stat().st_size>MAX_TABLE: raise ValueError("IoStore TOC exceeds table limit")
    b=path.read_bytes()
    if len(b)<144 or b[:16]!=MAGIC or b[16] not in (1,2,3):
        raise ValueError("Unsupported UE4 IoStore header")
    ver=b[16]
    h,n,nb,entry,nm,ml,bs,di,np=struct.unpack_from("<9I",b,20)
    if h!=144 or entry!=12 or not 0<bs<=MAX_BLOCK or n>2000000 or nb>2000000 or nm>128 or ml>256:
        raise ValueError("Invalid UE4 IoStore table dimensions")
    if b[80]&2: raise ValueError("Encrypted UE4 IoStore requires the existing game decoder")
    if ver<3: np=1
    if not 1<=np<=64: raise ValueError("Invalid UE4 IoStore partition count")
    partsize=struct.unpack_from("<Q",b,88)[0] if np>1 else 1<<64
    if not partsize: raise ValueError("Invalid partition size")
    ranges=h+12*n
    blocks=ranges+10*n
    methods=blocks+12*nb
    if methods+nm*ml>len(b): raise ValueError("Truncated UE4 IoStore tables")
    names=[b[methods+i*ml:methods+(i+1)*ml].split(b"\0",1)[0].decode("ascii") for i in range(nm)]
    handles=[]
    sizes=[]
    cache=OrderedDict()
    counts=Counter()
    try:
        for i in range(np):
            p=path.with_suffix(".ucas") if i==0 else path.with_name(path.stem+f"_s{i}.ucas")
            f=p.open("rb"); handles.append(f); sizes.append(os.fstat(f.fileno()).st_size)
        def block(k):
            if k in cache:
                cache.move_to_end(k); return cache[k]
            if not 0<=k<nb: raise ValueError("Chunk points outside IoStore block table")
            o=blocks+12*k
            at=int.from_bytes(b[o:o+5],"little")
            stored=int.from_bytes(b[o+5:o+8],"little")
            raw=int.from_bytes(b[o+8:o+11],"little")
            m=b[o+11]
            p,off=divmod(at,partsize)
            if p>=np or not 0<stored<=MAX_BLOCK or not 0<raw<=bs or m>nm or off+stored>sizes[p]:
                raise ValueError("Invalid IoStore compression block range")
            f=handles[p]; f.seek(off); data=f.read(stored)
            if len(data)!=stored: raise ValueError("Truncated IoStore block")
            decoded=inflate(data,raw,names[m-1] if m else "")
            cache[k]=decoded
            if len(cache)>4: cache.popitem(last=False)
            counts["decoded_blocks"]+=1
            return decoded
        for i in range(n):
            o=ranges+10*i
            at=int.from_bytes(b[o:o+5],"big")
            length=int.from_bytes(b[o+5:o+10],"big")
            if not length: continue
            if at+length>nb*bs: raise ValueError("Chunk exceeds IoStore logical stream")
            end=at+length; pos=at; carry=b""
            cid=b[h+12*i:h+12*i+12].hex()
            while pos<end:
                stop=min(end,pos+WINDOW)
                payload=bytearray(carry)
                origin=pos-len(carry)
                while pos<stop:
                    k,off=divmod(pos,bs); raw=block(k)
                    take=min(stop-pos,len(raw)-off)
                    if take<=0: raise ValueError("Chunk points outside decoded block")
                    payload.extend(raw[off:off+take]); pos+=take
                visit(bytes(payload),f"{path.name}#chunk-{cid}@{origin-at:x}")
                carry=bytes(payload[-OVERLAP:]) if pos<end else b""
            counts["chunks"]+=1
            counts["logical_bytes"]+=length
            if i and i%2000==0: emit(f"PORT: UE4 IoStore {path.name}: {i}/{n} chunks")
    finally:
        for f in handles: f.close()
    emit(f"PORT: UE4 IoStore {path.name}: {counts['chunks']} chunks, {counts['logical_bytes']} logical bytes, methods {names}")
    return dict(counts)
