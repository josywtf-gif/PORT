#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest="$PWD/work/upstream"
python3 scripts/prepare_upstream.py --out "$dest"
cd "$dest"
python3 -m pip install -r requirements.txt
python3 devtools/fetch_memory_model.py
bash packaging/android-apk/build_apk.sh debug --payload-ref HEAD --edge-ref HEAD
