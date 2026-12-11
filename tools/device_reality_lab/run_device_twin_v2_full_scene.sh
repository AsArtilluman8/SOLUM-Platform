#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
CONTEXT="${2:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_twin_frame_context.json}"
OUTPUT="${3:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest}"
MANIFEST="${4:-NONE}"
STAGE_KIND="${5:-SOURCE}"
STAGE_ID="${6:-SOURCE}"

if [ ! -f "$APK" ]; then
    echo "DEVICE_TWIN_STATUS=FAIL_APK_MISSING"
    exit 64
fi
if [ "$CONTEXT" != "NONE" ] && [ ! -f "$CONTEXT" ]; then
    echo "DEVICE_TWIN_STATUS=FAIL_APK_FRAME_CONTEXT_MISSING"
    exit 65
fi
if [ "$MANIFEST" != "NONE" ] && [ ! -f "$MANIFEST" ]; then
    echo "DEVICE_TWIN_STATUS=FAIL_OVERLAY_MANIFEST_MISSING"
    exit 69
fi
if [ "$STAGE_KIND" != "SOURCE" ] && [ "$STAGE_KIND" != "CANDIDATE" ]; then
    echo "DEVICE_TWIN_STATUS=FAIL_STAGE_KIND_INVALID"
    exit 70
fi
mkdir -p "$OUTPUT"

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/solum-device-twin-v2.XXXXXX")"
cleanup() {
    case "$TEMP_ROOT" in
        "${TMPDIR:-/data/data/com.termux/files/usr/tmp}"/solum-device-twin-v2.*)
            rm -r -- "$TEMP_ROOT"
            ;;
    esac
}
trap cleanup EXIT INT TERM

mkdir -p "$TEMP_ROOT/lib"
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP_ROOT/lib"

RUNTIME_CLASSPATH="$APK"
RUNTIME_CONFIG="NONE"
if [ "${SOLUM_DEVICE_TWIN_USE_COMPILED_OVERLAY:-0}" = "1" ]; then
    RUNTIME_CONFIG="$TEMP_ROOT/device_twin_runtime_config.json"
    OVERLAY_RECEIPT="$TEMP_ROOT/device_twin_overlay_receipt.json"
    python3 "$ROOT/tools/device_reality_lab/prepare_device_twin_v3_overlay.py" \
        --root "$ROOT" \
        --apk "$APK" \
        --manifest "$MANIFEST" \
        --stage "$STAGE_KIND" \
        --stage-id "$STAGE_ID" \
        --temp-root "$TEMP_ROOT" \
        --lib-dir "$TEMP_ROOT/lib" \
        --runtime-config "$RUNTIME_CONFIG" \
        --receipt "$OVERLAY_RECEIPT"
    OVERLAY="$TEMP_ROOT/device_twin_runtime_overlay.zip"
    if [ ! -s "$OVERLAY" ] || [ ! -s "$RUNTIME_CONFIG" ] \
            || [ ! -s "$OVERLAY_RECEIPT" ]; then
        echo "DEVICE_TWIN_STATUS=FAIL_COMPILED_OVERLAY_DEX_MISSING"
        exit 68
    fi
    RUNTIME_CLASSPATH="$OVERLAY:$APK"
    cp "$OVERLAY_RECEIPT" "$OUTPUT/device_twin_overlay_receipt.json"
    echo "DEVICE_TWIN_COMPILED_OVERLAY=ACTIVE"
    echo "DEVICE_TWIN_COMPILED_OVERLAY_SHA256=$(sha256sum "$OVERLAY" | awk '{print $1}')"
elif [ "$MANIFEST" != "NONE" ] || [ "$STAGE_KIND" = "CANDIDATE" ]; then
    echo "DEVICE_TWIN_STATUS=FAIL_CANDIDATE_REQUIRES_COMPILED_OVERLAY"
    exit 71
fi

export CLASSPATH="$RUNTIME_CLASSPATH"
export LD_LIBRARY_PATH="$TEMP_ROOT/lib:/system/lib64:/vendor/lib64"

echo "DEVICE_TWIN_RUNNER=SolumDeviceTwinHeadlessRunner"
echo "CANONICAL_APK=$APK"
echo "APK_FRAME_CONTEXT=$CONTEXT"
echo "OUTPUT=$OUTPUT"
echo "OVERLAY_MANIFEST=$MANIFEST"
echo "STAGE_KIND=$STAGE_KIND"
echo "STAGE_ID=$STAGE_ID"

app_process /system/bin \
    com.solum.engine.runtime.SolumDeviceTwinHeadlessRunner \
    "$APK" "$CONTEXT" "$OUTPUT" "$RUNTIME_CONFIG" \
    2>&1 | tee "$OUTPUT/device_twin_termux_full_scene.log"

test -s "$OUTPUT/termux_full_scene_source.png"
test -s "$OUTPUT/termux_full_scene_metrics.json"
echo "DEVICE_TWIN_STATUS=TERMUX_FULL_SCENE_COMPLETE"
