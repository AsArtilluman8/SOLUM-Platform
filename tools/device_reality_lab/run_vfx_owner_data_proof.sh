#!/usr/bin/env bash
# Bounded data/body proof; optional native Vulkan control binding/steps, no
# rendered frames, material/native build or APK install. Both gates share overlay.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_SDK="${ANDROID_SDK_ROOT:-/data/data/com.termux/files/home/android-sdk}"
TASK_ANDROID="$TASK_SDK/platforms/android-34/android.jar"
TASK_FILAMENT="$TASK_ROOT/_work/device_twin_java_prereq/filament/classes.jar"
TASK_CLASSES="$TASK_ROOT/apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes"
TASK_APK="${SOLUM_VFX_SOURCE_APK:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
TASK_MODE=owner
if [[ "${1:-}" == --source-spawn ]]; then TASK_MODE=source_spawn; shift; fi
if [[ "${1:-}" == --source-update ]]; then TASK_MODE=source_update; shift; fi
if [[ "${1:-}" == --source-stage-batch ]]; then TASK_MODE=source_stage_batch; shift; fi
if [[ "${1:-}" == --source-controller-native ]]; then TASK_MODE=source_controller_native; shift; fi
if [[ "${1:-}" == --source-controller-gpu-native ]]; then TASK_MODE=source_controller_gpu_native; shift; fi
TASK_PACKET="${1:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/owner_execution_routes.json}"
TASK_SCALARS="${2:-}"
TASK_EMITTER="${3:-}"
TASK_NATIVE_CURVES="${4:-}"
TASK_GPU_ROOT="${5:-}"
if [[ "$TASK_MODE" == source_controller_gpu_native ]]; then
    test -s "$TASK_SCALARS"; test -s "$TASK_EMITTER"; test -s "$TASK_NATIVE_CURVES"
    test -s "$TASK_GPU_ROOT/manifest.json"; test -s "$TASK_GPU_ROOT/compaction_manifest.json"
fi
if [[ "$TASK_MODE" == source_spawn || "$TASK_MODE" == source_update || "$TASK_MODE" == source_stage_batch ]]; then test -s "$TASK_SCALARS"; test -n "$TASK_EMITTER"; fi
if [[ "$TASK_MODE" == source_stage_batch ]]; then test -s "$TASK_EMITTER"; fi
if [[ "$TASK_MODE" == source_controller_native ]]; then test -s "$TASK_SCALARS"; test -s "$TASK_EMITTER"; fi
if [[ "$TASK_MODE" == source_controller_native && -n "$TASK_NATIVE_CURVES" ]]; then test -s "$TASK_NATIVE_CURVES"; fi
for TASK_INPUT in "$TASK_ANDROID" "$TASK_FILAMENT" "$TASK_APK" "$TASK_PACKET"; do
    test -s "$TASK_INPUT"
done
test -d "$TASK_CLASSES"
TASK_TEMP="$(mktemp -d "$TASK_ROOT/_work/owner-data-proof.XXXXXX")"
cleanup_owner_data_proof() {
    # Only this invocation's private, generated scratch, never donor inputs.
    case "$TASK_TEMP" in "$TASK_ROOT"/_work/owner-data-proof.*) find "$TASK_TEMP" -depth -delete;; esac
}
trap cleanup_owner_data_proof EXIT
cd "$TASK_ROOT"
javac -J-Xmx256m -source 8 -target 8 -Xprefer:source -sourcepath apps/engine/src/main/java \
    -cp "$TASK_ANDROID:$TASK_FILAMENT:$TASK_CLASSES" -d "$TASK_TEMP/classes" \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java \
    tools/device_reality_lab/probes/SolumVfxComputeProbe.java \
    tools/device_reality_lab/probes/SolumVfxSourceGpuDiagnostic.java \
    tools/device_reality_lab/probes/SolumVfxOwnerDataProof.java
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_TEMP/classes" .
"$TASK_SDK/build-tools/35.0.0/d8" -JXmx256M --release --min-api 26 --lib "$TASK_ANDROID" \
    --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
sha256sum "$TASK_PACKET" "$TASK_TEMP/overlay.zip"
if [[ "$TASK_MODE" == source_controller_native || "$TASK_MODE" == source_controller_gpu_native ]]; then
    TASK_NATIVE="$TASK_ROOT/_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.so"
    if [[ "$TASK_MODE" == source_controller_gpu_native ]]; then TASK_NATIVE="$TASK_ROOT/_work/vfx_compute_native_v1/libfilament-jni.so"; fi
    test -s "$TASK_NATIVE"
    mkdir -p "$TASK_TEMP/lib"
    unzip -qq -j "$TASK_APK" 'lib/arm64-v8a/*.so' -d "$TASK_TEMP/lib"
    cp "$TASK_NATIVE" "$TASK_TEMP/lib/libfilament-jni.so"
    sha256sum "$TASK_APK" "$TASK_NATIVE" > "$(dirname "$TASK_PACKET")/source_controller_native_identity.sha256"
    TASK_CONTROLLER_FLAG=--source-controller-native
    if [[ "$TASK_MODE" == source_controller_gpu_native ]]; then TASK_CONTROLLER_FLAG=--source-controller-gpu-native; fi
    CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" LD_LIBRARY_PATH="$TASK_TEMP/lib:/system/lib64:/vendor/lib64" \
        /system/bin/app_process /system/bin com.solum.engine.vfx.SolumVfxOwnerDataProof \
        "$TASK_CONTROLLER_FLAG" "$TASK_PACKET" "$TASK_SCALARS" "$TASK_EMITTER" ${TASK_NATIVE_CURVES:+"$TASK_NATIVE_CURVES"} ${TASK_GPU_ROOT:+"$TASK_GPU_ROOT"}
    exit
fi
if [[ "$TASK_MODE" == source_spawn || "$TASK_MODE" == source_update || "$TASK_MODE" == source_stage_batch ]]; then
    TASK_SOURCE_FLAG=--source-spawn
    if [[ "$TASK_MODE" == source_update ]]; then TASK_SOURCE_FLAG=--source-update; fi
    if [[ "$TASK_MODE" == source_stage_batch ]]; then TASK_SOURCE_FLAG=--source-stage-batch; fi
    CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" /system/bin/app_process /system/bin \
        com.solum.engine.vfx.SolumVfxOwnerDataProof "$TASK_SOURCE_FLAG" "$TASK_PACKET" "$TASK_SCALARS" "$TASK_EMITTER"
else
    CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" /system/bin/app_process /system/bin \
        com.solum.engine.vfx.SolumVfxOwnerDataProof "$TASK_PACKET" ${TASK_SCALARS:+"$TASK_SCALARS"}
fi
