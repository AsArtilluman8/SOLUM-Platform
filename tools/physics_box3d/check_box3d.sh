#!/usr/bin/env bash
# Fetch (pinned) + build Box3D, the SOLUM Box3D world and its host test (host) or JNI .so (android).
# Usage: check_box3d.sh {host|android}. Works without .git (director's copy).
# The director returns ~15 tail lines plus lines containing "error", so on failure the script ends
# with: compiler errors, probe results and short "error-ctx" lines with the real Box3D declarations.
set -euo pipefail
cd "$(dirname "$0")/../.."
mode="${1:-}"
case "$mode" in host|android) ;; *) echo "Usage: $0 {host|android}" >&2; exit 2 ;; esac
work="$PWD/_work/box3d"
build="$work/build-$mode"
log="$work/build-$mode.log"
mkdir -p "$work"

api_context() {
    local inc="$work/src/include"
    [[ -d "$inc" ]] || return 0
    # Real declarations of the calls whose spelling the CMake probes choose between.
    grep -rhE '\bb3(MakeBox|MakeBoxHull|MakeCube|CreateHullShape|CreateBoxShape|Body_GetRotation|Body_GetTransform|Body_SetTransform|World_CastRayClosest|DefaultQueryFilter)[[:space:]]*\(' "$inc" 2>/dev/null \
        | sed -E 's/[[:space:]]+/ /g; s/^ //' | sort -u | head -n 8 | sed 's/^/error-ctx: /' || true
    # Field layout of the structs the adapter touches, one line each.
    local t files
    for t in b3Quat b3RayResult b3BodyDef b3ShapeDef; do
        files=$(grep -rlE "\b$t\b" "$inc" 2>/dev/null || true)
        [[ -n "$files" ]] || { echo "error-ctx: $t not found in public headers"; continue; }
        awk -v n="$t" '
            /^typedef (struct|union)/ { buf=""; inside=1 }
            inside { line=$0; sub(/\/\/.*/, "", line); buf=buf " " line
                     if ($0 ~ /^}/) { if ($0 ~ ("^} *" n " *;")) print buf; inside=0 } }
        ' $files < /dev/null 2>/dev/null \
            | sed -E 's/[[:space:]]+/ /g' | cut -c1-400 | head -n1 | sed "s/^/error-ctx: $t =/" || true
    done
    # Every public name with Hull/Box in it (shape construction candidates), one line.
    echo "error-ctx: hull/box names: $(grep -rhoE '\bb3[A-Za-z_]*(Hull|Box)[A-Za-z_]*[[:space:]]*\(' "$inc" 2>/dev/null \
        | tr -d ' (' | sort -u | head -n 20 | tr '\n' ' ' || true)"
}

report() {
    local code=$?
    if [[ $code -ne 0 ]]; then
        echo "==== FAILED (exit $code), mode=$mode; first compiler errors:"
        grep -E 'error' "$log" 2>/dev/null | grep -v 'error-ctx' | head -n 8 || true
        [[ -s "$build/b3_probes.txt" ]] && cat "$build/b3_probes.txt"
        api_context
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
cat "$build/b3_probes.txt"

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
    [[ "$jni_count" -eq 12 ]] || { echo "Expected 12 JNI exports, got $jni_count" >&2; exit 1; }
    echo "BOX3D_JNI_OK machine=AArch64 jni_exports=$jni_count so_bytes=$(stat -c %s "$jni")"
fi
