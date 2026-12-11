#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk"
LATEST="/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest"
BUILD=0
EXECUTION_MODE="headless"
COOLDOWN_SECONDS="${SOLUM_DEVICE_TWIN_INTER_STAGE_COOLDOWN_SECONDS:-60}"
export SOLUM_DEVICE_TWIN_WARMUP_FRAMES="${SOLUM_DEVICE_TWIN_WARMUP_FRAMES:-80}"
export SOLUM_DEVICE_TWIN_MEASURED_FRAMES="${SOLUM_DEVICE_TWIN_MEASURED_FRAMES:-60}"

usage() {
    echo "usage: $0 [--reuse-apk|--build] [--headless|--activity] [--apk PATH] [--latest DIR]"
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --reuse-apk) BUILD=0; shift ;;
        --build) BUILD=1; shift ;;
        --headless) EXECUTION_MODE="headless"; shift ;;
        --activity) EXECUTION_MODE="activity"; shift ;;
        --apk) APK="$2"; shift 2 ;;
        --latest) LATEST="$2"; shift 2 ;;
        --help|-h) usage; exit 0 ;;
        *) echo "AUTONOMOUS_DEVICE_TWIN=FAIL_UNKNOWN_ARGUMENT_$1"; usage; exit 64 ;;
    esac
done

if [ "$BUILD" = "1" ]; then
    echo "AUTONOMOUS_PHASE=TARGETED_APP_BUILD"
    SOLUM_BUILD_SCOPE=targeted_app \
    SOLUM_CANONICAL_APK_ONLY=1 \
    SOLUM_POST_BUILD_CLEAN=0 \
        bash "$ROOT/tools/agent_build_runner.sh"
fi
case "$COOLDOWN_SECONDS" in
    ''|*[!0-9]*) echo "AUTONOMOUS_DEVICE_TWIN=FAIL_COOLDOWN_INVALID"; exit 64 ;;
esac
if [ ! -s "$APK" ]; then
    echo "AUTONOMOUS_DEVICE_TWIN=FAIL_CANONICAL_APK_MISSING"
    exit 65
fi

APK_SHA="$(sha256sum "$APK" | awk '{print $1}')"
BUILD_ID="$(python3 - "$APK" <<'PY'
import json, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    print(json.loads(archive.read('assets/solum_build_identity.json'))['buildId'])
PY
)"
if [ -z "$BUILD_ID" ] || [ "$BUILD_ID" = "UNKNOWN" ]; then
    echo "AUTONOMOUS_DEVICE_TWIN=FAIL_APK_BUILD_ID_UNKNOWN"
    exit 66
fi

if [ "$EXECUTION_MODE" = "activity" ]; then
    adb_count="$(adb devices 2>/dev/null | awk 'NR>1 && $2 == "device" {count++} END {print count+0}')"
    if [ "$adb_count" = "1" ]; then
        echo "AUTONOMOUS_DEVICE_TWIN=FAIL_ADB_ACTIVITY_MODE_NOT_BOUND_V1"
        echo "OWNER=tools/device_reality_lab/run_solum_autonomous_device_twin.sh"
        echo "EXPECTED=BOUNDED_ADB_INSTALL_LAUNCH_CAPTURE_OWNER"
        echo "ACTUAL=ADB_TRANSPORT_PRESENT_BUT_ACTIVITY_MODE_NOT_IMPLEMENTED"
        echo "ACTION_TAKEN=FAIL_CLOSED_USE_HEADLESS_OR_EXPLICIT_DEVICE_GATE"
        exit 67
    fi
    if termux-am --am-help >/dev/null 2>&1; then
        echo "AUTONOMOUS_DEVICE_TWIN=FAIL_TERMUX_AM_CHANNEL_HAS_NO_INSTALL_AUTHORITY"
        echo "OWNER=TermuxAmSocket+AndroidPackageInstaller"
        echo "EXPECTED=INSTALL_AND_ACTIVITY_CONTROL"
        echo "ACTUAL=ACTIVITY_CHANNEL_ONLY_INSTALL_AUTHORITY_UNPROVEN"
        echo "ACTION_TAKEN=FAIL_CLOSED_USE_HEADLESS_OR_EXPLICIT_DEVICE_GATE"
        exit 68
    fi
    binder_uid="$(/system/bin/content query --uri content://settings/system \
        --projection name:value --where "name='screen_brightness'" 2>&1 \
        | sed -n 's/.*uid=\([0-9][0-9]*\).*/\1/p' | head -1)"
    echo "AUTONOMOUS_DEVICE_TWIN=FAIL_ANDROID_ACTIVITY_CONTROL_CHANNEL_UNAVAILABLE"
    echo "OWNER=AndroidBinderActivityManager"
    echo "REASON_CODE=TERMUX_APP_UID_HAS_NO_ACTIVITY_INSTALL_AUTHORITY"
    echo "INPUT_STATE=adb:0,termux_am_socket:absent,binder_uid:${binder_uid:-UNKNOWN}"
    echo "EXPECTED=PRIVILEGED_ACTIVITY_CONTROL_CHANNEL"
    echo "ACTUAL=HEADLESS_APK_EXECUTION_ONLY"
    echo "ACTION_TAKEN=FAIL_CLOSED_NO_FAKE_INSTALL_OR_LAUNCH"
    exit 69
fi

