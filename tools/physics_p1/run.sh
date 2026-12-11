#!/usr/bin/env bash
# Pinned, isolated Jolt feasibility. No Filament, APK, scene mutation or package install.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="$ROOT/_work/jolt_p1_source"
BUILD="$ROOT/_work/jolt_p1_build"
OUT="${1:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/terra_jolt_p1}"
PIN=0373ec0dd762e4bc2f6acdb08371ee84fa23c6db
test "$(git -C "$SRC" rev-parse HEAD)" = "$PIN"
test -z "$(git -C "$SRC" status --porcelain)"
mkdir -p "$OUT"
python3 "$ROOT/tools/test_solum_matter_p0.py" | tee "$OUT/matter_p0.txt"
cmake -S "$ROOT/tools/physics_p1" -B "$BUILD" -DJOLT_SOURCE="$SRC" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_COMPILER=/data/data/com.termux/files/usr/bin/clang++ \
  2>&1 | tee "$OUT/configure.log"
cmake --build "$BUILD" --target solum_jolt_p1 -j2 2>&1 | tee "$OUT/build.log"
sha256sum "$BUILD/solum_jolt_p1" "$ROOT/tools/physics_p1/fixture.cpp" \
  "$SRC/LICENSE" > "$OUT/provenance.sha256"
printf 'JOLT_PIN=%s\nUPSTREAM=https://github.com/jrouwe/JoltPhysics\nLICENSE=MIT\n' "$PIN" > "$OUT/provenance.txt"
file "$BUILD/solum_jolt_p1" >> "$OUT/provenance.txt"
timeout 45 "$BUILD/solum_jolt_p1" 2>&1 | tee "$OUT/device.txt"
