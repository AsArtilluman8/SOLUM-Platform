#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
CONTEXT="${2:-NONE}"
MANIFEST="${3:-$ROOT/tools/device_reality_lab/device_twin_v3_noop_manifest.json}"
OUTPUT="${4:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_twin_v3}"
SDK_ROOT="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/data/data/com.termux/files/home/android-sdk}}"
COOLDOWN_SECONDS="${SOLUM_DEVICE_TWIN_INTER_STAGE_COOLDOWN_SECONDS:-60}"

if [ ! -f "$APK" ] || [ ! -f "$MANIFEST" ]; then
    echo "DEVICE_TWIN_V3_ABA=FAIL_INPUT_MISSING"
    exit 64
fi
if [ "$CONTEXT" != "NONE" ] && [ ! -f "$CONTEXT" ]; then
    echo "DEVICE_TWIN_V3_ABA=FAIL_CONTEXT_MISSING"
    exit 65
fi

available_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
if [ -z "$available_kb" ] || [ "$available_kb" -lt 1048576 ]; then
    echo "DEVICE_TWIN_V3_ABA=FAIL_STORAGE_BELOW_1_GIB"
    exit 66
fi

mkdir -p "$OUTPUT/P0_SOURCE_PRIMER" "$OUTPUT/A0_SOURCE" \
    "$OUTPUT/B_CANDIDATE" "$OUTPUT/A1_SOURCE"

if rg -q 'AUTO_BIND_CANONICAL_(APK_SHA256|BUILD_ID)' "$MANIFEST"; then
    bound_manifest="$OUTPUT/bound_noop_manifest.json"
    python3 "$ROOT/tools/device_reality_lab/bind_device_twin_v3_manifest.py" \
        --apk "$APK" --template "$MANIFEST" --output "$bound_manifest"
    MANIFEST="$bound_manifest"
fi

export ANDROID_HOME="$SDK_ROOT"
export ANDROID_SDK_ROOT="$SDK_ROOT"

if [ "${SOLUM_DEVICE_TWIN_SKIP_JAVA_COMPILE:-0}" != "1" ]; then
    gradle :apps:engine:compileDebugJavaWithJavac \
        --no-daemon --no-build-cache --console=plain
fi

clear_stage_outputs() {
    local stage_dir="$1"
    rm -f -- \
        "$stage_dir/device_twin_termux_full_scene.log" \
        "$stage_dir/device_twin_overlay_receipt.json" \
        "$stage_dir/termux_frame_context_readback.json" \
        "$stage_dir/termux_full_scene_metrics.json" \
        "$stage_dir/termux_full_scene_source.png"
}

run_stage() {
    local stage_kind="$1"
    local stage_id="$2"
    local stage_dir="$3"
    clear_stage_outputs "$stage_dir"
    SOLUM_DEVICE_TWIN_USE_COMPILED_OVERLAY=1 \
        bash "$ROOT/tools/device_reality_lab/run_device_twin_v2_full_scene.sh" \
        "$APK" "$CONTEXT" "$stage_dir" "$MANIFEST" "$stage_kind" "$stage_id"
}

cooldown_between_stages() {
    local remaining="$COOLDOWN_SECONDS"
    if ! [[ "$remaining" =~ ^[0-9]+$ ]]; then
        echo "DEVICE_TWIN_V3_ABA=FAIL_COOLDOWN_INVALID_$remaining"
        exit 67
    fi
    while [ "$remaining" -gt 0 ]; do
        local slice=30
        if [ "$remaining" -lt "$slice" ]; then slice="$remaining"; fi
        echo "DEVICE_TWIN_V3_COOLDOWN_REMAINING_SECONDS=$remaining"
        sleep "$slice"
        remaining=$((remaining - slice))
    done
}

echo "DEVICE_TWIN_V3_ABA_STAGE=P0_SOURCE_PRIMER_NOT_USED_IN_DELTA"
run_stage SOURCE P0_SOURCE_PRIMER "$OUTPUT/P0_SOURCE_PRIMER"
cooldown_between_stages

echo "DEVICE_TWIN_V3_ABA_STAGE=A0_SOURCE"
run_stage SOURCE A0_SOURCE "$OUTPUT/A0_SOURCE"
cooldown_between_stages

echo "DEVICE_TWIN_V3_ABA_STAGE=B_CANDIDATE"
set +e
run_stage CANDIDATE B_CANDIDATE "$OUTPUT/B_CANDIDATE"
b_status=$?
set -e
cooldown_between_stages

echo "DEVICE_TWIN_V3_ABA_STAGE=A1_SOURCE"
run_stage SOURCE A1_SOURCE "$OUTPUT/A1_SOURCE"

if [ "$b_status" -ne 0 ]; then
    echo "DEVICE_TWIN_V3_ABA=FAIL_CANDIDATE_STAGE_EXIT_$b_status"
    echo "SOURCE_RESTORED_BY_FRESH_A1_PROCESS=YES"
    exit "$b_status"
fi

python3 "$ROOT/tools/device_reality_lab/analyze_device_twin_v3_aba.py" \
    --a0 "$OUTPUT/A0_SOURCE" \
    --b "$OUTPUT/B_CANDIDATE" \
    --a1 "$OUTPUT/A1_SOURCE" \
    --manifest "$MANIFEST" \
    --output-json "$OUTPUT/device_twin_v3_aba_result.json" \
    --output-txt "$OUTPUT/device_twin_v3_aba_result.txt"

echo "DEVICE_TWIN_V3_ABA=COMPLETE"
echo "DEVICE_TWIN_V3_RESULT=$OUTPUT/device_twin_v3_aba_result.json"
