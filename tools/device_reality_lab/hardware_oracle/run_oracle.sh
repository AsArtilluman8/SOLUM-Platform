#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
ORACLE_DIR="$ROOT/tools/device_reality_lab/hardware_oracle"
SDK_ROOT="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/data/data/com.termux/files/home/android-sdk}}"
ANDROID_JAR="$SDK_ROOT/platforms/android-34/android.jar"
D8="$SDK_ROOT/build-tools/35.0.0/d8"
CLANG="${CXX:-/data/data/com.termux/files/usr/bin/clang++}"
GLSLC="${GLSLC:-/data/data/com.termux/files/usr/bin/glslc}"
OUTPUT="${1:-$ROOT/_work/research_cache/termux_oracle_tournament/hardware_oracle_v1.json}"

for required in "$CLANG" "$GLSLC" "$ANDROID_JAR" "$D8"; do
    test -e "$required" || {
        echo "SOLUM_HARDWARE_ORACLE=FAIL_MISSING_$required"
        exit 64
    }
done

available_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
if [ -z "$available_kb" ] || [ "$available_kb" -lt 524288 ]; then
    echo "SOLUM_HARDWARE_ORACLE=FAIL_STORAGE_BELOW_512_MIB"
    exit 65
fi

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/solum-hw-oracle.XXXXXX")"
cleanup() {
    case "$TEMP_ROOT" in
        "${TMPDIR:-/data/data/com.termux/files/usr/tmp}"/solum-hw-oracle.*)
            rm -r -- "$TEMP_ROOT"
            ;;
    esac
}
trap cleanup EXIT INT TERM

mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/dex" "$(dirname "$OUTPUT")"
"$GLSLC" -O "$ORACLE_DIR/oracle_compute.comp" -o "$TEMP_ROOT/oracle_compute.spv"
if [ "${SOLUM_ORACLE_SUITE:-}" = MOTION_AWARE_TESSERA ]; then
    "$GLSLC" -O "$ORACLE_DIR/oracle_tessera.comp" -o "$TEMP_ROOT/oracle_compute.spv"
    spirv-val --target-env vulkan1.0 "$TEMP_ROOT/oracle_compute.spv"
fi
"$GLSLC" -O "$ORACLE_DIR/oracle_raster.vert" -o "$TEMP_ROOT/oracle_raster_vert.spv"
"$GLSLC" -O "$ORACLE_DIR/oracle_raster.frag" -o "$TEMP_ROOT/oracle_raster_frag.spv"
if [ "${SOLUM_ORACLE_SUITE:-}" = FRAGMENT_DENSITY ]; then
    "$GLSLC" -O "$ORACLE_DIR/oracle_fdm.frag" -o "$TEMP_ROOT/oracle_raster_frag.spv"
    "$GLSLC" -O "$ORACLE_DIR/oracle_fdm_composite.frag" \
        -o "$TEMP_ROOT/oracle_raster_frag.spv.composite"
    spirv-val --target-env vulkan1.0 "$TEMP_ROOT/oracle_raster_frag.spv"
    spirv-val --target-env vulkan1.0 "$TEMP_ROOT/oracle_raster_frag.spv.composite"
fi
if [ "${SOLUM_ORACLE_SUITE:-}" = MOTION_AWARE_TESSERA ]; then
    export SOLUM_TESSERA_CAPTURE_DIR="$(dirname "$OUTPUT")/tessera_images"
    mkdir -p "$SOLUM_TESSERA_CAPTURE_DIR"
fi
if [ "${SOLUM_ORACLE_SUITE:-}" = LATE_LIGHTING ]; then
    "$GLSLC" -O "$ORACLE_DIR/oracle_late.vert" -o "$TEMP_ROOT/oracle_raster_vert.spv"
    for mode in 0 1 2 3 4; do
        "$GLSLC" -O -DLATE_MODE="$mode" "$ORACLE_DIR/oracle_late.frag" \
            -o "$TEMP_ROOT/oracle_raster_frag.spv.$mode"
        spirv-val --target-env vulkan1.0 "$TEMP_ROOT/oracle_raster_frag.spv.$mode"
    done
    spirv-val --target-env vulkan1.0 "$TEMP_ROOT/oracle_raster_vert.spv"
