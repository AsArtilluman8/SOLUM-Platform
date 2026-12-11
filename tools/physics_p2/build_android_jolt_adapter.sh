#!/usr/bin/env bash
# Bounded P2 native build: Android arm64 Jolt bridge only. No Filament target and no APK build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
JOLT_SOURCE="${SOLUM_JOLT_SOURCE:-$ROOT/_work/jolt_p1_source}"
PIN="0373ec0dd762e4bc2f6acdb08371ee84fa23c6db"
NDK="${ANDROID_NDK_HOME:-/data/data/com.termux/files/home/android-sdk/ndk/25.1.8937393}"
BUILD="${SOLUM_JOLT_P2_BUILD:-$ROOT/_work/jolt_p2_android_arm64}"
OUT="${SOLUM_JOLT_P2_OUT:-$ROOT/_work/jolt_p2_artifacts}"

test "$(git -C "$JOLT_SOURCE" rev-parse HEAD)" = "$PIN"
test -z "$(git -C "$JOLT_SOURCE" status --porcelain)"
mkdir -p "$OUT"

NDK_CLANG="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang++"
if test -x "$NDK_CLANG" && "$NDK_CLANG" --version >/dev/null 2>&1; then
  CMAKE_ARGS=(
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
    -DANDROID_ABI=arm64-v8a
    -DANDROID_PLATFORM=android-26
  )
  BUILD_HOST="NDK_LINUX_X86_64"
elif command -v clang++ >/dev/null 2>&1 \
  && test "$(clang++ --target=aarch64-linux-android26 -print-target-triple)" = "aarch64-unknown-linux-android26"; then
  # This is a native Android arm64 compilation performed directly on the target.
  # It deliberately does not invoke the unusable x86 NDK compiler.
  CMAKE_ARGS=(
    -DCMAKE_CXX_COMPILER="$(command -v clang++)"
    -DSOLUM_TERMUX_ANDROID_NATIVE=ON
  )
  BUILD_HOST="TERMUX_ANDROID_ARM64"
else
  echo "P2_ANDROID_JOLT_ADAPTER=FAIL OWNER=toolchain REASON_CODE=NO_EXECUTABLE_ANDROID_CLANG" >&2
  exit 2
fi

# Keep a failed NDK-toolchain cache isolated. Reusing it would silently retain
# CMAKE_TOOLCHAIN_FILE even after the script correctly selects Termux clang.
if test "$BUILD_HOST" = "TERMUX_ANDROID_ARM64" && test -z "${SOLUM_JOLT_P2_BUILD:-}"; then
  BUILD="$ROOT/_work/jolt_p2_android_arm64_termux"
fi

cmake -S "$ROOT/tools/physics_p2" -B "$BUILD" \
  -DJOLT_SOURCE="$JOLT_SOURCE" \
  -DCMAKE_BUILD_TYPE=Release \
  "${CMAKE_ARGS[@]}"
cmake --build "$BUILD" --target solum_jolt_physics -j2

LIB="$BUILD/libsolum_jolt_physics.so"
test -f "$LIB"
cp -f "$LIB" "$OUT/libsolum_jolt_physics.so"
mkdir -p "$OUT/packaging/arm64-v8a"
cp -f "$LIB" "$OUT/packaging/arm64-v8a/libsolum_jolt_physics.so"
sha256sum "$OUT/libsolum_jolt_physics.so" \
  "$ROOT/tools/physics_p2/solum_jolt_physics_jni.cpp" \
  "$ROOT/apps/engine/src/main/cpp/physics/SolumJoltSpatialQueries.h" \
  "$ROOT/tools/physics_p2/CMakeLists.txt" "$JOLT_SOURCE/LICENSE" > "$OUT/provenance.sha256"
{
  printf 'BACKEND=SOLUM_JOLT_PHYSICS_P2_V1\n'
  printf 'JOLT_PIN=%s\n' "$PIN"
  printf 'ABI=arm64-v8a\nMIN_SDK=26\n'
  printf 'BUILD_HOST=%s\n' "$BUILD_HOST"
  printf 'FILAMENT_BUILD=NO\nAPK_BUILD=NO\n'
  file "$OUT/libsolum_jolt_physics.so"
} > "$OUT/provenance.txt"
echo "P2_ANDROID_JOLT_ADAPTER=PASS OUT=$OUT/libsolum_jolt_physics.so"
