#!/usr/bin/env bash
# Real native assignment/update/restore canary only. No effect video or FPS test.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
TASK_OUTPUT="${2:-/storage/emulated/0/Download/SOLUM_VFX_DONORS/proof/native_material_slot_v1}"
TASK_SDK="/data/data/com.termux/files/home/android-sdk"
TASK_ANDROID="$TASK_SDK/platforms/android-34/android.jar"
TASK_FILAMENT="$TASK_ROOT/_work/device_twin_java_prereq/filament/classes.jar"
TASK_NATIVE="$TASK_ROOT/_work/filament_v1714_patchcheck/out/cmake-filament-jni-arm64-v5/libfilament-jni.so"
TASK_MATC="$TASK_ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc"
for TASK_FILE in "$TASK_APK" "$TASK_ANDROID" "$TASK_FILAMENT" "$TASK_NATIVE" "$TASK_MATC"; do
    test -s "$TASK_FILE" || { printf 'NATIVE_SLOT_PREREQUISITE_MISSING=%s\n' "$TASK_FILE"; exit 2; }
done
TASK_FREE=$(df -Pk "$TASK_ROOT" | awk 'NR==2 {print $4}')
test "$TASK_FREE" -ge 196608 || { printf 'STORAGE_BLOCKER=YES FREE_KIB=%s REQUIRED_KIB=196608\n' "$TASK_FREE"; exit 2; }
mkdir -p "$TASK_OUTPUT"
TASK_TEMP=$(mktemp -d /tmp/solum-native-slot.XXXXXX)
cleanup_native_slot() { find "$TASK_TEMP" -depth -delete; }
trap cleanup_native_slot EXIT
mkdir -p "$TASK_TEMP/classes" "$TASK_TEMP/lib"
cd "$TASK_ROOT"
"$TASK_MATC" -p mobile -a vulkan -o "$TASK_TEMP/canary.filamat" tools/device_reality_lab/probes/vfx_material_slot_canary.mat
javac -J-Xmx256m -source 8 -target 8 -proc:none -Xprefer:source -sourcepath apps/engine/src/main/java \
    -cp "$TASK_ANDROID:$TASK_FILAMENT:$TASK_ROOT/apps/engine/build/intermediates/javac/debug/compileDebugJavaWithJavac/classes" \
    -d "$TASK_TEMP/classes" \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumVfxRuntime.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java \
    apps/engine/src/main/java/com/solum/engine/runtime/authoring/SolumCurveAssetV1.java \
    tools/device_reality_lab/probes/SolumVfxMaterialSlotPhysicalProof.java
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_TEMP/classes" .
java -Xmx256m -cp "$TASK_SDK/build-tools/35.0.0/lib/d8.jar" com.android.tools.r8.D8 \
    --release --min-api 26 --lib "$TASK_ANDROID" --classpath "$TASK_APK" \
    --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
# Only the necessary runtime libraries, not every compressed library in the APK.
unzip -qq -j "$TASK_APK" 'lib/arm64-v8a/libc++_shared.so' -d "$TASK_TEMP/lib"
cp "$TASK_NATIVE" "$TASK_TEMP/lib/libfilament-jni.so"
sha256sum "$TASK_APK" "$TASK_NATIVE" "$TASK_TEMP/overlay.zip" "$TASK_TEMP/canary.filamat" \
    tools/device_reality_lab/probes/SolumVfxMaterialSlotPhysicalProof.java \
    apps/engine/src/main/java/com/solum/engine/vfx/SolumFilamentVfxMaterialScalars.java > "$TASK_OUTPUT/identity.sha256"
# Do not leave an old PASS under the new run's identity if the process exits.
PYTHONPATH=tools/ue_asset_tool/src python -c 'import sys;from ueassettool.cli import _json_dump;_json_dump({"schema":"solum.native-material-slot-canary/v1","status":"STARTED_NOT_PASS"},sys.argv[1])' "$TASK_OUTPUT/truth.json"
if CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" \
    LD_LIBRARY_PATH="$TASK_TEMP/lib:/system/lib64:/vendor/lib64" \
    timeout 90s /system/bin/app_process /system/bin com.solum.engine.vfx.SolumVfxMaterialSlotPhysicalProof \
    "$TASK_TEMP/canary.filamat" "$TASK_OUTPUT/truth.json" > "$TASK_OUTPUT/device.log" 2>&1; then
    tail -5 "$TASK_OUTPUT/device.log"
else
    TASK_EXIT=$?
    PYTHONPATH=tools/ue_asset_tool/src python -c 'import sys;from ueassettool.cli import _json_dump;_json_dump({"schema":"solum.native-material-slot-canary/v1","status":"FAIL","owner":"NativeMaterialSlotCanary","reason_code":"NATIVE_PROCESS_EXIT","input_state":"Bounded diagnostic Vulkan/JNI run; identity.sha256 and device.log preserved","expected":"Process exit0 plus native/pixel PASS receipt","actual":{"exit_code":int(sys.argv[2])},"action_taken":"Keep evidence; do not award parity or gate progress","cause":"Not established by exit code alone; inspect device.log and external process termination evidence"},sys.argv[1])' "$TASK_OUTPUT/truth.json" "$TASK_EXIT"
    tail -20 "$TASK_OUTPUT/device.log"
    printf 'OWNER=NativeMaterialSlotCanary REASON_CODE=NATIVE_PROCESS_EXIT ACTUAL=%s ACTION_TAKEN=KEEP_LOG_NO_PASS\n' "$TASK_EXIT"
    exit "$TASK_EXIT"
fi
