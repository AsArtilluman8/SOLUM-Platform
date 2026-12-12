#!/usr/bin/env bash
# Host check of the editor's Anvil panel: builds the creator core JNI for the host JDK,
# drives SolumAnvilPanelModel through the native recipe session and writes a frame of the
# evaluated meshes (same wireframe projection as the in-app panel).
# Run from the engine repository root. Output: out/anvil_panel/anvil_panel.png
set -euo pipefail
build=_work/creator_core_checks/anvil_panel
out=${1:-out/anvil_panel/anvil_panel.png}
mkdir -p "$build" "$(dirname "$out")"
jdk=$(dirname "$(dirname "$(readlink -f "$(command -v javac)")")")
creator=apps/engine/src/main/cpp/creator
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -fPIC -shared \
    -I"$jdk/include" -I"$jdk/include/linux" "$creator/SolumCreatorCoreJni.cpp" \
    -o "$build/libsolum_creator_core.so"
javac -d "$build" \
    apps/engine/src/main/java/com/solum/engine/creator/SolumAnvilRecipeEditor.java \
    apps/engine/src/main/java/com/solum/engine/creator/SolumAnvilPanelModel.java \
    tools/creator_core/CheckAnvilPanel.java
java -Djava.awt.headless=true -Djava.library.path="$build" -cp "$build" CheckAnvilPanel "$out"
