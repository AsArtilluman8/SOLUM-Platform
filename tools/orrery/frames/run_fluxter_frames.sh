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
W=_work/fluxter_frames; OUT=${OUT:-out/water}; mkdir -p "$W/classes" "$OUT"
O=apps/engine/src/main/cpp/orrery; J=apps/engine/src/main/java; P=$J/com/solum/engine/environment/p63
PKG=${FLUXTER_RENDER_PACKAGE:-$W/pkg.txt}
CXX=${CXX:-$(command -v clang++ || command -v g++)}
read -r FW FH <<< "${SIZE:-640 360}"
# phone-branch snapshot (read-only): source of the generated Orrery headers missing from dev
REF=${SOLUM_REF_BRANCH:-/srv/solum/reference/p63-phone-branch}/$O

gen_headers() {
  # too large for git. The phone-branch snapshot is the known-good pair (SolumOrreryUdsValues.h was hand-owned after
  # its transpile: a fresh transpile_uds.py does not compile); transpile from Java only when the snapshot is unreadable.
  for h in SolumOrreryEnvironment.h SolumOrreryUdsValues.h; do
    if [ ! -f $O/$h ] && [ -r "$REF/$h" ]; then cp "$REF/$h" $O/; echo "headers: $h from the phone-branch snapshot"; fi
  done
  if [ ! -f $O/SolumOrreryUdsValues.h ]; then
    python3 tools/orrery/transpile_uds.py $P $O/SolumOrreryUdsValues.h SolumUdsNightFilter SolumUdsSunTrajectory \
      SolumUdsMoonTrajectory SolumUdsSunValues SolumUdsMoonValues SolumUdsStarValues SolumUdsAuroraValues SolumUdsCloudValues \
      SolumUdsAtmosphereValues SolumUdsCloudCoverageValues SolumUdsCloudLayerValues SolumUdsCloudOpticalValues \
      SolumUdsCloudRadianceValues SolumUdsCloudTransportValues SolumUdsCloudViewSamplingValues SolumUdsCloudEmissiveColors \
      SolumUdsCloudFogLightingValues SolumUdsCloudLightComponentValues SolumUdsSunLensFlare SolumUdsLightRayValues
    echo "headers: SolumOrreryUdsValues.h transpiled from Java"
  fi
  if [ ! -f $O/SolumOrreryEnvironment.h ]; then
    python3 tools/orrery/transpile_env.py $J $O/SolumOrreryEnvironment.h tools/orrery/env_order.json
    echo "headers: SolumOrreryEnvironment.h transpiled from Java"
  fi
}

# libpng is optional: without it frame_common.h writes PNG itself (uncompressed)
PNGLIB=""; if echo '#include <png.h>' | "$CXX" -E -x c++ - > /dev/null 2>&1; then PNGLIB=-lpng; fi
compile() {  # $1 = lake|river
  "$CXX" -std=c++20 -O2 -pthread -w -o "$W/render_$1" "tools/orrery/frames/render_fluxter_$1.cpp" $PNGLIB 2> "$W/cxx_$1.log"
}

case "${1:-build}" in
build|build-lake)
  gen_headers
  compile lake || { head -c 3000 "$W/cxx_lake.log"; echo "FAIL: render_fluxter_lake does not compile"; exit 1; }
  if [ "$1" = build ]; then
    compile river || { head -c 3000 "$W/cxx_river.log"; echo "FAIL: render_fluxter_river does not compile"; exit 1; }
  fi
  if [ -z "${FLUXTER_RENDER_PACKAGE:-}" ]; then
    SDKJAR=""
    for v in 34 35; do
      if [ -f "${ANDROID_HOME:-/nonexistent}/platforms/android-$v/android.jar" ]; then SDKJAR="$ANDROID_HOME/platforms/android-$v/android.jar"; fi
    done
    javac -nowarn -d "$W/classes" ${SDKJAR:+-cp "$SDKJAR"} -sourcepath "$J:tools/orrery/parity/jvmshim" \
      $P/SolumEnvironmentController.java $P/SolumEnvironmentPackageLoader.java tools/orrery/parity/ParityEnv.java \
      tools/orrery/parity/jvmshim/org/json/*.java 2> "$W/javac.log" || { head -c 3000 "$W/javac.log"; echo "FAIL: javac ParityEnv"; exit 1; }
    java -cp "$W/classes${SDKJAR:+:$SDKJAR}" com.solum.engine.environment.p63.ParityEnv \
      apps/engine/src/main/assets/env/solum_environment_runtime.json 1 0 "$W"
  fi
  test -s "$PKG"
  echo "PASS fluxter frame tools built: $(wc -l < "$PKG") package lines, $CXX, png: ${PNGLIB:-built-in writer}"
  ;;
lake|river)
  if [ ! -x "$W/render_$1" ] || [ ! -s "$PKG" ]; then
    if [ "$1" = lake ]; then bash "$0" build-lake; else bash "$0" build; fi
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
*) echo "usage: $0 build|build-lake|lake|river"; exit 2 ;;
esac
