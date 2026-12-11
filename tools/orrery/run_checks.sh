#!/bin/sh
# Orrery host checks: UDS-manual parity against the verified Java port + real-Sun astronomy sanity.
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd); T="$ROOT/_work/orrery_01"
mkdir -p "$T/java/com/solum/engine/environment/p63"
cp "$ROOT/apps/engine/src/main/java/com/solum/engine/environment/p63/SolumUdsSunTrajectory.java" "$ROOT/apps/engine/src/main/java/com/solum/engine/environment/p63/SolumUdsMoonTrajectory.java" "$ROOT/tools/orrery/parity/ParityMain.java" "$T/java/com/solum/engine/environment/p63/"
javac -d "$T/classes" "$T"/java/com/solum/engine/environment/p63/*.java
java -cp "$T/classes" com.solum.engine.environment.p63.ParityMain > "$T/java_sun.txt"
clang++ -std=c++17 -O2 -Wall -Wextra -Werror "$ROOT/tools/orrery/check_orrery_sun.cpp" -o "$T/check_orrery_sun"
"$T/check_orrery_sun" "$T/java_sun.txt"
