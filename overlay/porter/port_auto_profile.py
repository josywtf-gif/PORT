"""Cache identity for automatically generated game profiles (not a compatibility guarantee)."""
import hashlib
import json
from pathlib import Path

def survey_fingerprint(family, analyzer_sources=()):
    # Metadata plus bounded samples detects ordinary replacements without hashing multi-GB dumps.
    # The normal extraction stage still validates the actual module build IDs.
    def source(path):
        path = Path(path)
        st = path.stat()
        with path.open("rb") as f:
            first = f.read(65536)
            f.seek(max(0, st.st_size - 65536))
            last = f.read(65536)
        return [str(path.resolve()), st.st_size, st.st_mtime_ns,
                hashlib.sha256(first+last).hexdigest()]
    update = sorted(family["updates"], key=lambda pair: pair[0] or 0)[-1:]
    record = {"schema":2, "base":source(family["base"]),
              "update":[[v,source(path)] for v,path in update],
              "analyzer":[hashlib.sha256(Path(s).read_bytes()).hexdigest() for s in analyzer_sources]}
    return hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()

def reusable_profile(folder, exefs, fingerprint):
    folder, exefs = Path(folder), Path(exefs)
    try:
        if not ((folder/"game.tsv").is_file() and (exefs/"main").is_file()
                and (exefs/"main.npdm").is_file()
                and (folder/".port-survey-id").read_text().strip()==fingerprint):
            return False
        return all(p.stat().st_size>0 for p in (folder/"game.tsv",exefs/"main",exefs/"main.npdm"))
    except OSError:
        return False

def record_profile(folder, fingerprint):
    marker=Path(folder)/".port-survey-id"
    tmp=marker.with_suffix(".partial")
    tmp.write_text(fingerprint+"\n")
    tmp.replace(marker)
