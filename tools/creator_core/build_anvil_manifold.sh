#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
revision=$(python3 -c 'import json; print(next(x["revision"] for x in json.load(open("tools/creator_core/anvil_finish_donors.json"))["donors"] if x["name"] == "Manifold"))')
src=_work/anvil-manifold-src
if [[ ! -d "$src/.git" ]]; then
    mkdir -p "$src"
    git -C "$src" init -q
fi
if ! git -C "$src" cat-file -e "$revision^{commit}" 2>/dev/null; then
    git -C "$src" fetch -q --depth=1 https://github.com/elalish/manifold "$revision"
fi
git -C "$src" checkout -q --detach "$revision"
# Pass the same options to the NDK if building the Android dependency, with separate build/install roots.
cmake -S "$src" -B _work/anvil-manifold-build -DMANIFOLD_TEST=OFF -DMANIFOLD_CROSS_SECTION=OFF -DMANIFOLD_STRICT=OFF \
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PWD/_work/anvil-manifold" -DCMAKE_INSTALL_LIBDIR=lib
cmake --build _work/anvil-manifold-build --parallel 3
cmake --install _work/anvil-manifold-build
