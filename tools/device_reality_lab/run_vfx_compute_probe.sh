#!/usr/bin/env bash
# Candidate-only existing Filament/Vulkan path; no APK installation or renderer fork.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_SDK=/data/data/com.termux/files/home/android-sdk
TASK_APK=/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk
TASK_NATIVE="$TASK_ROOT/_work/vfx_compute_native_v1/libfilament-jni.so"
TASK_MANIFEST=/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/ultimate_chain_shield/import_pipeline/gpu_programs/manifest.json
TASK_RESULT="$TASK_ROOT/_work/vfx_compute_native_v1/physical_spawn_proof.json"
TASK_TEMP="$(mktemp -d "$TASK_ROOT/_work/vfx-compute-proof.XXXXXX")"
cleanup_vfx_compute_proof() {
    case "$TASK_TEMP" in "$TASK_ROOT"/_work/vfx-compute-proof.*) find "$TASK_TEMP" -depth -delete;; esac
}
trap cleanup_vfx_compute_proof EXIT
for TASK_FILE in "$TASK_NATIVE" "$TASK_APK" "$TASK_MANIFEST"; do test -s "$TASK_FILE"; done
mkdir -p "$TASK_TEMP/classes" "$TASK_TEMP/lib"
javac -J-Xmx256m -source 8 -target 8 \
    -cp "$TASK_SDK/platforms/android-34/android.jar:$TASK_ROOT/_work/device_twin_java_prereq/filament/classes.jar" \
    -d "$TASK_TEMP/classes" "$TASK_ROOT/tools/device_reality_lab/probes/SolumVfxComputeProbe.java"
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_TEMP/classes" .
"$TASK_SDK/build-tools/35.0.0/d8" -JXmx256M --release --min-api 26 \
    --lib "$TASK_SDK/platforms/android-34/android.jar" --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
unzip -qq -j "$TASK_APK" 'lib/arm64-v8a/*.so' -d "$TASK_TEMP/lib"
cp "$TASK_NATIVE" "$TASK_TEMP/lib/libfilament-jni.so"
set +e
CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" LD_LIBRARY_PATH="$TASK_TEMP/lib:/system/lib64:/vendor/lib64" \
    /system/bin/app_process /system/bin com.google.android.filament.SolumVfxComputeProbe \
    "$TASK_MANIFEST" "$TASK_RESULT" "$TASK_NATIVE" > "$TASK_ROOT/_work/vfx_compute_native_v1/physical_spawn.log" 2>&1
TASK_EXIT=$?
set -e
python3 - "$TASK_RESULT" "$TASK_EXIT" "$TASK_NATIVE" "$TASK_TEMP/overlay.zip" "$TASK_ROOT" <<'PY'
import hashlib,json,sys
from pathlib import Path
path=Path(sys.argv[1]);code=int(sys.argv[2]);native=Path(sys.argv[3])
receipt=json.loads(path.read_bytes()) if path.exists() else {}
receipt['process_exit']=code
receipt['overlay_sha256']=hashlib.sha256(Path(sys.argv[4]).read_bytes()).hexdigest()
root=Path(sys.argv[5]);receipt['diagnostic_sources']={name:hashlib.sha256((root/name).read_bytes()).hexdigest()
    for name in ('tools/device_reality_lab/probes/SolumVfxComputeProbe.cpp',
        'tools/device_reality_lab/probes/SolumVfxComputeProbe.java','tools/device_reality_lab/run_vfx_compute_probe.sh')}
if code and receipt.get('status')!='FAIL':
    receipt.update(status='FAIL',OWNER='ExistingFilamentVulkanComputeCandidate',
        REASON_CODE='NATIVE_PROCESS_EXIT',INPUT_STATE=str(native),EXPECTED='source compute proof completes',
        ACTUAL='exit='+str(code)+';see physical_spawn.log and targeted logcat;root cause unconfirmed',
        ACTION_TAKEN='PRESERVE_DIAGNOSTIC_NO_ACTIVE_BINARY_REPLACEMENT',gpu_executed=False,
        native_sha256=hashlib.sha256(native.read_bytes()).hexdigest())
path.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({key:receipt.get(key) for key in ('status','process_exit','spawn_programs_executed','REASON_CODE','ACTUAL')}))
PY
tail -n 12 "$TASK_ROOT/_work/vfx_compute_native_v1/physical_spawn.log"
exit "$TASK_EXIT"
