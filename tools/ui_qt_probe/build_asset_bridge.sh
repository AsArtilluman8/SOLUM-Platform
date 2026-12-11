#!/usr/bin/env bash
# Existing engine owners only; small host helper, never APK or production mutation.
set -euo pipefail
bridge_src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
bridge_repo=$(CDPATH= cd -- "$bridge_src/../.." && pwd)
bridge_out="$bridge_repo/_work/ui_qt_probe/asset_bridge"
bridge_jar=/data/data/com.termux/files/home/android-sdk/platforms/android-36/android.jar
test -f "$bridge_jar" || { echo 'OWNER=UI_ASSET_BRIDGE REASON_CODE=EXISTING_ANDROID_JAR_UNAVAILABLE ACTION_TAKEN=STOP_NO_INSTALL'; exit 2; }
mkdir -p "$bridge_out"
javac -source 11 -target 11 -proc:none -cp "$bridge_jar" -d "$bridge_out" \
  "$bridge_repo/apps/engine/src/main/java/com/solum/engine/runtime/assets/SolumAssetRegistryV1.java" \
  "$bridge_repo/apps/engine/src/main/java/com/solum/engine/editor/SolumContentBrowserV1.java" \
  "$bridge_src/HostAssetBridge.java"
sha256sum "$bridge_src/HostAssetBridge.java" \
  "$bridge_repo/apps/engine/src/main/java/com/solum/engine/runtime/assets/SolumAssetRegistryV1.java" \
  "$bridge_repo/apps/engine/src/main/java/com/solum/engine/editor/SolumContentBrowserV1.java" \
  "$bridge_jar" > "$bridge_out/source_manifest.sha256"
echo 'UI_ASSET_BRIDGE_COMPILE=PASS (runtime not yet proven)'
