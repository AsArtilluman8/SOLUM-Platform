#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PROBE_DIR="$ROOT/tools/device_reality_lab/vulkan_mali_probe"
SDK_ROOT="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/data/data/com.termux/files/home/android-sdk}}"
NDK_ROOT="$SDK_ROOT/ndk/25.1.8937393"
CLANG="${CXX:-/data/data/com.termux/files/usr/bin/clang++}"
ANDROID_JAR="$SDK_ROOT/platforms/android-34/android.jar"
D8="$SDK_ROOT/build-tools/35.0.0/d8"
OUTPUT="${1:-$ROOT/_work/research_cache/autonomous_breakthrough_v1/vulkan_mali_probe.json}"

for required in "$CLANG" "$ANDROID_JAR" "$D8"; do
    test -e "$required" || { echo "SOLUM_VULKAN_MALI_PROBE=FAIL_MISSING_$required"; exit 64; }
done

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/data/data/com.termux/files/usr/tmp}/solum-vk-probe.XXXXXX")"
cleanup() {
    case "$TEMP_ROOT" in
        "${TMPDIR:-/data/data/com.termux/files/usr/tmp}"/solum-vk-probe.*) rm -r -- "$TEMP_ROOT" ;;
    esac
}
trap cleanup EXIT INT TERM

mkdir -p "$TEMP_ROOT/classes" "$TEMP_ROOT/dex" "$(dirname "$OUTPUT")"
"$CLANG" -std=c++17 -shared -fPIC -O2 \
    "$PROBE_DIR/solum_vulkan_mali_probe.cpp" /system/lib64/libvulkan.so \
    -o "$TEMP_ROOT/libsolum_vulkan_mali_probe.so"
javac -source 8 -target 8 -bootclasspath "$ANDROID_JAR" \
    -d "$TEMP_ROOT/classes" "$PROBE_DIR/SolumVulkanMaliProbe.java"
"$D8" --release --min-api 26 --lib "$ANDROID_JAR" \
    --output "$TEMP_ROOT/dex" "$TEMP_ROOT/classes/com/solum/probe/SolumVulkanMaliProbe.class"

export CLASSPATH="$TEMP_ROOT/dex/classes.dex"
export LD_LIBRARY_PATH="$TEMP_ROOT:/system/lib64:/vendor/lib64"
app_process /system/bin com.solum.probe.SolumVulkanMaliProbe \
    "$TEMP_ROOT/libsolum_vulkan_mali_probe.so" "$OUTPUT"
jq -e '.status == "PASS" and (.deviceName | ascii_downcase | contains("mali"))' "$OUTPUT" >/dev/null
echo "SOLUM_VULKAN_MALI_PROBE=PASS_REAL_MALI"
jq '{deviceName,deviceType,apiVersion,lazyMemoryType,relevantExtensions,performanceCounterCount:(.performanceCounters|length)}' "$OUTPUT"
