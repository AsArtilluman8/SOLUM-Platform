#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:?new owned output directory required}
test ! -e "$target"
mkdir -p "$target"
free=$(df -Pk "$target" | awk 'NR==2 {print $4}')
test "$free" -ge 524288
task_temp=$(mktemp -d /tmp/solum-reel-codec.XXXXXX)
trap 'find "$task_temp" -depth -delete' EXIT
sdk=/data/data/com.termux/files/home/android-sdk
filament=_work/device_twin_java_prereq/filament/classes.jar
mkdir -p "$task_temp/classes" "$task_temp/lib"
javac -J-Xmx256m -source 8 -target 8 -proc:none -cp "$sdk/platforms/android-34/android.jar:$filament" \
    -d "$task_temp/classes" tools/device_reality_lab/probes/SolumReel{Encoder,CodecProof}.java
jar cf "$task_temp/classes.jar" -C "$task_temp/classes" .
"$sdk/build-tools/35.0.0/d8" -JXmx256M --release --min-api 29 \
    --lib "$sdk/platforms/android-34/android.jar" --output "$task_temp/overlay.zip" "$task_temp/classes.jar"
cp _work/vfx_compute_native_v1/renderer_candidate/source_view_meadow_profile/libfilament-jni.so "$task_temp/lib/"
unzip -qq -j /storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk \
    'lib/arm64-v8a/libc++_shared.so' -d "$task_temp/lib"
printf 'STATUS=RUNNING\n' > "$target/status.txt"
set +e
timeout -k 5s 45s env CLASSPATH="$task_temp/overlay.zip:/storage/emulated/0/Download/SOLUM_APK/SOLUM_ENGINE_LATEST.apk" \
    LD_LIBRARY_PATH="$task_temp/lib:/system/lib64:/vendor/lib64" \
    /system/bin/app_process -Xmx128m /system/bin com.solum.engine.vfx.SolumReelCodecProof \
    "$target/canary.mp4" > "$target/device.log" 2>&1
result=$?
set -e
printf 'EXIT=%s\n' "$result" >> "$target/status.txt"
test "$result" = 0
python3 tools/device_reality_lab/test_reel_codec.py "$target/canary.mp4"
