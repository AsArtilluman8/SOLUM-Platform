#!/usr/bin/env bash
# One bounded current Structure-depth / UE DepthFade physical gate. No APK build/install.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
OUTPUT="${2:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/warrior_depthfade_v1}"
BINDING_PLAN="${3:-}"
SDK="${ANDROID_SDK_ROOT:-/data/data/com.termux/files/home/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
FILAMENT_JAR="$ROOT/_work/device_twin_java_prereq/filament/classes.jar"
FORK="$ROOT/_work/filament_v1714_patchcheck"
NATIVE="$FORK/out/cmake-filament-jni-arm64-v5/libfilament-jni.so"
MATC="$ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc"
for FILE in "$APK" "$ANDROID_JAR" "$FILAMENT_JAR" "$NATIVE" "$MATC"; do
    test -s "$FILE" || { printf 'DEPTH_PROOF_PREREQUISITE_MISSING=%s\n' "$FILE"; exit 2; }
done
mkdir -p "$OUTPUT"
TEMP_ROOT="$(mktemp -d /tmp/solum-vfx-depth.XXXXXX)"
cleanup_depth_temp() { find "$TEMP_ROOT" -depth -delete; }
trap cleanup_depth_temp EXIT
mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/lib" "$TEMP_ROOT/programs"
cd "$ROOT"
PYTHONPATH=tools/ue_asset_tool/src python3 \
    tools/device_reality_lab/build_vfx_depthfade_physical_proof.py "$TEMP_ROOT/programs"
"$MATC" -p mobile -a vulkan -o "$TEMP_ROOT/programs/opaque.filamat" \
    tools/device_reality_lab/probes/vfx_depthfade_opaque.mat
javac -source 8 -target 8 -proc:none \
    -cp "$ANDROID_JAR:$FILAMENT_JAR" -d "$TEMP_ROOT/classes" \
    tools/device_reality_lab/probes/androidx_annotations/*.java \
    "$FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
    tools/device_reality_lab/probes/SolumVfxDepthFadePhysicalProof.java
jar cf "$TEMP_ROOT/classes.jar" -C "$TEMP_ROOT/classes" com/google/android/filament \
    -C "$TEMP_ROOT/classes" com/solum/engine/vfx
"$SDK/build-tools/35.0.0/d8" --release --min-api 26 --lib "$ANDROID_JAR" \
    --classpath "$APK" --output "$TEMP_ROOT/overlay.zip" "$TEMP_ROOT/classes.jar"
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP_ROOT/lib"
cp "$NATIVE" "$TEMP_ROOT/lib/libfilament-jni.so"
sha256sum "$APK" "$NATIVE" "$TEMP_ROOT/overlay.zip" \
    "$TEMP_ROOT/programs/opaque.filamat" \
    "$TEMP_ROOT/programs"/*.filamat > "$OUTPUT/identity.sha256"
if test -n "$BINDING_PLAN"; then
    test -s "$BINDING_PLAN" || { printf 'IMPORTED_BINDING_PLAN_MISSING=%s\n' "$BINDING_PLAN"; exit 2; }
    sha256sum "$BINDING_PLAN" >> "$OUTPUT/identity.sha256"
fi
cp "$TEMP_ROOT/programs/manifest.json" "$OUTPUT/material_manifest.json"
CONTROL="$(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print(next(x["file"] for x in j["programs"] if x["source_material"].endswith("DepthControl")))' "$TEMP_ROOT/programs/manifest.json")"
FADE="$(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print(next(x["file"] for x in j["programs"] if x["source_material"].endswith("DepthFade")))' "$TEMP_ROOT/programs/manifest.json")"
SCENE_ONLY="$(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print(next(x["file"] for x in j["programs"] if x["source_material"].endswith("SceneDepthOnly")))' "$TEMP_ROOT/programs/manifest.json")"
FRAGMENT_ONLY="$(python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); print(next(x["file"] for x in j["programs"] if x["source_material"].endswith("FragmentDepthOnly")))' "$TEMP_ROOT/programs/manifest.json")"
CLASSPATH="$TEMP_ROOT/overlay.zip:$APK" \
LD_LIBRARY_PATH="$TEMP_ROOT/lib:/system/lib64:/vendor/lib64" \
    /system/bin/app_process /system/bin \
    com.solum.engine.vfx.SolumVfxDepthFadePhysicalProof \
    "$TEMP_ROOT/programs/opaque.filamat" "$CONTROL" "$FADE" "$SCENE_ONLY" "$FRAGMENT_ONLY" "$OUTPUT" ${BINDING_PLAN:+"$BINDING_PLAN"} \
    2>&1 | tee "$OUTPUT/device.log"
