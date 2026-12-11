#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APK="${1:-/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk}"
OUT="${2:-/storage/emulated/0/Download/SOLUMCreative/diagnostics/latest/input_physics_fix/p3}"
SDK=/data/data/com.termux/files/home/android-sdk
TEMP_DIR=$(mktemp -d /tmp/solum-p3-regression.XXXXXX)
mkdir -p "$TEMP_DIR/classes" "$TEMP_DIR/lib" "$OUT"
echo "P3_TEMP=$TEMP_DIR"
javac -source 8 -target 8 -cp "$SDK/platforms/android-34/android.jar:$ROOT/_work/device_twin_java_prereq/filament/classes.jar" \
  -d "$TEMP_DIR/classes" "$ROOT"/apps/engine/src/main/java/com/solum/engine/matter/*.java \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumPhysicsSceneBridge.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumJoltPhysicsBackend.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumFilamentPhysicsTransformSink.java" \
  "$ROOT/apps/engine/src/main/java/com/solum/engine/physics/SolumP3PhysicsLabFixtureGroup.java" \
  "$ROOT/tools/physics_p2/SolumP3DeviceRegression.java"
if [ "${SOLUM_P3_APK_CLASSES_ONLY:-0}" = 1 ]; then
  jar cf "$TEMP_DIR/classes.jar" -C "$TEMP_DIR/classes" com/solum/engine/physics/SolumP3DeviceRegression.class
else
  jar cf "$TEMP_DIR/classes.jar" -C "$TEMP_DIR/classes" .
fi
"$SDK/build-tools/35.0.0/d8" --release --min-api 26 --lib "$SDK/platforms/android-34/android.jar" \
  --output "$TEMP_DIR/overlay.zip" "$TEMP_DIR/classes.jar"
unzip -qq -j "$APK" 'lib/arm64-v8a/*.so' -d "$TEMP_DIR/lib"
if [ ! -s "$TEMP_DIR/lib/libsolum_jolt_physics.so" ]; then
  # Zero-APK pre-release proof: exercise the exact locally packaged candidate before the
  # production APK is rebuilt with SOLUM_P2_JOLT_FIXTURE_NATIVE=true.
  cp "$ROOT/_work/jolt_p2_artifacts/packaging/arm64-v8a/libsolum_jolt_physics.so" \
    "$TEMP_DIR/lib/libsolum_jolt_physics.so"
  printf '%s\n' "NATIVE_SOURCE=LOCAL_PACKAGING_CANDIDATE_APK_NOT_YET_REBUILT" \
    > "$OUT/native_source.txt"
else
  printf '%s\n' "NATIVE_SOURCE=APK" > "$OUT/native_source.txt"
fi
sha256sum "$APK" "$TEMP_DIR/overlay.zip" "$TEMP_DIR/lib/libsolum_jolt_physics.so" > "$OUT/identity.sha256"
CLASSPATH="$TEMP_DIR/overlay.zip:$APK" LD_LIBRARY_PATH="$TEMP_DIR/lib:/system/lib64:/vendor/lib64" \
  /system/bin/app_process /system/bin com.solum.engine.physics.SolumP3DeviceRegression "$APK" \
  2>&1 | tee "$OUT/device.log"
