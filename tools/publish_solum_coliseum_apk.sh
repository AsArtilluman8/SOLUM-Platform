#!/usr/bin/env bash
# Publish only the verified current Coliseum build. No install or additional APK version.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
build_apk="$repo_root/apps/engine/build/outputs/apk/debug/engine-debug.apk"
canonical_dir=/storage/emulated/0/Download/SOLUM_APK
canonical_apk="$canonical_dir/SOLUM_ENGINE_LATEST.apk"
expected_stage=19887f3ef04cc1fdac41b4156e08e33dbeaec1b96babbb6d8cbea7f29d51c312
test -s "$build_apk"
test -d "$canonical_dir"
unzip -tqq "$build_apk"
for relative in env/p63/p63_gameplay_lab_stage.glb env/p63/p63_gameplay_lab_flat.sht \
        env/p63/SOLUM_COLISEUM_MANIFEST_V1.json env/p63/P63_GAMEPLAY_LAB_MANIFEST.json; do
    source_sha="$(sha256sum "apps/engine/src/main/assets/$relative")"
    source_sha="${source_sha%% *}"
    apk_sha="$(unzip -p "$build_apk" "assets/$relative" | sha256sum)"
    apk_sha="${apk_sha%% *}"
    if [[ "$source_sha" != "$apk_sha" ]]; then
        printf 'PUBLISH_REJECTED OWNER=embedded_asset REASON=HASH_MISMATCH asset=%s expected=%s actual=%s ACTION=KEEP_OLD_CANONICAL\n' "$relative" "$source_sha" "$apk_sha"
        exit 1
    fi
    if [[ "$relative" == env/p63/p63_gameplay_lab_stage.glb && "$apk_sha" != "$expected_stage" ]]; then
        printf 'PUBLISH_REJECTED OWNER=stage REASON=UNREVIEWED_STAGE ACTION=KEEP_OLD_CANONICAL\n'
        exit 1
    fi
    printf 'EMBEDDED_ASSET=PASS asset=%s sha256=%s\n' "$relative" "$apk_sha"
done
available_bytes="$(df -B1 --output=avail "$canonical_dir" | tail -n 1 | tr -d ' ')"
apk_bytes="$(stat -c %s "$build_apk")"
if (( available_bytes < apk_bytes + 67108864 )); then
    printf 'PUBLISH_REJECTED OWNER=storage REASON=INSUFFICIENT_COPY_SPACE available=%s required=%s ACTION=KEEP_OLD_CANONICAL\n' "$available_bytes" "$((apk_bytes + 67108864))"
    exit 1
fi
build_sha="$(sha256sum "$build_apk")"
build_sha="${build_sha%% *}"
copy_tmp="$(mktemp "$canonical_dir/.coliseum-publish.XXXXXX")"
# The trap can remove only this exact mission-owned, validated temporary copy.
trap 'if [[ -n "${copy_tmp:-}" && "$copy_tmp" == "$canonical_dir"/.coliseum-publish.* ]]; then rm -f -- "$copy_tmp"; fi' EXIT
cp -- "$build_apk" "$copy_tmp"
copy_sha="$(sha256sum "$copy_tmp")"
copy_sha="${copy_sha%% *}"
test "$copy_sha" = "$build_sha"
mv -f -- "$copy_tmp" "$canonical_apk"
copy_tmp=
# Android/shared-storage bridges can retain the old target timestamp after replacement.
# Explicitly date the published artifact; embedded build identity stays authoritative.
touch -- "$canonical_apk"
printf 'CANONICAL_APK=%s\nAPK_SHA256=%s\nAPK_BYTES=%s\n' "$canonical_apk" "$build_sha" "$apk_bytes"
printf 'PUBLISH_STATUS=PASS\nEXTRA_APK_CREATED=NO\nAPK_INSTALL=NO\n'
date -u '+PUBLISH_UTC=%Y-%m-%dT%H:%M:%SZ'