OUTPUT="$LATEST/device_twin_autonomous/current"
A_DIR="$OUTPUT/A_BOOTSTRAP_SOURCE"
B_DIR="$OUTPUT/B_MATCHED_REPLAY"
C_DIR="$OUTPUT/C_MATCHED_REPLAY"
REFERENCE_CONTEXT="${SOLUM_DEVICE_TWIN_VISUAL_FIXTURE:-$LATEST/device_twin_frame_context.json}"
REFERENCE_PNG="${SOLUM_DEVICE_TWIN_VISUAL_REFERENCE_PNG:-$LATEST/apk_source_frame.png}"
BOUND_FIXTURE="$OUTPUT/bound_visual_fixture.json"
FIXTURE_RECEIPT="$OUTPUT/visual_fixture_binding_receipt.json"
mkdir -p "$A_DIR" "$B_DIR" "$C_DIR"
LOG="$OUTPUT/autonomous_cycle.log"
: > "$LOG"
exec > >(tee -a "$LOG") 2>&1

clear_stage() {
    local directory="$1"
    rm -f -- \
        "$directory/device_twin_termux_full_scene.log" \
        "$directory/termux_frame_context_readback.json" \
        "$directory/termux_full_scene_metrics.json" \
        "$directory/termux_full_scene_source.png"
}
clear_stage "$A_DIR"
clear_stage "$B_DIR"
clear_stage "$C_DIR"
rm -f -- "$OUTPUT/autonomous_result.json" "$OUTPUT/autonomous_result.txt"
if [ ! -s "$REFERENCE_CONTEXT" ] || [ ! -s "$REFERENCE_PNG" ]; then
    echo "AUTONOMOUS_DEVICE_TWIN=FAIL_ACCEPTED_VISUAL_FIXTURE_MISSING"
    echo "OWNER=DeviceTwinAcceptedVisualFixture"
    echo "EXPECTED=$REFERENCE_CONTEXT + $REFERENCE_PNG"
    echo "ACTUAL=MISSING"
    echo "ACTION_TAKEN=FAIL_CLOSED_NO_GRAY_BOOTSTRAP_SUBSTITUTION"
    exit 71
fi
python3 "$ROOT/tools/device_reality_lab/bind_device_twin_visual_fixture.py" \
    --apk "$APK" --reference "$REFERENCE_CONTEXT" \
    --output "$BOUND_FIXTURE" --receipt "$FIXTURE_RECEIPT"

cooldown() {
    local remaining="$COOLDOWN_SECONDS"
    while [ "$remaining" -gt 0 ]; do
        local slice=30
        if [ "$remaining" -lt "$slice" ]; then slice="$remaining"; fi
        echo "AUTONOMOUS_COOLDOWN_REMAINING_SECONDS=$remaining"
        sleep "$slice"
        remaining=$((remaining - slice))
    done
}

echo "AUTONOMOUS_EXECUTION=APK_BYTECODE_AND_NATIVE_LIBS_VIA_APP_PROCESS"
echo "AUTONOMOUS_GPU=PHYSICAL_MALI_VULKAN"
echo "AUTONOMOUS_PHASE=P0_ACCEPTED_VISUAL_FIXTURE_PRIMER"
bash "$ROOT/tools/device_reality_lab/run_device_twin_v2_full_scene.sh" \
    "$APK" "$BOUND_FIXTURE" "$A_DIR" NONE SOURCE P0_ACCEPTED_VISUAL_FIXTURE

BOOTSTRAP_CONTEXT="$A_DIR/termux_frame_context_readback.json"
if [ ! -s "$BOOTSTRAP_CONTEXT" ]; then
    echo "AUTONOMOUS_DEVICE_TWIN=FAIL_BOOTSTRAP_CONTEXT_MISSING"
    exit 70
fi
cooldown

echo "AUTONOMOUS_PHASE=B_MATCHED_REPLAY"
bash "$ROOT/tools/device_reality_lab/run_device_twin_v2_full_scene.sh" \
    "$APK" "$BOOTSTRAP_CONTEXT" "$B_DIR" NONE SOURCE B_MATCHED_REPLAY
cooldown

echo "AUTONOMOUS_PHASE=C_MATCHED_REPLAY_STABILITY_ANCHOR"
bash "$ROOT/tools/device_reality_lab/run_device_twin_v2_full_scene.sh" \
    "$APK" "$BOOTSTRAP_CONTEXT" "$C_DIR" NONE SOURCE C_MATCHED_REPLAY

echo "AUTONOMOUS_PHASE=FAIL_CLOSED_UDS_CLOUD_PARITY_VERIFICATION"
python3 "$ROOT/tools/device_reality_lab/verify_autonomous_headless.py" \
    --apk "$APK" \
    --primer "$A_DIR" \
    --a "$B_DIR" \
    --b "$C_DIR" \
    --visual-reference "$REFERENCE_PNG" \
    --fixture-receipt "$FIXTURE_RECEIPT" \
    --output-json "$OUTPUT/autonomous_result.json" \
    --output-txt "$OUTPUT/autonomous_result.txt"

cp "$OUTPUT/autonomous_result.txt" \
    /storage/emulated/0/Download/SOLUM_TERMUX_AUTONOMOUS_DEVICE_TWIN_V1_RESULT.txt
echo "AUTONOMOUS_DEVICE_TWIN=PASS"
echo "BUILD_ID=$BUILD_ID"
echo "APK_SHA256=$APK_SHA"
echo "RESULT=$OUTPUT/autonomous_result.txt"
echo "MANUAL_USER_ACTION=NONE_FOR_HEADLESS_PATCH_AND_GPU_CYCLE"
echo "ANDROID_ACTIVITY_PRESENTED_FPS=SEPARATE_FINAL_DEVICE_GATE"
