#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
dest="$root/work/upstream"
python3 scripts/prepare_upstream.py --out "$dest"
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
: "${sdk:?Android SDK is required}"
android_jar="$sdk/platforms/android-36/android.jar"
d8="$sdk/build-tools/36.0.0/d8"
mkdir -p "$root/work/bootstrap/classes" "$root/work/bootstrap/dex"
javac --release 8 -classpath "$android_jar" -d "$root/work/bootstrap/classes" "$root"/bootstrap/org/port/game/*.java
"$d8" --min-api 29 --lib "$android_jar" --output "$root/work/bootstrap/dex" $(find "$root/work/bootstrap/classes" -name '*.class')
cp "$root/work/bootstrap/dex/classes.dex" "$dest/porter/port_bootstrap.dex"
cd "$dest"
git add -f porter/port_bootstrap.dex
git -c user.name="PORT build" -c user.email=port-build@example.invalid commit -m "Add game bootstrap DEX"
python3 -m pip install -r requirements.txt
python3 devtools/fetch_memory_model.py
python3 "$root/tests/test_auto_profile.py" "$dest"
python3 "$root/tests/test_full_apk.py" "$dest"
python3 "$root/tests/test_export_profile.py" "$dest"
python3 "$root/tests/test_capture_import.py" "$dest"
python3 "$root/tests/test_product_transactions.py" "$dest"
python3 "$root/tests/test_startup_evidence.py" "$dest"
python3 "$root/tests/test_audren_bounds.py" "$dest"
python3 "$root/tests/test_shader_inventory.py" "$dest"
python3 "$root/tests/test_shader_cache.py" "$dest"
python3 "$root/tests/test_mod_shaders.py" "$dest"
command -v spirv-as >/dev/null
command -v spirv-val >/dev/null
python3 "$dest/tests/test_shader_exact_offsets.py"
python3 "$dest/tests/test_vk_present_timing.py"
bash packaging/android-apk/build_apk.sh debug --payload-ref HEAD --edge-ref HEAD
cd android
./gradlew :app:testDebugUnitTest --tests 'com.nx.android.data.ModsTest' --tests 'com.nx.android.data.LogBundleTest' --tests 'com.nx.android.game.SharedLosslessTest' --tests 'com.nx.android.domain.LibraryLogicTest' --console=plain
