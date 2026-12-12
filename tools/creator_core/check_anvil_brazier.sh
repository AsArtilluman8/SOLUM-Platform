#!/usr/bin/env bash
# Bronze brazier from one Anvil recipe (tools/creator_core/examples/bronze_brazier.json): QA, measure, 3 views.
#   bash tools/creator_core/check_anvil_brazier.sh deps   # Manifold Boolean backend only (cold host: minutes)
#   bash tools/creator_core/check_anvil_brazier.sh        # deps if missing, then the check -> out/anvil_brazier/
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ! -f _work/anvil-manifold/lib/libmanifold.a ]]; then
    work=_work/anvil-uv
    revision=3a29e9566f60d1021271a1a30ef654697df9eade # same pin as check_anvil_editmesh.sh / anvil_finish_donors.json
    src="$work/manifold-$revision"
    if [[ ! -f "$src/CMakeLists.txt" ]]; then
        mkdir -p "$work"
        curl -fsSL --retry 2 --max-time 60 "https://codeload.github.com/elalish/manifold/tar.gz/$revision" -o "$work/manifold.tar.gz"
        echo "d475b97facd486a31cd235312cfc600a36d74f96e6c1556a399e0a1078b6f835  $work/manifold.tar.gz" | sha256sum -c -
        tar -xzf "$work/manifold.tar.gz" -C "$work"
    fi
    bash tools/creator_core/build_anvil_manifold.sh "$src"
fi
[[ "${1:-}" == deps ]] && exit 0
python3 -B tools/creator_core/check_anvil_brazier.py out/anvil_brazier
