#!/usr/bin/env bash
# Bounded P2 native build: Android arm64 Jolt bridge only. No Filament target and no APK build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
NDK="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
CMAKE="${SOLUM_CMAKE:-}"
OUT="${SOLUM_JOLT_P2_OUT:-$ROOT/_work/jolt_p2_artifacts}"

if [[ -z "$SDK" && -f "$ROOT/local.properties" ]]; then
  SDK="$(sed -n 's/^sdk\.dir=//p' "$ROOT/local.properties" | tail -n 1)"
fi
NINJA=""

newest_sdk_package() {
  local package
  for package in "$SDK/$1"/*; do
    if [[ -f "$package/$2" ]]; then printf '%s\n' "$package"; fi
  done | sort -V | tail -n 1
}
if [[ -n "$SDK" ]]; then
  NDK="${NDK:-$(newest_sdk_package ndk build/cmake/android.toolchain.cmake)}"
  if [[ -z "$CMAKE" ]]; then
    cmake_package="$(newest_sdk_package cmake bin/cmake)"
    if [[ -n "$cmake_package" ]]; then CMAKE="$cmake_package/bin/cmake"; fi
  fi
fi
CMAKE="${CMAKE:-cmake}"
if [[ "$CMAKE" == */* && -x "$(dirname "$CMAKE")/ninja" ]]; then NINJA="$(dirname "$CMAKE")/ninja"; fi
JOBS="${SOLUM_JOLT_JOBS:-$(nproc 2>/dev/null || echo 4)}"

if [[ -n "$NDK" ]] && "$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang++" --version >/dev/null 2>&1; then
  NDK="$(cd "$NDK" && pwd -P)"
  CMAKE_ARGS=(
    -G Ninja
    -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake"
    -DANDROID_ABI=arm64-v8a
    -DANDROID_PLATFORM=android-26
    -DANDROID_STL=c++_static
  )
  if [[ -n "$NINJA" ]]; then CMAKE_ARGS+=(-DCMAKE_MAKE_PROGRAM="$NINJA"); fi
  # A CMake cache cannot change toolchains in place.
  toolchain_key="$(printf '%s\n' "$NDK" | sha256sum | cut -c1-16)"
  BUILD_HOST=NDK_LINUX_X86_64
  DEFAULT_BUILD="$ROOT/_work/jolt_p2_ndk_$toolchain_key"
elif command -v clang++ >/dev/null 2>&1 \
  && [[ "$(clang++ -print-target-triple)" == aarch64-*-linux-android* ]]; then
  CMAKE_ARGS=(-DCMAKE_CXX_COMPILER="$(command -v clang++)" -DSOLUM_TERMUX_ANDROID_NATIVE=ON)
  BUILD_HOST=TERMUX_ANDROID_ARM64
  DEFAULT_BUILD="$ROOT/_work/jolt_p2_android_arm64_termux"
else
  echo 'P2_ANDROID_JOLT_ADAPTER=FAIL: set ANDROID_HOME or ANDROID_NDK_HOME to an installed Android SDK/NDK' >&2
  exit 2
fi
BUILD="${SOLUM_JOLT_P2_BUILD:-$DEFAULT_BUILD}"

"$CMAKE" -S "$ROOT/tools/physics_p2" -B "$BUILD" \
  -DCMAKE_BUILD_TYPE=Release "${CMAKE_ARGS[@]}"
"$CMAKE" --build "$BUILD" --target solum_jolt_physics --parallel "$JOBS"

LIB="$BUILD/libsolum_jolt_physics.so"
test -s "$LIB"
mkdir -p "$OUT/packaging/arm64-v8a"
OUT="$(cd "$OUT" && pwd -P)"
cp -f "$LIB" "$OUT/libsolum_jolt_physics.so"
cp -f "$LIB" "$OUT/packaging/arm64-v8a/libsolum_jolt_physics.so"
{
  sha256sum "$OUT/libsolum_jolt_physics.so" \
    "$ROOT/tools/physics_p2/solum_jolt_physics_jni.cpp" \
    "$ROOT/tools/physics_p2/build_android_jolt_adapter.sh" \
    "$ROOT/tools/physics_p2/CMakeLists.txt" "$ROOT/third_party/notices/jolt_MIT.txt"
  find "$ROOT/apps/engine/src/main/cpp/physics" "$ROOT/apps/engine/src/main/cpp/matter" \
    -type f \( -name '*.h' -o -name '*.inc' \) -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
} > "$OUT/provenance.sha256"
{
  printf 'BACKEND=SOLUM_JOLT_PHYSICS_P2_V1\n'
  sed -n 's/^set(SOLUM_JOLT_PIN \([a-f0-9]*\))$/JOLT_PIN=\1/p' "$ROOT/tools/physics_p2/CMakeLists.txt"
  printf 'ABI=arm64-v8a\nMIN_SDK=26\nBUILD_HOST=%s\n' "$BUILD_HOST"
  printf 'FILAMENT_BUILD=NO\nAPK_BUILD=NO\n'
} > "$OUT/provenance.txt"
echo "P2_ANDROID_JOLT_ADAPTER=PASS OUT=$OUT/libsolum_jolt_physics.so"
