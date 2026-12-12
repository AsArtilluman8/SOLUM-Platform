#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:-host}
out=build/world-fields
mkdir -p "$out"
flags=(-std=c++17 -O3 -DNDEBUG -Wall -Wextra -Werror -Iapps/engine/src/main/cpp/fields tools/world_fields/bench.cpp)
case "$mode" in
  host)
    "${CXX:-c++}" "${flags[@]}" -o "$out/bench"
    "$out/bench" | tee "$out/host.csv"
    ;;
  camon)
    : "${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to the Android NDK}"
    model=$(adb shell getprop ro.product.model | tr -d '\r')
    case "$model" in
      CI8|CI8n|'TECNO CI8'|'TECNO CI8n') ;;
      *) echo "Expected CAMON 19 Pro 4G (CI8/CI8n), found: $model" >&2; exit 1 ;;
    esac
    echo "CAMON gate: $model, Android $(adb shell getprop ro.build.version.release | tr -d '\r')" >&2
    "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android26-clang++" \
      "${flags[@]}" -static-libstdc++ -o "$out/bench-android"
    remote=$(adb shell mktemp /data/local/tmp/solum-fields.XXXXXXXX | tr -d '\r')
    trap 'adb shell rm -f "$remote"' EXIT
    adb push "$out/bench-android" "$remote" >&2
    adb shell chmod 700 "$remote"
    adb shell "$remote" --camon-gate | tee "$out/camon.csv"
    ;;
  *) echo "Usage: $0 [host|camon]" >&2; exit 2 ;;
esac
