#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
refs=${SOLUM_ANVIL_REFERENCE:-/srv/solum/reference/p63-work/anvil_3d_20261121}
out=${1:?output directory required}
source=${2:-.}
# Build the reference's pinned Manifold sources for this host, not its ARM archive.
donor=$refs/gothic_street_01/anvil_shape_donors/manifold
prefix=$PWD/_work/anvil-bench-deps/install
if [[ $out == --deps ]]; then
    cmake -S "$donor" -B _work/anvil-bench-deps/build -DCMAKE_BUILD_TYPE=Release \
        -DMANIFOLD_TEST=OFF -DMANIFOLD_CROSS_SECTION=OFF -DMANIFOLD_PAR=OFF -DMANIFOLD_STRICT=OFF \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib
    cmake --build _work/anvil-bench-deps/build --parallel 3
    cmake --install _work/anvil-bench-deps/build
    exit
fi
if [[ ! -f $prefix/lib/libmanifold.a ]]; then
    echo 'Build dependencies first: bash tools/host_frames/build_anvil.sh --deps' >&2
    exit 1
fi
mkdir -p "$out"
clang++ -std=c++17 -O1 -Wall -Wextra -Werror -DSOLUM_ANVIL_BENCH -DSOLUM_ANVIL_HAS_MANIFOLD \
    -I"$source/apps/engine/src/main/cpp/creator" -isystem "$prefix/include" \
    tools/host_frames/anvil_native.cpp \
    "$prefix/lib/libmanifold.a" -o "$out/native"
clang -O2 -shared -fPIC "$refs/claude_level_design_01/rebuild/anvil_raster.c" -lm -o "$out/raster.so"
