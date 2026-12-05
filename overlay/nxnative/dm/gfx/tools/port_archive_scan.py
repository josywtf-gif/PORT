"""Bounded in-memory reader for ordinary ZIP/gzip shader containers."""
import gzip
import io
import zipfile

MAX_MEMBER = 32 * 1024**2
MAX_TOTAL = 128 * 1024**2
MAX_FILES = 4096
MAX_DEPTH = 3

def scan_wrapped(data, label, out, scan_blob, glslc):
    magic = data[:4]
    if magic != b"PK\x03\x04" and magic[:3] != b"\x1f\x8b\x08": return False
    if label.count("#PORTZIP/") >= MAX_DEPTH: return True
    if len(data) > MAX_TOTAL:
        print(f"[RED] {label}: archive exceeds PORT nested scan budget", flush=True); return True
    try:
        # mmap and bytes both support the required buffer protocol.
        stream = io.BytesIO(data)
        if magic[:3] == b"\x1f\x8b\x08":
            with gzip.GzipFile(fileobj=stream) as f: leaf = f.read(MAX_MEMBER+1)
            if len(leaf)>MAX_MEMBER: raise ValueError("gzip member too large")
            name = label+"#PORTZIP/gzip"
            scan_blob(leaf,name,out); out.extend(glslc(leaf,name,need=False))
        else:
            with zipfile.ZipFile(stream) as z:
                infos=z.infolist()
                if len(infos)>MAX_FILES: raise ValueError("too many archive members")
                total=0
                for info in infos:
                    if info.is_dir(): continue
                    total += info.file_size
                    if total>MAX_TOTAL: raise ValueError("archive expansion budget exceeded")
                    if info.file_size>MAX_MEMBER:
                        print(f"[RED] {label}: oversized archive member {info.filename}",flush=True); continue
                    with z.open(info) as f: leaf=f.read(MAX_MEMBER+1)
                    if len(leaf)!=info.file_size or len(leaf)>MAX_MEMBER: raise ValueError("archive length mismatch")
                    name=label+"#PORTZIP/"+info.filename
                    scan_blob(leaf,name,out); out.extend(glslc(leaf,name,need=False))
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError, EOFError) as e:
        print(f"[RED] {label}: nested archive scan incomplete: {e}",flush=True)
    return True