fi
"$CLANG" -std=c++17 -shared -fPIC -O2 \
    "$ORACLE_DIR/solum_hardware_oracle.cpp" /system/lib64/libvulkan.so \
    -o "$TEMP_ROOT/libsolum_hardware_oracle.so"
javac -source 8 -target 8 -bootclasspath "$ANDROID_JAR" \
    -d "$TEMP_ROOT/classes" "$ORACLE_DIR/SolumHardwareOracle.java"
"$D8" --release --min-api 26 --lib "$ANDROID_JAR" \
    --output "$TEMP_ROOT/dex" \
    "$TEMP_ROOT/classes/com/solum/oracle/SolumHardwareOracle.class"

export CLASSPATH="$TEMP_ROOT/dex/classes.dex"
export LD_LIBRARY_PATH="$TEMP_ROOT:/system/lib64:/vendor/lib64"
if [ "${SOLUM_ORACLE_SUITE:-}" = FRAGMENT_DENSITY ]; then
    export SOLUM_FDM_CAPTURE_DIR="$(dirname "$OUTPUT")/fdm_images"
    mkdir -p "$SOLUM_FDM_CAPTURE_DIR"
fi
app_process /system/bin com.solum.oracle.SolumHardwareOracle \
    "$TEMP_ROOT/libsolum_hardware_oracle.so" \
    "$TEMP_ROOT/oracle_compute.spv" \
    "$TEMP_ROOT/oracle_raster_vert.spv" \
    "$TEMP_ROOT/oracle_raster_frag.spv" "$OUTPUT"

python3 - "$OUTPUT" "$TEMP_ROOT" "$ORACLE_DIR" <<'PY'
import hashlib, json, pathlib, sys
out, temp, source = map(pathlib.Path, sys.argv[1:])
data = json.loads(out.read_text())
data["artifactProvenance"] = {
    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
    for p in [temp / "libsolum_hardware_oracle.so", source / "solum_hardware_oracle.cpp",
              *sorted(temp.glob("*.spv*")), *sorted(source.glob("oracle_*"))]
    if p.is_file()
}
out.write_text(json.dumps(data, indent=2) + "\n")
PY

jq -e '.schema == "solum.termux_hardware_oracle/v1" and .status == "PASS"
    and .device.physicalMali == true
    and (.surfaceCacheProof == null or .surfaceCacheProof.failedQualityCases == 0)' \
    "$OUTPUT" >/dev/null
echo "SOLUM_HARDWARE_ORACLE=PASS_REAL_MALI"
jq '{device, timestamp, cpuTests, gpuTests, rasterExtent, rasterTests}' "$OUTPUT"
if [ "${SOLUM_ORACLE_SUITE:-}" = CAPABILITIES ]; then
    jq '.capabilities' "$OUTPUT"
fi
if [ "${SOLUM_ORACLE_SUITE:-}" = LATE_LIGHTING ]; then
    jq '.lateLightingProof' "$OUTPUT"
fi
if [ "${SOLUM_ORACLE_SUITE:-}" = FRAGMENT_DENSITY ]; then
    jq -e '.fragmentDensityProof.verdict == "PROVEN"
        or (.fragmentDensityProof.verdict | startswith("REJECTED"))' "$OUTPUT" >/dev/null
    jq '.fragmentDensityProof' "$OUTPUT"
fi
if [ "${SOLUM_ORACLE_SUITE:-}" = MOTION_AWARE_TESSERA ]; then
    jq -e '.motionAwareTesseraProof.verdict == "PROVEN_HARDWARE_PRIMITIVE_ONLY"
        or (.motionAwareTesseraProof.verdict | startswith("REJECTED"))' "$OUTPUT" >/dev/null
    jq '.motionAwareTesseraProof' "$OUTPUT"
fi
