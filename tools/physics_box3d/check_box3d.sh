#!/usr/bin/env bash
# Fetch (pinned) + build Box3D, the SOLUM Box3D world and its host test (host) or JNI .so (android).
# Usage: check_box3d.sh {host|android}. Works without .git (director's copy).
set -euo pipefail
cd "$(dirname "$0")/../.."
mode="${1:-}"
case "$mode" in host|android) ;; *) echo "Usage: $0 {host|android}" >&2; exit 2 ;; esac
work="$PWD/_work/box3d"
build="$work/build-$mode"
log="$work/build-$mode.log"
mkdir -p "$work"

report() {
    local code=$?
    if [[ $code -ne 0 ]]; then
        echo "==== FAILED (exit $code), mode=$mode; first compiler errors:"
        grep -E 'error' "$log" 2>/dev/null | grep -v 'error-ctx' | head -n 8 || true
        tail -n 8 "$log" || true
    fi
    [[ -f "$work/provenance.txt" ]] && sed -n 's/^REVISION=/PIN REVISION=/p' "$work/provenance.txt"
    exit "$code"
}
trap report EXIT

bash tools/physics_box3d/fetch_box3d.sh
rm -rf "$build"
mkdir -p "$build"
: > "$log"

args=(-DBOX3D_SOURCE="$work/src" -DCMAKE_BUILD_TYPE=Release)
if [[ "$mode" == host ]]; then
    # The checks host's default `cc` fails CMake's compiler probe; other host checks use clang.
    command -v clang >/dev/null && command -v clang++ >/dev/null \
        || { echo "clang/clang++ not found in PATH (apt: clang)" >&2; exit 1; }
    args+=(-DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++)
else
    # Force-include javac declarations so C++ rejects any mismatched JNI signature.
    java=apps/engine/src/main/java
    javac -sourcepath "$java" -h "$build" -d "$build/classes" \
        "$java/com/solum/engine/physics/SolumBox3DPhysicsBackend.java"
    ndk="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
    if [[ -z "$ndk" ]]; then
        sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/srv/solum/toolchains/android-sdk}}"
        ndk=$(ls -d "$sdk"/ndk/29* 2>/dev/null | sort -V | tail -n1 || true)
    fi
    toolchain="$ndk/build/cmake/android.toolchain.cmake"
    [[ -f "$toolchain" ]] || { echo "No NDK 29 toolchain (ANDROID_NDK_HOME/ANDROID_HOME): '$toolchain'" >&2; exit 1; }
    args+=(-DCMAKE_TOOLCHAIN_FILE="$toolchain" -DANDROID_ABI=arm64-v8a
        -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static)
fi
if ! cmake -S tools/physics_box3d -B "$build" "${args[@]}" >> "$log" 2>&1; then
    grep -E 'CMake Error|error' "$log" | head -n 10 >&2 || true
    tail -n 5 "$log" >&2
    exit 1
fi


# 1. Upstream Box3D alone (proves the pinned sources compile and link with --no-undefined).
cmake --build "$build" --target solum_box3d --parallel 3 >> "$log" 2>&1
lib="$build/libsolum_box3d.so"
count=$(LC_ALL=C readelf --dyn-syms --wide "$lib" \
    | awk '$4=="FUNC" && $5=="GLOBAL" && $7!="UND" && $8 ~ /^b3/' | wc -l)
[[ "$count" -gt 0 ]] || { echo "No exported b3* functions in $lib" >&2; exit 1; }
echo "BOX3D_LIB_OK mode=$mode exported_b3_functions=$count so_bytes=$(stat -c %s "$lib")"

# 2. SOLUM adapter on Box3D.
if [[ "$mode" == host ]]; then
    cmake --build "$build" --target solum_box3d_host_test --parallel 3 >> "$log" 2>&1
    timeout 120 "$build/solum_box3d_host_test" > "$work/host-test.txt" 2>&1 || {
        code=$?; { grep -E '^(FAIL|props|fall|stack|ray|kinematic)' "$work/host-test.txt" || true; } | head -n 10
        tail -n 1 "$work/host-test.txt" || true; exit "$code"; }
    grep -E '^(props|fall|stack|ray|kinematic) ' "$work/host-test.txt"
    tail -n 1 "$work/host-test.txt"
else
    cmake --build "$build" --target solum_box3d_physics --parallel 3 >> "$log" 2>&1
    jni="$build/libsolum_box3d_physics.so"
    header=$(LC_ALL=C readelf -h "$jni")
    grep -Eq 'Machine:[[:space:]]+AArch64' <<< "$header" || { echo "JNI .so is not AArch64" >&2; exit 1; }
    jni_count=$(LC_ALL=C readelf --dyn-syms --wide "$jni" \
        | awk '$4=="FUNC" && $7!="UND" && $8 ~ /^Java_com_solum_engine_physics_SolumBox3DPhysicsBackend_/' | wc -l)
    [[ "$jni_count" -eq 13 ]] || { echo "Expected 13 JNI exports, got $jni_count" >&2; exit 1; }
    prefix=Java_com_solum_engine_physics_SolumBox3DPhysicsBackend_
    diff -u <(grep -o "${prefix}[a-zA-Z0-9_]*" "$build/com_solum_engine_physics_SolumBox3DPhysicsBackend.h" | sort) \
        <(readelf --dyn-syms --wide "$jni" | awk -v p="$prefix" 'index($8,p)==1 && $7!="UND" {print $8}' | sort)
    echo "BOX3D_JNI_OK machine=AArch64 jni_exports=$jni_count so_bytes=$(stat -c %s "$jni")"
fi
