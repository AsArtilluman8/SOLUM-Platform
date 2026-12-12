#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
work=_work/anvil-uv
revision=3a29e9566f60d1021271a1a30ef654697df9eade # Same backend as anvil_finish_donors.json.
src="$work/manifold-$revision"
if [[ ! -f "$src/CMakeLists.txt" ]]; then
    mkdir -p "$work"
    curl -fsSL --retry 2 --max-time 60 "https://codeload.github.com/elalish/manifold/tar.gz/$revision" -o "$work/manifold.tar.gz"
    echo "d475b97facd486a31cd235312cfc600a36d74f96e6c1556a399e0a1078b6f835  $work/manifold.tar.gz" | sha256sum -c -
    tar -xzf "$work/manifold.tar.gz" -C "$work"
fi
bash tools/creator_core/build_anvil_manifold.sh "$src"
clang++ -std=c++17 -O2 -Wall -Wextra -Werror -DSOLUM_ANVIL_HAS_MANIFOLD \
    -isystem _work/anvil-manifold/include tools/creator_core/anvil_uv.cpp \
    _work/anvil-manifold/lib/libmanifold.a -pthread -o "$work/unwrap.build"
mv "$work/unwrap.build" "$work/unwrap"
