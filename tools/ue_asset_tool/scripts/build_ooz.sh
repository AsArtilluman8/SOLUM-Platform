#!/usr/bin/env bash
# Fetch the open-source ooz decoder (GPL, github.com/powzix/ooz) OUTSIDE git and
# build the ueassettool Oodle helper from it (tools/oodle/ooz_cli.cpp adapter).
# Needs: curl, tar, g++ (Ubuntu: build-essential curl), x86_64.
#   tools/ue_asset_tool/scripts/build_ooz.sh            # fetch if missing, build
#   OOZ_ARCHIVE=/path/ooz.tar.gz scripts/build_ooz.sh    # offline source archive
# Result: tools/ue_asset_tool/tools/ooz/ooz-helper (ignored by git).
set -euo pipefail
tool_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="${UEASSET_OOZ_SOURCE:-$tool_root/tools/ooz}"
url="${OOZ_URL:-https://codeload.github.com/powzix/ooz/tar.gz/05038060aa68f9187ae9923b2388ca8db40e58d1}"

if [ ! -f "$dest/kraken.cpp" ]; then
  work="$(mktemp -d)"
  trap 'rm -rf "$work"' EXIT
  archive="${OOZ_ARCHIVE:-$work/ooz.tar.gz}"
  if [ -z "${OOZ_ARCHIVE:-}" ]; then
    curl -fsSL --retry 3 -o "$archive" "$url"
  fi
  mkdir -p "$work/src"
  tar -xzf "$archive" -C "$work/src" --strip-components=1 --no-same-owner --exclude=testdata
  if [ ! -f "$work/src/kraken.cpp" ]; then
    echo "OOZ_FETCH=FAIL reason=archive has no kraken.cpp" >&2
    exit 2
  fi
  mkdir -p "$(dirname "$dest")"
  mkdir -p "$dest"
  cp -rn "$work/src/." "$dest/"
  sha256sum "$archive" | cut -d' ' -f1 > "$dest/SOURCE_ARCHIVE.sha256"
  echo "$url" > "$dest/SOURCE_URL"
fi

cd "$tool_root"
UEASSET_OOZ_SOURCE="$dest" PYTHONPATH=src python3 -m ueassettool doctor --build-oodle --force-build
echo "OOZ_BUILD=PASS helper=$dest/ooz-helper source_sha256=$(cat "$dest/SOURCE_ARCHIVE.sha256" 2>/dev/null || echo local)"
