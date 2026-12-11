#!/bin/sh
# Environment-controller parity: the C++ port (SolumOrreryEnvironment.h) against the real Java controller.
# usage: sh tools/orrery/run_env_parity.sh [seeds] [steps]    env: ORRERY_FLAGS (default -O2), ORRERY_SAN=1 for ASan+UBSan
set -e
R=$(cd "$(dirname "$0")/../.." && pwd); cd "$R"
SEEDS=${1:-8}; STEPS=${2:-600}; W=_work/orrery_env; mkdir -p $W/classes
SDK=/data/data/com.termux/files/home/android-sdk/platforms/android-34/android.jar
P=apps/engine/src/main/java/com/solum/engine/environment/p63
javac -nowarn -d $W/classes -cp "$SDK" -sourcepath apps/engine/src/main/java:tools/orrery/parity/jvmshim \
  $P/SolumEnvironmentController.java $P/SolumEnvironmentPackageLoader.java tools/orrery/parity/ParityEnv.java tools/orrery/parity/EnvSchema.java tools/orrery/parity/jvmshim/org/json/*.java 2> $W/javac.log || { cat $W/javac.log; echo "FAIL: javac"; exit 1; }
# the C++ header must be current with the Java sources
O=apps/engine/src/main/cpp/orrery
python3 - "$W" <<'PY'
import json, sys
json.dump({"order": json.load(open("_work/orrery_03/env_order.json"))["order"]}, open(sys.argv[1] + "/env_order.json", "w"))
PY
python3 tools/orrery/transpile_env.py apps/engine/src/main/java $W/env_check.h $W/env_order.json
cmp -s $W/env_check.h $O/SolumOrreryEnvironment.h || { echo "STALE: SolumOrreryEnvironment.h differs from a fresh transpile (run transpile_env.py)"; exit 1; }
FLAGS=${ORRERY_FLAGS:--O2}; [ "$ORRERY_SAN" = 1 ] && FLAGS="-O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all"
clang++ -std=c++20 $FLAGS -Wno-sign-compare -o $W/check_env tools/orrery/check_env_parity.cpp
FAIL=0; s=1
while [ $s -le $SEEDS ]; do
  mkdir -p $W/run; java -cp "$W/classes:$SDK" com.solum.engine.environment.p63.ParityEnv apps/engine/src/main/assets/env/solum_environment_runtime.json $s $STEPS $W/run
  $W/check_env $W/run
  if python3 tools/orrery/diff_env_dump.py $W/run 8 > $W/diff.txt; then :; else FAIL=1; fi
  sed "s/^/seed $s: /" $W/diff.txt
  s=$((s+1))
done
rm -rf $W/run
[ $FAIL = 0 ] && echo "PASS environment parity, $SEEDS seeds x $STEPS steps ($FLAGS)" || { echo FAIL; exit 1; }
