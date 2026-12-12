#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:-host}
out=build/world-fields
mkdir -p "$out"
flags=(-std=c++17 -O3 -DNDEBUG -Wall -Wextra -Werror -Iapps/engine/src/main/cpp/fields tools/world_fields/bench.cpp)
host_snapshot() {
  echo "host $1: nproc=$(nproc) steal_ticks=$(awk '$1 == "cpu" {print $9; exit}' /proc/stat)" >&2
  local relative root file
  relative=$(awk -F: '$1 == "0" {print $3; exit}' /proc/self/cgroup)
  root=/sys/fs/cgroup
  if [[ -n "$relative" && -r "$root$relative/cpu.stat" ]]; then root+="$relative"; fi
  for file in cpu.max cpu.stat; do
    if [[ -r "$root/$file" ]]; then
      printf '%s: ' "$file" >&2
      tr '\n' ' ' < "$root/$file" >&2
      printf '\n' >&2
    else
      echo "$file: unavailable" >&2
    fi
  done
}
case "$mode" in
  host)
    "${CXX:-c++}" "${flags[@]}" -o "$out/bench"
    host_snapshot before
    status=0
    "$out/bench" | tee "$out/host.csv" || status=$?
    host_snapshot after
    exit "$status"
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
