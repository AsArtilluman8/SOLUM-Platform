#!/usr/bin/env bash
# Matched full-scene GPU cost of the existing current Structure depth View opt-in.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
OUTPUT="${2:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/warrior_depthfade_full_scene_v1}"
SDK="${ANDROID_SDK_ROOT:-/data/data/com.termux/files/home/android-sdk}"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
FILAMENT_JAR="$ROOT/_work/device_twin_java_prereq/filament/classes.jar"
GLTFIO_JAR="$ROOT/_work/device_twin_java_prereq/gltfio/classes.jar"
UTILS_JAR="$ROOT/_work/device_twin_java_prereq/utils/classes.jar"
APP_CLASSES="$ROOT/apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes"
FORK="$ROOT/_work/filament_v1714_patchcheck"
NATIVE="$FORK/out/cmake-filament-jni-arm64-v5/libfilament-jni.so"
for FILE in "$APK" "$ANDROID_JAR" "$FILAMENT_JAR" "$GLTFIO_JAR" \
        "$UTILS_JAR" "$NATIVE"; do
    test -s "$FILE" || { printf 'DEPTH_FULL_SCENE_PREREQUISITE_MISSING=%s\n' "$FILE"; exit 2; }
done
test -d "$APP_CLASSES"
mkdir -p "$OUTPUT"
TEMP_ROOT="$(mktemp -d /tmp/solum-vfx-depth-scene.XXXXXX)"
cleanup_depth_scene_temp() { find "$TEMP_ROOT" -depth -delete; }
trap cleanup_depth_scene_temp EXIT
mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/lib"
cd "$ROOT"
javac -source 8 -target 8 -proc:none \
    -cp "$ANDROID_JAR:$FILAMENT_JAR:$GLTFIO_JAR:$UTILS_JAR:$APP_CLASSES" \
    -d "$TEMP_ROOT/classes" \
    tools/device_reality_lab/probes/androidx_annotations/*.java \
    "$FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
    apps/engine/src/main/java/com/solum/engine/runtime/SolumDeviceTwinHeadlessRunner.java
jar cf "$TEMP_ROOT/classes.jar" \
    -C "$TEMP_ROOT/classes" com/google/android/filament \
    -C "$TEMP_ROOT/classes" com/solum/engine/runtime
"$SDK/build-tools/35.0.0/d8" --release --min-api 26 --lib "$ANDROID_JAR" \
    --classpath "$APK" --output "$TEMP_ROOT/overlay.zip" "$TEMP_ROOT/classes.jar"
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP_ROOT/lib"
cp "$NATIVE" "$TEMP_ROOT/lib/libfilament-jni.so"
sha256sum "$APK" "$NATIVE" "$TEMP_ROOT/overlay.zip" > "$OUTPUT/identity.sha256"
for STAGE in A0_SOURCE B_OPTIN A1_SOURCE; do
    mkdir -p "$OUTPUT/$STAGE"
    case "$STAGE" in
        B_OPTIN) DEPTH=1 ;;
        *) DEPTH=0 ;;
    esac
    printf 'STAGE=%s DEPTH=%s\n' "$STAGE" "$DEPTH"
    SOLUM_VFX_SCENE_DEPTH_PROBE="$DEPTH" \
    SOLUM_DEVICE_TWIN_WARMUP_FRAMES=16 \
    SOLUM_DEVICE_TWIN_MEASURED_FRAMES=40 \
    CLASSPATH="$TEMP_ROOT/overlay.zip:$APK" \
    LD_LIBRARY_PATH="$TEMP_ROOT/lib:/system/lib64:/vendor/lib64" \
        /system/bin/app_process /system/bin \
        com.solum.engine.runtime.SolumDeviceTwinHeadlessRunner \
        "$APK" NONE "$OUTPUT/$STAGE" NONE \
        2>&1 | tee "$OUTPUT/$STAGE/device.log"
    test -s "$OUTPUT/$STAGE/termux_full_scene_source.png"
    test -s "$OUTPUT/$STAGE/termux_full_scene_metrics.json"
done
