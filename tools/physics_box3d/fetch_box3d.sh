#!/usr/bin/env bash
# Fetch Box3D sources (MIT) into _work/box3d/src; nothing is committed to git.
# Pinned in tools/physics_box3d/box3d.pin (revision + archive sha256). With an empty pin it
# resolves upstream HEAD and prints PIN_CANDIDATE values to copy into the pin file.
set -euo pipefail
cd "$(dirname "$0")/../.."
work="$PWD/_work/box3d"
src="$work/src"
pin=tools/physics_box3d/box3d.pin
upstream=$(sed -n 's/^UPSTREAM=//p' "$pin")
revision=$(sed -n 's/^REVISION=//p' "$pin")
sha=$(sed -n 's/^SHA256=//p' "$pin")
mkdir -p "$work"

if [[ -f "$src/.solum-revision" && -n "$revision" && "$(cat "$src/.solum-revision")" == "$revision" ]]; then
    echo "BOX3D_SOURCE=$src (cached $revision)"
    exit 0
fi

if [[ -z "$revision" ]]; then
    revision=$(curl -fsSL --retry 2 --max-time 30 -H 'Accept: application/vnd.github.sha' \
        "https://api.github.com/repos/$upstream/commits/HEAD")
    [[ "$revision" =~ ^[0-9a-f]{40}$ ]] || { echo "Cannot resolve $upstream HEAD: '$revision'" >&2; exit 1; }
    echo "UNPINNED: resolved $upstream HEAD=$revision"
fi

archive="$work/box3d-$revision.tar.gz"
if [[ ! -s "$archive" ]]; then
    curl -fsSL --retry 2 --max-time 120 -o "$archive.part" \
        "https://codeload.github.com/$upstream/tar.gz/$revision"
    mv "$archive.part" "$archive"
fi
actual=$(sha256sum "$archive" | cut -d' ' -f1)
if [[ -n "$sha" ]]; then
    [[ "$actual" == "$sha" ]] || { echo "SHA256 mismatch: $actual != $sha" >&2; exit 1; }
else
    echo "PIN_CANDIDATE REVISION=$revision SHA256=$actual"
fi

rm -rf "$src"
mkdir -p "$src"
tar -xzf "$archive" -C "$src" --strip-components=1
# Only MIT-licensed upstream may be used (third_party rule: sources + notice, no binaries).
license=$(ls "$src" | grep -iE '^(LICENSE|LICENCE|COPYING)' | head -n1 || true)
[[ -n "$license" ]] || { echo "No LICENSE in Box3D archive" >&2; ls "$src" >&2; exit 1; }
grep -q 'Permission is hereby granted, free of charge' "$src/$license" \
    || { echo "Box3D LICENSE is not MIT text:" >&2; head -n5 "$src/$license" >&2; exit 1; }
echo "$revision" > "$src/.solum-revision"
{
    echo "UPSTREAM=https://github.com/$upstream"
    echo "REVISION=$revision"
    echo "ARCHIVE_SHA256=$actual"
    echo "LICENSE_FILE=$license"
    grep -m1 -i 'copyright' "$src/$license" || true
} > "$work/provenance.txt"
echo "BOX3D_SOURCE=$src revision=$revision"
