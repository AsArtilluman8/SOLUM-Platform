#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PROBE_DIR="$ROOT/tools/device_reality_lab/arm_asr_probe"
ASR_ROOT="${SOLUM_ARM_ASR_ROOT:-$ROOT/_work/external_technology_probe/arm-asr-generic}"
SDK_ROOT="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/data/data/com.termux/files/home/android-sdk}}"
ANDROID_JAR="$SDK_ROOT/platforms/android-34/android.jar"
D8="$SDK_ROOT/build-tools/35.0.0/d8"
CLANG="${CXX:-/data/data/com.termux/files/usr/bin/clang++}"
OUTPUT="${1:-$ROOT/_work/research_cache/arm_asr_mali_g57/asr_probe_v1.json}"

for required in "$CLANG" "$ANDROID_JAR" "$D8" \
        "$ASR_ROOT/LICENSES/MIT.txt" "$PROBE_DIR/solum_arm_asr_probe.cpp"; do
    test -e "$required" || {
        echo "SOLUM_ARM_ASR_PROBE=FAIL_MISSING_$required"
        exit 64
    }
done

available_kb="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
if [ -z "$available_kb" ] || [ "$available_kb" -lt 524288 ]; then
    echo "SOLUM_ARM_ASR_PROBE=FAIL_STORAGE_BELOW_512_MIB"
    exit 65
fi

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/solum-arm-asr.XXXXXX")"
dir_is_safe() {
    case "$TEMP_ROOT" in
        "${TMPDIR:-/data/data/com.termux/files/usr/tmp}"/solum-arm-asr.*) return 0 ;;
        *) return 1 ;;
    esac
}
cleanup() {
    if dir_is_safe; then rm -r -- "$TEMP_ROOT"; fi
}
trap cleanup EXIT INT TERM

mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/dex" "$(dirname "$OUTPUT")"

INCLUDES=(
    -I"$ASR_ROOT"
    -I"$ASR_ROOT/include"
    -I"$ASR_ROOT/include/host"
    -I"$ASR_ROOT/include/host/backends/vk"
    -I"$ASR_ROOT/include/gpu"
    -I"$ASR_ROOT/src/shared"
    -I"$ASR_ROOT/src/components"
    -I"$ASR_ROOT/src/components/fsr2"
    -I"$ASR_ROOT/src/backends/shared"
    -I"$ASR_ROOT/src/backends/shared/blob_accessors"
    -I"$ASR_ROOT/src/backends/shared/blob_accessors/prebuilt_shaders"
    -I"$ASR_ROOT/src/backends/vk"
)

SOURCES=(
    "$PROBE_DIR/solum_arm_asr_probe.cpp"
    "$ASR_ROOT/src/shared/ffxm_assert.cpp"
    "$ASR_ROOT/src/shared/ffxm_object_management.cpp"
    "$ASR_ROOT/src/components/fsr2/ffxm_fsr2.cpp"
    "$ASR_ROOT/src/backends/shared/ffxm_shader_blobs.cpp"
    "$ASR_ROOT/src/backends/shared/blob_accessors/ffxm_fsr2_shaderblobs.cpp"
    "$ASR_ROOT/src/backends/vk/ffxm_hash.cpp"
    "$ASR_ROOT/src/backends/vk/ffxm_vk.cpp"
)

"$CLANG" -std=c++20 -shared -fPIC -O2 -DFFXM_FSR \
    "${INCLUDES[@]}" "${SOURCES[@]}" /system/lib64/libvulkan.so \
    -o "$TEMP_ROOT/libsolum_arm_asr_probe.so"

javac -source 8 -target 8 -bootclasspath "$ANDROID_JAR" \
    -d "$TEMP_ROOT/classes" "$PROBE_DIR/SolumArmAsrProbe.java"
"$D8" --release --min-api 26 --lib "$ANDROID_JAR" \
    --output "$TEMP_ROOT/dex" \
    "$TEMP_ROOT/classes/com/solum/asrprobe/SolumArmAsrProbe.class"

export CLASSPATH="$TEMP_ROOT/dex/classes.dex"
export LD_LIBRARY_PATH="$TEMP_ROOT:/system/lib64:/vendor/lib64"
app_process /system/bin com.solum.asrprobe.SolumArmAsrProbe \
    "$TEMP_ROOT/libsolum_arm_asr_probe.so" "$OUTPUT"

jq -e '.schema == "solum.arm_asr_mali_probe/v1" and .status == "PASS"
    and .physicalMali == true and (.cases | length) == 3' "$OUTPUT" >/dev/null
echo "SOLUM_ARM_ASR_PROBE=PASS_REAL_MALI"
jq '{deviceName,display,qualityMode,warmupFrames,measuredFrames,cases,visualQualityProof}' "$OUTPUT"
