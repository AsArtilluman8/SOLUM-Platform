#!/usr/bin/env bash
# Target Android typed-state admission only; NOT GPU rendering or visual parity.
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_CLASSES=${1:?compiled current classes directory required}
TASK_PACKET=${2:?source packet required}
TASK_OUTPUT=${3:?owned control output directory required}
TASK_SDK=/data/data/com.termux/files/home/android-sdk
TASK_APK=/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk
test -s "$TASK_PACKET"
TASK_PACKETS=("$TASK_PACKET")
if [[ "$TASK_PACKET" == *.json ]]; then
    mapfile -t TASK_PACKETS < <(python3 - "$TASK_PACKET" <<'PY'
import hashlib,json,sys
from pathlib import Path
path=Path(sys.argv[1]);manifest=json.loads(path.read_text())
assert manifest['schema']=='SOLUM_RECORDED_OWNER_PACK_V1'
rows=manifest['components'];assert 1<=len(rows)<=32
assert len({r['instance_id'] for r in rows})==len(rows)
assert len({r['packet'] for r in rows})==len(rows)
paths=[]
for row in rows:
    packet=Path(row['packet']).resolve()
    assert packet.parent==path.resolve().parent and '\n' not in str(packet)
    assert hashlib.sha256(packet.read_bytes()).hexdigest()==row['packet_sha256']
    assert set(row['tracks'].values())=={manifest['shared_steps']}
    paths.append(str(packet))
print('\n'.join(paths))
PY
)
    test "${#TASK_PACKETS[@]}" -gt 0
fi
test -s "$TASK_CLASSES/com/solum/engine/vfx/SolumVfxRecordedSource.class"
test -s "$TASK_CLASSES/com/solum/engine/vfx/SolumVfxRecordedSourceHostCheck.class"
TASK_FREE=$(df -Pk "$TASK_ROOT" | awk 'NR==2 {print $4}')
test "$TASK_FREE" -ge 131072 || { printf 'STORAGE_BLOCKER=YES FREE_KIB=%s\n' "$TASK_FREE";exit 2; }
mkdir -p "$TASK_OUTPUT"
TASK_TEMP=$(mktemp -d "$TASK_ROOT/_work/vfx-recorded-state-control.XXXXXX")
cleanup_recorded_control(){
    case "$TASK_TEMP" in "$TASK_ROOT"/_work/vfx-recorded-state-control.*) find "$TASK_TEMP" -depth -delete;;esac
}
trap cleanup_recorded_control EXIT
jar cf "$TASK_TEMP/classes.jar" -C "$TASK_CLASSES" .
java -Xmx192m -cp "$TASK_SDK/build-tools/35.0.0/lib/d8.jar" com.android.tools.r8.D8 \
    --release --min-api 26 --lib "$TASK_SDK/android.jar" --classpath "$TASK_APK" \
    --output "$TASK_TEMP/overlay.zip" "$TASK_TEMP/classes.jar"
sha256sum "$TASK_PACKET" "${TASK_PACKETS[@]}" "$TASK_TEMP/overlay.zip" "$TASK_APK" > "$TASK_OUTPUT/identity.sha256"
set +e
CLASSPATH="$TASK_TEMP/overlay.zip:$TASK_APK" \
    /system/bin/app_process /system/bin com.solum.engine.vfx.SolumVfxRecordedSourceHostCheck \
    "${TASK_PACKETS[@]}" > "$TASK_OUTPUT/device.log" 2>&1
TASK_EXIT=$?
set -e
python3 - "$TASK_OUTPUT" "$TASK_EXIT" "${#TASK_PACKETS[@]}" <<'PY'
from pathlib import Path
import json,sys
root=Path(sys.argv[1]);code=int(sys.argv[2]);log=(root/'device.log').read_text(errors='replace')
import re
matches=re.findall(r'RECORDED_HOST_ADMISSION_PASS samples=(\d+) particles=(\d+) lanes=(\d+) componentPoses=(\d+)',log)
passed=code==0 and len(matches)==int(sys.argv[3])
receipt=dict(status='PASS' if passed else 'FAIL',mode='ANDROID_TYPED_STATE_ADMISSION',
    process_exit=code,GPU_RENDERED=False,visual_parity='NOT_TESTED',
    expected_packets=int(sys.argv[3]),admitted_packets=len(matches),
    samples=sum(int(m[0]) for m in matches),particles=sum(int(m[1]) for m in matches),
    lanes=sum(int(m[2]) for m in matches),component_pose_frames=sum(int(m[3]) for m in matches))
if not passed:receipt.update(OWNER='RecordedSourceAndroidControl',REASON_CODE='TARGET_ADMISSION_FAILED',
    INPUT_STATE='current compiled classes and original source packet',EXPECTED='Independent all-field admission',
    ACTUAL='exit='+str(code)+'; see device.log',ACTION_TAKEN='PRESERVE_EVIDENCE_NO_VIDEO_CLAIM')
(root/'truth.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
if not passed:sys.exit(1)
PY
tail -n 3 "$TASK_OUTPUT/device.log"
exit "$TASK_EXIT"
