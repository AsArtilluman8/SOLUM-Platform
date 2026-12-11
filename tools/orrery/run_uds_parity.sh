#!/bin/sh
# Orrery/UDS value parity: Java (SOLUM's verified UDS port) is the oracle, C++ must match every output field.
# usage: sh tools/orrery/run_uds_parity.sh [cases_per_class]
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd); T="$ROOT/_work/orrery_02"; N=${1:-3000}
J="$ROOT/apps/engine/src/main/java"; P="$J/com/solum/engine/environment/p63"; O="$ROOT/apps/engine/src/main/cpp/orrery"
CL="SolumUdsSunTrajectory SolumUdsMoonTrajectory SolumUdsSunValues SolumUdsMoonValues SolumUdsStarValues SolumUdsAuroraValues SolumUdsAtmosphereValues SolumUdsCloudValues SolumUdsCloudCoverageValues SolumUdsCloudLayerValues SolumUdsCloudOpticalValues SolumUdsCloudRadianceValues SolumUdsCloudTransportValues SolumUdsCloudViewSamplingValues SolumUdsCloudFogLightingValues SolumUdsCloudEmissiveColors"
rm -rf "$T/src" "$T/classes"; mkdir -p "$T/src/com/solum/engine/environment/p63"
cp "$ROOT/tools/orrery/parity/ParityUds.java" "$ROOT/tools/orrery/parity/ParityCloudMovement.java" "$T/src/com/solum/engine/environment/p63/"
javac -nowarn -d "$T/classes" -sourcepath "$J:$T/src" -implicit:class "$T/src/com/solum/engine/environment/p63/ParityUds.java" "$T/src/com/solum/engine/environment/p63/ParityCloudMovement.java" $(ls "$P"/SolumUds*.java | grep -v Renderer)
rm -f "$T"/schema_*.txt "$T"/cases_*.txt
for c in $CL; do
  java -cp "$T/classes" com.solum.engine.environment.p63.ParityUds SCHEMA 1 $c > "$T/schema_$c.txt"
  java -cp "$T/classes" com.solum.engine.environment.p63.ParityUds CASES "$N" $c > "$T/cases_$c.txt"
done
java -cp "$T/classes" com.solum.engine.environment.p63.ParityUds SCHEMA 1 SolumUdsCloudLightComponentValues > "$T/schema_SolumUdsCloudLightComponentValues.txt"
java -cp "$T/classes" com.solum.engine.environment.p63.ParityUds FUZZ "$N" SolumUdsSunLensFlare SolumUdsNightFilter SolumUdsCloudLightComponentValues \
  SolumUdsCloudValues SolumUdsMoonValues SolumUdsSunValues SolumUdsCloudViewSamplingValues SolumUdsCloudTransportValues SolumUdsCloudOpticalValues \
  SolumUdsCloudFogLightingValues > "$T/fuzz.txt"
java -cp "$T/classes" com.solum.engine.environment.p63.ParityCloudMovement > "$T/movement.txt"
# the generated header must be what the current Java schema produces (no silent drift)
python3 "$ROOT/tools/orrery/gen_uds_types.py" "$T" "$T/types_check.h" > /dev/null
cmp -s "$T/types_check.h" "$O/SolumOrreryUdsTypes.h" || { echo "FAIL SolumOrreryUdsTypes.h is stale vs Java schema (rerun gen_uds_types.py)"; exit 1; }
FLAGS=${ORRERY_FLAGS:--O1 -ffp-contract=off}   # strict by default; ORRERY_FLAGS="-O2" shows production drift
W="-Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-unused-variable -Wno-unused-function"
python3 "$ROOT/tools/orrery/gen_uds_fuzz.py" "$T/fuzz.txt" "$ROOT/tools/orrery/.gen_check_uds_fuzz.cpp" > /dev/null
clang++ -std=c++20 $FLAGS $W "$ROOT/tools/orrery/check_uds_parity.cpp" -o "$T/check_uds"
clang++ -std=c++20 $FLAGS -w "$ROOT/tools/orrery/.gen_check_uds_fuzz.cpp" -o "$T/check_fuzz"
clang++ -std=c++20 $FLAGS $W "$ROOT/tools/orrery/check_cloud_movement.cpp" -o "$T/check_move"
rm -f "$ROOT/tools/orrery/.gen_check_uds_fuzz.cpp"
"$T/check_uds" "$T"/cases_*.txt
"$T/check_fuzz" "$T/fuzz.txt" | tail -1
"$T/check_move" "$T/movement.txt"
