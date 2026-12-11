#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
LATEST="${2:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest}"
CONTEXT="$LATEST/device_twin_frame_context.json"
APK_METRICS="$LATEST/device_twin_apk_metrics.json"
APK_PNG="$LATEST/apk_source_frame.png"
OUTPUT="$LATEST/device_twin_v3"
TEMPLATE="$ROOT/tools/device_reality_lab/device_twin_v3_noop_manifest.json"
BOUND_MANIFEST="$OUTPUT/calibration_noop_manifest.json"

for required in "$APK" "$CONTEXT" "$APK_METRICS" "$APK_PNG" "$TEMPLATE"; do
    if [ ! -f "$required" ]; then
        echo "DEVICE_TWIN_V3_CALIBRATION=FAIL_MISSING_$required"
        exit 64
    fi
done

mkdir -p "$OUTPUT"
python3 "$ROOT/tools/device_reality_lab/bind_device_twin_v3_manifest.py" \
    --apk "$APK" --template "$TEMPLATE" --output "$BOUND_MANIFEST"

bash "$ROOT/tools/device_reality_lab/run_device_twin_v3_aba.sh" \
    "$APK" "$CONTEXT" "$BOUND_MANIFEST" "$OUTPUT"

python3 "$ROOT/tools/device_reality_lab/analyze_device_twin_v3_calibration.py" \
    --apk "$APK" \
    --apk-metrics "$APK_METRICS" \
    --apk-context "$CONTEXT" \
    --apk-png "$APK_PNG" \
    --aba-result "$OUTPUT/device_twin_v3_aba_result.json" \
    --output-json "$OUTPUT/device_twin_v3_calibration_result.json" \
    --output-txt "$OUTPUT/device_twin_v3_calibration_result.txt"

echo "DEVICE_TWIN_V3_CALIBRATION=COMPLETE"
echo "RESULT=$OUTPUT/device_twin_v3_calibration_result.json"
