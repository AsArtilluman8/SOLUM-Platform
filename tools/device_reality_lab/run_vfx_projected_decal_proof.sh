#!/usr/bin/env bash
# Bounded actual depth/projection/fade/restore proof. No APK or native build.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
TASK_OUTPUT="${2:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/projected_decal_v1}"
TASK_BINDINGS="${3:-}"
TASK_SCALARS="${4:-}"
TASK_OWNERS="${5:-}"
TASK_TIMELINES="${6:-}"
TASK_COMPONENTS="${SOLUM_VFX_COMPONENT_TREE_PACKET_DIR:-}"
TASK_SHARED_PROJECTION="${SOLUM_VFX_SHARED_PROJECTION_PROOF:-0}"
TASK_SOURCE_VOLUME="${SOLUM_VFX_SOURCE_VOLUME_PROOF:-0}"
TASK_SDK="/data/data/com.termux/files/home/android-sdk"
TASK_ANDROID="$TASK_SDK/platforms/android-34/android.jar"
TASK_FILAMENT="$TASK_ROOT/_work/device_twin_java_prereq/filament/classes.jar"
TASK_FORK="$TASK_ROOT/_work/filament_v1714_patchcheck"
TASK_NATIVE="$TASK_FORK/out/cmake-filament-jni-arm64-v5/libfilament-jni.so"
TASK_MATC="$TASK_ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc"
for TASK_FILE in "$TASK_APK" "$TASK_ANDROID" "$TASK_FILAMENT" "$TASK_NATIVE" "$TASK_MATC"; do
    test -s "$TASK_FILE" || { printf 'PROJECTED_DECAL_PREREQUISITE_MISSING=%s\n' "$TASK_FILE"; exit 2; }
done
TASK_FREE=$(df -Pk "$TASK_ROOT" | awk 'NR==2 {print $4}')
test "$TASK_FREE" -ge 196608 || { printf 'STORAGE_BLOCKER=YES FREE_KIB=%s REQUIRED_KIB=196608\n' "$TASK_FREE"; exit 2; }
mkdir -p "$TASK_OUTPUT"
TASK_TEMP=$(mktemp -d /tmp/solum-projected-decal.XXXXXX)
cleanup_projected_decal() { find "$TASK_TEMP" -depth -delete; }
trap cleanup_projected_decal EXIT
mkdir -p "$TASK_TEMP/classes" "$TASK_TEMP/lib" "$TASK_TEMP/programs"
cd "$TASK_ROOT"
TASK_COMPONENT_SOURCES=()
if test -f apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxComponentTree.java; then
    TASK_COMPONENT_SOURCES+=(apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxComponentTree.java)
fi
TASK_PROJECTION_FLAGS=()
if test "$TASK_SOURCE_VOLUME" = 1; then
    test -n "$TASK_COMPONENTS" && test -n "$TASK_OWNERS" && test "$TASK_SHARED_PROJECTION" = 0 || { printf 'SOURCE_VOLUME_SCOPE_MISSING\n'; exit 2; }
    TASK_PROJECTION_FLAGS+=(--source-component-volume)
fi
if test "$TASK_SHARED_PROJECTION" = 1; then
    test -z "$TASK_BINDINGS$TASK_COMPONENTS" || { printf 'SHARED_PROJECTION_SCOPE_OVERLAP\n'; exit 2; }
    TASK_PROJECTION_FLAGS+=(--per-renderable-projection)
fi
PYTHONPATH=tools/ue_asset_tool/src python tools/device_reality_lab/build_vfx_depthfade_physical_proof.py \
    "$TASK_TEMP/programs" --projected-decal "${TASK_PROJECTION_FLAGS[@]}"
