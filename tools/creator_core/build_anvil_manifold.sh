#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ $# == 1 ]]; then
    src=$1  # already verified and extracted by the caller
else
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
fi
# Pass the same options to the NDK if building the Android dependency, with separate build/install roots.
build=_work/anvil-manifold-build
# CMake caches absolute paths; the director can copy _work from another checkout.
fresh=()
cache="$build/CMakeCache.txt"
if [[ -f "$cache" ]] && {
    ! grep -Fxq "CMAKE_HOME_DIRECTORY:INTERNAL=$PWD/$src" "$cache" ||
    ! grep -Fxq "CMAKE_CACHEFILE_DIR:INTERNAL=$PWD/$build" "$cache"
}; then
    fresh=(--fresh)
fi
cmake "${fresh[@]}" -S "$src" -B "$build" -DMANIFOLD_TEST=OFF -DMANIFOLD_CROSS_SECTION=OFF -DMANIFOLD_STRICT=OFF \
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PWD/_work/anvil-manifold" -DCMAKE_INSTALL_LIBDIR=lib
cmake --build "$build" --parallel 3
cmake --install "$build"
