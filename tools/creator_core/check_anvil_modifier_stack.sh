#!/usr/bin/env bash
set -euo pipefail
build=_work/anvil-stack
prefix=_work/anvil-manifold
mkdir -p "$build"
clang++ -std=c++17 -O2 -Wall -Wextra -Werror -DSOLUM_ANVIL_HAS_MANIFOLD -isystem "$prefix/include" \
    tools/creator_core/check_anvil_modifier_stack.cpp "$prefix/lib/libmanifold.a" -o "$build/check"
"$build/check" tools/creator_core/examples/modifier_stack.json "$build"
