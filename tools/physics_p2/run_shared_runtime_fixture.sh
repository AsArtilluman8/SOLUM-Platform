#!/data/data/com.termux/files/usr/bin/bash
# One physical Device Twin P2 proof. It requires an APK built with SOLUM_P2_JOLT_FIXTURE_NATIVE=true.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
CONTEXT="${2:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/device_twin_frame_context.json}"
OUT="${3:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/terra_jolt_p2_shared_runtime}"
CONFIG="$ROOT/tools/physics_p2/device_twin_p2_fixture_runtime_config.json"
test -s "$APK"; test -s "$CONFIG"
if test "$CONTEXT" != "NONE"; then test -s "$CONTEXT"; fi
mkdir -p "$OUT"
TEMP="$(mktemp -d "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/solum-p2-runtime.XXXXXX")"
cleanup() { case "$TEMP" in "${TMPDIR:-/data/data/com.termux/files/usr/tmp}"/solum-p2-runtime.*) rm -r -- "$TEMP";; esac; }
trap cleanup EXIT INT TERM
mkdir -p "$TEMP/lib"
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP/lib"
test -s "$TEMP/lib/libsolum_jolt_physics.so"
export CLASSPATH="$APK"
export LD_LIBRARY_PATH="$TEMP/lib:/system/lib64:/vendor/lib64"
SOLUM_DEVICE_TWIN_WARMUP_FRAMES=80 SOLUM_DEVICE_TWIN_MEASURED_FRAMES=60 \
  app_process /system/bin com.solum.engine.runtime.SolumDeviceTwinHeadlessRunner \
  "$APK" "$CONTEXT" "$OUT" "$CONFIG" 2>&1 | tee "$OUT/device_twin_termux_full_scene.log"
test -s "$OUT/termux_full_scene_metrics.json"
echo "P2_SHARED_RUNTIME_DEVICE_TWIN=COMPLETE OUT=$OUT"
