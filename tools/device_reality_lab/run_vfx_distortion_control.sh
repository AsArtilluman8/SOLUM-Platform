#!/usr/bin/env bash
# Isolated current-render controls. No APK build/install, no active JNI replacement.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_SDK=/data/data/com.termux/files/home/android-sdk
TASK_APK=/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk
TASK_FORK="$TASK_ROOT/_work/filament_v1714_patchcheck"
TASK_NATIVE="$TASK_ROOT/_work/vfx_compute_native_v1/renderer_candidate/libfilament-jni.so"
TASK_OUTPUT="$TASK_ROOT/_work/vfx_compute_native_v1/renderer_candidate/physical_control"
TASK_ANDROID="$TASK_SDK/platforms/android-34/android.jar"
TASK_FILAMENT="$TASK_ROOT/_work/device_twin_java_prereq/filament/classes.jar"
TASK_MATC="$TASK_ROOT/_work/toolchains/filament_1_71_4_arm/filament/bin/matc"
for TASK_FILE in "$TASK_APK" "$TASK_NATIVE" "$TASK_ANDROID" "$TASK_FILAMENT" "$TASK_MATC";do test -s "$TASK_FILE";done
TASK_FREE=$(df -Pk "$TASK_ROOT" | awk 'NR==2 {print $4}')
test "$TASK_FREE" -ge 196608 || { printf 'STORAGE_BLOCKER=YES FREE_KIB=%s\n' "$TASK_FREE";exit 2; }
mkdir -p "$TASK_OUTPUT"
TASK_TEMP=$(mktemp -d "$TASK_ROOT/_work/vfx-distortion-control.XXXXXX")
cleanup_distortion_control(){
    case "$TASK_TEMP" in "$TASK_ROOT"/_work/vfx-distortion-control.*) find "$TASK_TEMP" -depth -delete;;esac
}
trap cleanup_distortion_control EXIT
mkdir -p "$TASK_TEMP/classes" "$TASK_TEMP/lib" "$TASK_TEMP/programs"
cd "$TASK_ROOT"
PYTHONPATH=tools/ue_asset_tool/src python tools/device_reality_lab/build_vfx_distortion_control.py "$TASK_TEMP/programs"
for TASK_PROGRAM in background accumulation resolve;do
    "$TASK_MATC" -p mobile -a vulkan -o "$TASK_TEMP/programs/$TASK_PROGRAM.filamat" "$TASK_TEMP/programs/$TASK_PROGRAM.mat"
done
javac -J-Xmx192m -source 8 -target 8 -proc:none -cp "$TASK_ANDROID:$TASK_FILAMENT" \
    -d "$TASK_TEMP/classes" tools/device_reality_lab/probes/androidx_annotations/*.java \
    "$TASK_FORK/android/filament-android/src/main/java/com/google/android/filament/View.java" \
    "$TASK_FORK/android/filament-android/src/main/java/com/google/android/filament/MaterialInstance.java" \
    tools/device_reality_lab/probes/SolumVfxDiagnosticPanic.java \
    tools/device_reality_lab/probes/SolumVfxDistortionPhysicalProof.java
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_TEMP/classes" .
java -Xmx192m -cp "$TASK_SDK/build-tools/35.0.0/lib/d8.jar" com.android.tools.r8.D8 \
    --release --min-api 26 --lib "$TASK_ANDROID" --classpath "$TASK_APK" \
    --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
unzip -qq -j "$TASK_APK" 'lib/arm64-v8a/libc++_shared.so' -d "$TASK_TEMP/lib"
cp "$TASK_NATIVE" "$TASK_TEMP/lib/libfilament-jni.so"
sha256sum "$TASK_NATIVE" "$TASK_APK" "$TASK_TEMP/overlay.zip" "$TASK_TEMP/programs"/*.filamat > "$TASK_OUTPUT/identity.sha256"
printf '{"status":"STARTED_NOT_PASS","whole_effect_parity":false}\n' > "$TASK_OUTPUT/truth.json"
set +e
CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" LD_LIBRARY_PATH="$TASK_TEMP/lib:/system/lib64:/vendor/lib64" \
    /system/bin/app_process /system/bin com.solum.engine.vfx.SolumVfxDistortionPhysicalProof \
    "$TASK_TEMP/programs/background.filamat" "$TASK_TEMP/programs/accumulation.filamat" \
    "$TASK_TEMP/programs/resolve.filamat" "$TASK_OUTPUT" > "$TASK_OUTPUT/device.log" 2>&1
TASK_EXIT=$?
set -e
python - "$TASK_OUTPUT/truth.json" "$TASK_EXIT" <<'PY'
from pathlib import Path
import json,sys
p=Path(sys.argv[1]);d=json.loads(p.read_text());code=int(sys.argv[2]);d['process_exit']=code
if code and d.get('status')!='FAIL':
    d.update(status='FAIL',OWNER='SourceDistortionPhysicalControl',REASON_CODE='PROCESS_EXIT',
        INPUT_STATE='isolated native candidate',EXPECTED='current-render controls complete',
        ACTUAL='exit='+str(code)+'; see device.log; root cause not confirmed',
        ACTION_TAKEN='PRESERVE_RECEIPT_AND_LOG_NO_ACTIVE_REPLACEMENT')
p.write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d))
PY
tail -n 8 "$TASK_OUTPUT/device.log"
exit "$TASK_EXIT"