"$TASK_MATC" -p mobile -a vulkan -o "$TASK_TEMP/projected.filamat" "$TASK_TEMP/programs/projected.mat"
"$TASK_MATC" -p mobile -a vulkan -o "$TASK_TEMP/opaque.filamat" tools/device_reality_lab/probes/vfx_depthfade_opaque.mat
javac -J-Xmx256m -source 8 -target 8 -proc:none -Xprefer:source -sourcepath apps/engine/src/main/java \
    -cp "$TASK_ANDROID:$TASK_FILAMENT:$TASK_ROOT/apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes" \
    -d "$TASK_TEMP/classes" tools/device_reality_lab/probes/androidx_annotations/*.java \
    "$TASK_FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxHalfFloatTexture.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxImportedSemanticAdapter.java \
    "${TASK_COMPONENT_SOURCES[@]}" \
    tools/device_reality_lab/probes/SolumVfxDepthFadePhysicalProof.java
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_TEMP/classes" .
java -Xmx256m -cp "$TASK_SDK/build-tools/35.0.0/lib/d8.jar" com.android.tools.r8.D8 \
    --release --min-api 26 --lib "$TASK_ANDROID" --classpath "$TASK_APK" \
    --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
unzip -qq -j "$TASK_APK" 'lib/arm64-v8a/libc++_shared.so' -d "$TASK_TEMP/lib"
cp "$TASK_NATIVE" "$TASK_TEMP/lib/libfilament-jni.so"
sha256sum "$TASK_APK" "$TASK_NATIVE" "$TASK_TEMP/overlay.zip" "$TASK_TEMP/projected.filamat" \
    "$TASK_TEMP/opaque.filamat" tools/ue_asset_tool/src/ueassettool/material_kernel.py \
    tools/device_reality_lab/probes/SolumVfxDepthFadePhysicalProof.java > "$TASK_OUTPUT/identity.sha256"
PYTHONPATH=tools/ue_asset_tool/src python -c 'import sys;from ueassettool.cli import _json_dump;_json_dump({"schema":"solum.projected-decal-physical-proof/v1","status":"STARTED_NOT_PASS"},sys.argv[1])' "$TASK_OUTPUT/truth.json"
TASK_ARGS=(--projected-decal "$TASK_TEMP/opaque.filamat" "$TASK_TEMP/projected.filamat" "$TASK_OUTPUT")
if test "$TASK_SHARED_PROJECTION" = 1; then
    TASK_ARGS=(--shared-projection "$TASK_TEMP/opaque.filamat" "$TASK_TEMP/projected.filamat" "$TASK_OUTPUT")
fi
if test -n "$TASK_COMPONENTS"; then
    test -d "$TASK_COMPONENTS" || { printf 'SOURCE_COMPONENT_PACKET_DIRECTORY_MISSING\n'; exit 2; }
    test -z "$TASK_BINDINGS" || { printf 'SOURCE_COMPONENT_AND_MATERIAL_PROOF_SCOPE_OVERLAP\n'; exit 2; }
    TASK_ARGS=(--source-component-tree "$TASK_COMPONENTS" "$TASK_OUTPUT")
    if test -n "$TASK_OWNERS"; then
        test -s "$TASK_OWNERS" || { printf 'SOURCE_COMPONENT_OWNER_BINDING_MISSING\n'; exit 2; }
        TASK_ARGS+=("$TASK_OWNERS");sha256sum "$TASK_OWNERS" >> "$TASK_OUTPUT/identity.sha256"
    fi
    if test "$TASK_SOURCE_VOLUME" = 1; then TASK_ARGS+=("$TASK_TEMP/projected.filamat"); fi
    for TASK_PLAN in "$TASK_COMPONENTS"/*.actor_plan.json; do sha256sum "$TASK_PLAN" >> "$TASK_OUTPUT/identity.sha256"; done
fi
if test -n "$TASK_BINDINGS"; then
    test -s "$TASK_BINDINGS" && test -s "$TASK_SCALARS" || { printf 'SOURCE_DECAL_INPUT_PACKET_MISSING\n'; exit 2; }
    sha256sum "$TASK_BINDINGS" "$TASK_SCALARS" >> "$TASK_OUTPUT/identity.sha256"
    TASK_ARGS=(--source-owner-decal "$TASK_TEMP/opaque.filamat" "$TASK_BINDINGS" "$TASK_SCALARS" "$TASK_OUTPUT")
    if test -n "$TASK_OWNERS"; then
        test -s "$TASK_OWNERS" || { printf 'SOURCE_OWNER_PACKET_MISSING\n'; exit 2; }
        sha256sum "$TASK_OWNERS" >> "$TASK_OUTPUT/identity.sha256"
        TASK_ARGS+=("$TASK_OWNERS")
        if test -n "$TASK_TIMELINES"; then
            test -s "$TASK_TIMELINES" || { printf 'SOURCE_TIMELINE_PACKET_MISSING\n'; exit 2; }
            sha256sum "$TASK_TIMELINES" >> "$TASK_OUTPUT/identity.sha256"
            TASK_ARGS+=("$TASK_TIMELINES")
        fi
    fi
fi
if CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" LD_LIBRARY_PATH="$TASK_TEMP/lib:/system/lib64:/vendor/lib64" \
    timeout 90s /system/bin/app_process /system/bin com.solum.engine.vfx.SolumVfxDepthFadePhysicalProof \
    "${TASK_ARGS[@]}" \
    > "$TASK_OUTPUT/device.log" 2>&1; then
    tail -8 "$TASK_OUTPUT/device.log"
else
    TASK_EXIT=$?
    PYTHONPATH=tools/ue_asset_tool/src python -c 'import sys;from ueassettool.cli import _json_dump;_json_dump({"schema":"solum.projected-decal-physical-proof/v1","status":"FAIL","owner":"ProjectedDecal","reason_code":"NATIVE_PROCESS_EXIT","actual_exit":int(sys.argv[2]),"expected":"Projection/fade/clip/restore PASS and process exit0","input_state":"identity.sha256;device.log","action_taken":"Keep causal evidence;no parity credit"},sys.argv[1])' "$TASK_OUTPUT/truth.json" "$TASK_EXIT"
    tail -20 "$TASK_OUTPUT/device.log"
    exit "$TASK_EXIT"
fi
