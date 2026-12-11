#!/usr/bin/env bash
# Runs the bounded JNI/Jolt P2 fixture on this Android/Termux device. No APK or scene mutation.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LIB="$ROOT/_work/jolt_p2_artifacts/libsolum_jolt_physics.so"
OUT="${1:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/terra_jolt_p2}"
CLASSES="$ROOT/_work/jolt_p2_java_classes"
LIBCXX="$ROOT/apps/engine/src/main/jniLibs/arm64-v8a/libc++_shared.so"
test -f "$LIB"
test -f "$LIBCXX"
mkdir -p "$OUT" "$CLASSES"
javac -d "$CLASSES" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/matter/SolumMatterProfile.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/matter/SolumBodyMatterBinding.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/matter/SolumMatterNative.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumPhysicsSceneBridge.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumJoltPhysicsBackend.java" \
  "$ROOT/tools/physics_p2/SolumJoltP2LiveFixture.java"
LD_LIBRARY_PATH="$(dirname "$LIBCXX"):$ROOT/_work/jolt_p2_artifacts${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  java -Djava.library.path="$ROOT/_work/jolt_p2_artifacts:$(dirname "$LIBCXX")" \
  -cp "$CLASSES" com.solum.engine.physics.SolumJoltP2LiveFixture \
  | tee "$OUT/device.txt"
sha256sum "$LIB" "$ROOT/tools/physics_p2/solum_jolt_physics_jni.cpp" \
  "$ROOT/tools/physics_p2/SolumJoltP2LiveFixture.java" > "$OUT/provenance.sha256"
