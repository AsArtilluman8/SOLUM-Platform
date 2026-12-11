#!/usr/bin/env bash
set -euo pipefail
# Run from the engine repository root.
build=_work/creator_core_checks/recipe_edit
mkdir -p "$build"
jdk=$(dirname "$(dirname "$(readlink -f "$(command -v javac)")")")
creator=apps/engine/src/main/cpp/creator
flags=() libs=() java_args=()
if [[ ${1:-} == --with-manifold ]]; then
    prefix=_work/anvil-manifold
    flags=(-DSOLUM_ANVIL_HAS_MANIFOLD -isystem "$prefix/include")
    libs=("$prefix/lib/libmanifold.a")
    java_args=(tools/creator_core/examples/modifier_stack.json)
fi
clang++ "${flags[@]}" -std=c++17 -Wall -Wextra -Werror -fPIC -shared \
    -I"$jdk/include" -I"$jdk/include/linux" "$creator/SolumCreatorCoreJni.cpp" \
    "${libs[@]}" -o "$build/libsolum_creator_core.so"
javac -d "$build" apps/engine/src/main/java/com/solum/engine/creator/SolumAnvilRecipeEditor.java \
    tools/creator_core/CheckAnvilRecipeEditor.java
java -Djava.library.path="$build" -cp "$build" CheckAnvilRecipeEditor "${java_args[@]}"
