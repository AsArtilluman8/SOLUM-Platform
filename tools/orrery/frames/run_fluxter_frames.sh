#!/bin/bash
# Fluxter water CPU reference frames for server checks (no GPU, no device, no root).
#   bash tools/orrery/frames/run_fluxter_frames.sh build   # generated Orrery headers + pkg.txt + both renderers
#   bash tools/orrery/frames/run_fluxter_frames.sh build-lake # only the lake renderer and its package
#   bash tools/orrery/frames/run_fluxter_frames.sh lake    # out/water/lake_lake.png  + text digest
#   bash tools/orrery/frames/run_fluxter_frames.sh river   # out/water/river_river.png + text digest
# env: SIZE="640 360", LAKE="Partly_Cloudy 1100 30 -8" (preset hhmm yaw|sun pitch), RIVER="Clear_Skies 1300 0 -5"
# FLUXTER_RENDER_PACKAGE can point to an existing Orrery pkg.txt (no Java packaging step).
# The digest (frame_digest.py) is the text view of the frame for executors that cannot open the PNG.
set -euo pipefail
R=$(cd "$(dirname "$0")/../../.." && pwd); cd "$R"
W=_work/fluxter_frames; G=$W/include; OUT=${OUT:-out/water}; mkdir -p "$W/classes" "$OUT"
O=apps/engine/src/main/cpp/orrery; J=apps/engine/src/main/java; P=$J/com/solum/engine/environment/p63
PKG=${FLUXTER_RENDER_PACKAGE:-$W/pkg.txt}
CXX=${CXX:-$(command -v clang++ || command -v g++)}
TARGET=${1:-build}
read -r FW FH <<< "${SIZE:-640 360}"
# phone-branch snapshot (read-only): source of the generated Orrery headers missing from dev
REF=${SOLUM_REF_BRANCH:-/srv/solum/reference/p63-phone-branch}/$O

gen_headers() {
  mkdir -p "$G"
  for h in SolumOrreryEnvironment.h SolumOrreryUdsValues.h; do
    if [ -r "$O/$h" ]; then continue; fi
    if [ ! -r "$REF/$h" ]; then
      echo "Missing $h in $O and $REF; set SOLUM_REF_BRANCH to a readable phone snapshot" >&2
      return 1
    fi
    cp "$REF/$h" "$G/$h"
  done
}

# libpng is optional: without it frame_common.h writes PNG itself (uncompressed)
PNGLIB=""; if echo '#include <png.h>' | "$CXX" -E -x c++ - > /dev/null 2>&1; then PNGLIB=-lpng; fi
compile() {  # $1 = lake|river
  "$CXX" -std=c++20 -O0 -I"$G" -I"$O" -pthread -w -o "$W/render_$1" "tools/orrery/frames/render_fluxter_$1.cpp" $PNGLIB 2> "$W/cxx_$1.log"
}

case "$TARGET" in
build|build-lake|build-river)
  gen_headers
  for scene in lake river; do
    if [ "$TARGET" = build ] || [ "$TARGET" = "build-$scene" ]; then
      compile "$scene" || { head -c 3000 "$W/cxx_$scene.log"; exit 1; }
    fi
  done
  if [ -z "${FLUXTER_RENDER_PACKAGE:-}" ]; then
    javac -nowarn -d "$W/classes" -sourcepath "$J:tools/orrery/parity/jvmshim" \
      $P/SolumEnvironmentController.java $P/SolumEnvironmentPackageLoader.java tools/orrery/parity/ParityEnv.java \
      tools/orrery/parity/jvmshim/org/json/*.java 2> "$W/javac.log" || { head -c 3000 "$W/javac.log"; echo "FAIL: javac ParityEnv"; exit 1; }
    java -cp "$W/classes" com.solum.engine.environment.p63.ParityEnv \
      apps/engine/src/main/assets/env/solum_environment_runtime.json 1 0 "$W"
  fi
  test -s "$PKG"
  echo "PASS fluxter frame tools built: $(wc -l < "$PKG") package lines, $CXX, png: ${PNGLIB:-built-in writer}"
  ;;
lake|river)
  if [ ! -x "$W/render_$1" ] || [ ! -s "$PKG" ]; then
    bash "$0" "build-$1"
  fi
  if [ "$1" = lake ]; then read -r PS HM YAW PITCH <<< "${LAKE:-Partly_Cloudy 1100 30 -8}"
  else read -r PS HM YAW PITCH <<< "${RIVER:-Clear_Skies 1300 0 -5}"; fi
  t0=$(date +%s)
  "$W/render_$1" "$PKG" "$OUT" "$1" "$PS" "$HM" "$FW" "$FH" "$YAW" "$PITCH" 2> "$W/render_$1.log" | tee "$W/render_$1.json" \
    || { tail -n 20 "$W/render_$1.log"; echo "FAIL: render_fluxter_$1 crashed"; exit 1; }
  tail -n 3 "$W/render_$1.log"
  echo "render $1: $(( $(date +%s) - t0 )) s, ${FW}x${FH}, $PS $HM yaw $YAW pitch $PITCH"
  python3 tools/orrery/frames/frame_digest.py "$OUT/$1_$1.png"
  ;;
*) echo "usage: $0 build|build-lake|build-river|lake|river"; exit 2 ;;
esac
