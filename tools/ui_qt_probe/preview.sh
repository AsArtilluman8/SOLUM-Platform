#!/usr/bin/env bash
# Small isolated native build, never an APK or an engine build.
set -euo pipefail
probe_src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$probe_src/../.." && pwd)
probe_build="$repo_root/_work/ui_qt_probe/build"
probe_output="$repo_root/_work/ui_qt_probe/v15"
available_kb=$(df -Pk "$repo_root" | awk 'NR==2 {print $4}')
if [ "$available_kb" -lt 700000 ]; then
  echo 'OWNER=UI_PROBE REASON_CODE=DISK_BUDGET INPUT_STATE=below_700MB EXPECTED=700MB_free ACTUAL=insufficient ACTION_TAKEN=STOP'; exit 2
fi
mkdir -p "$probe_build" "$probe_output"
cd "$probe_build"
qmake6 "$probe_src/probe.pro"
make -j1
QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QT_QUICK_CONTROLS_STYLE=Basic \
QT_QPA_FONTDIR=/usr/share/fonts/truetype/dejavu \
timeout 150 ./solum-ui-probe "$probe_src/Main.qml" "$probe_output" --suite 2>&1 | tee "$probe_output/run.log"
sha256sum "$probe_src"/*.cpp "$probe_src"/*.h "$probe_src"/*.qml "$probe_src"/*.pro "$probe_src"/*.sh "$probe_src"/*.java "$probe_src"/*.py > "$probe_output/source_manifest.sha256"
find "$probe_src/assets" -type f -print0 | sort -z | xargs -0 sha256sum >> "$probe_output/source_manifest.sha256"
