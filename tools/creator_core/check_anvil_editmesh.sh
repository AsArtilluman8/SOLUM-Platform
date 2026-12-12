#!/usr/bin/env bash
# Edit-mesh host check with the Manifold Boolean backend (arch in wall, window in cylinder, empty intersection).
# Writes out/anvil_editmesh/report.json (ms per case), OBJ per case and out/anvil_boolean.png (arch | window).
set -euo pipefail
cd "$(dirname "$0")/../.."
work=_work/anvil-uv
revision=3a29e9566f60d1021271a1a30ef654697df9eade # Same backend as anvil_finish_donors.json.
src="$work/manifold-$revision"
if [[ ! -f _work/anvil-manifold/lib/libmanifold.a ]]; then
    if [[ ! -f "$src/CMakeLists.txt" ]]; then
        mkdir -p "$work"
        curl -fsSL --retry 2 --max-time 60 "https://codeload.github.com/elalish/manifold/tar.gz/$revision" -o "$work/manifold.tar.gz"
        echo "d475b97facd486a31cd235312cfc600a36d74f96e6c1556a399e0a1078b6f835  $work/manifold.tar.gz" | sha256sum -c -
        tar -xzf "$work/manifold.tar.gz" -C "$work"
    fi
    bash tools/creator_core/build_anvil_manifold.sh "$src"
fi
out=out/anvil_editmesh
mkdir -p "$out" _work/anvil-editmesh
clang++ -std=c++17 -O2 -Wall -Wextra -Werror -DSOLUM_ANVIL_HAS_MANIFOLD -isystem _work/anvil-manifold/include \
    tools/creator_core/check_anvil_editmesh.cpp _work/anvil-manifold/lib/libmanifold.a -pthread \
    -o _work/anvil-editmesh/check
_work/anvil-editmesh/check "$out"
python3 -I tools/creator_core/render_obj_clay.py "$out/18_arch_in_wall.obj" out/anvil_boolean.png \
    --after "$out/19_window_in_cylinder.obj" --yaw 25 --pitch 15
